"""The probe of every sealed feature 013 GRU and GRU + MC run (R-01, R-02, R-04, R-06).

- `require_reference`: the feature 007 pins, the sealed feature 013 summary and the feature 007
  probe identities installed under the feature 013 results root (those of feature 016), listing the
  24 runs.
- `scope`: the last attempt of every `gru` and `gru_mc` run of one L, all six seeds, each with a
  selected checkpoint (`completed` or `failed`); the `gru_mc` runs use the state-key gate.
- `probe_run`: loads the checkpoint (sha256 checked against the sealed record) and the probe of the
  run, collects the Train and Validation states in window order, checks that the model reproduces
  its recorded Validation PR-AUC, fits the final-state and segment-0 probes on the Train, and writes
  `scores.npy` and the sealed `probe.json`. Probing a run already recorded only checks it.
"""

import io
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from ids_cache_intervention_experiment import config as _config_016
from ids_cache_intervention_experiment.scoring import (
    REPOSITORY,
    _checkpoint_path,
    _recorded_pr_auc,
)
from ids_experiment.evaluation.metrics import ranking_metrics
from ids_experiment.experiments.environment import collect_environment, seed_everything
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    file_hash,
    read_json,
    read_run,
    write_bytes,
    write_json,
)
from ids_experiment.training.checkpoint import load_checkpoint
from ids_probe_budget_experiment import config as _config_013
from ids_probe_budget_experiment.config import ProbeBudgetConfig
from ids_probe_budget_experiment.stages import require_reference as require_reference_007
from ids_probe_experiment.data.loader import ProbeBatches, ProbeTensors
from ids_probe_experiment.data.probe import load_probe
from ids_probe_experiment.experiments.protocol import latest_attempts
from ids_probe_experiment.models import build
from ids_state_probe_experiment import config as _config
from ids_state_probe_experiment.config import RecordMismatch, ReferenceMismatch
from ids_state_probe_experiment.probe import fit, measure
from ids_state_probe_experiment.states import collect


def require_reference(results_007, results_013):
    reference = require_reference_007(results_007)
    root = Path(results_013)
    if file_hash(root / "summary.json") != _config_016.SUMMARY_013_SHA256:
        raise ReferenceMismatch("The feature 013 summary.json is not the pinned file")
    for length in _config.LENGTHS:
        path = root / f"probe-identity-L{length}.json"
        if not path.is_file() or file_hash(path) != _config_013.PROBE_007_SHA256[length]:
            raise ReferenceMismatch(f"The feature 013 probe identity of L = {length} is not pinned")
    runs = {str(length): [r["run_id"] for r in scope(root, length)] for length in _config.LENGTHS}
    return {
        "reference_007": reference,
        "summary_013_sha256": _config_016.SUMMARY_013_SHA256,
        "runs": runs,
    }


def scope(results_013, length, models=None):
    root = Path(results_013) / f"probe013-L{length}"
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    latest = latest_attempts(root, experiment).values()
    chosen = []
    for model in models or _config.MODELS:
        records = sorted((r for r in latest if r["model"] == model), key=lambda r: r["seed"])
        if tuple(r["seed"] for r in records) != _config.SEEDS:
            raise RecordMismatch(f"probe013-L{length} does not have the six {model} seeds")
        for record in records:
            data = record["effective_configuration"]
            if not record.get("best_ref"):
                raise RecordMismatch(f"{record['run_id']} has no selected checkpoint")
            if data["probe"]["length"] != length:
                raise RecordMismatch(f"{record['run_id']} is not a run of L = {length}")
            if model == "gru_mc" and (
                data["model"].get("mc_architecture_version") != _config_016.ARCHITECTURE
                or data["model"]["segment_size"] != _config_016.SEGMENT_SIZE
            ):
                raise RecordMismatch(f"{record['run_id']} does not use the 64-flow state-key gate")
        chosen.extend(records)
    return chosen


def _npy(array):
    buffer = io.BytesIO()
    np.save(buffer, array, allow_pickle=False)
    return buffer.getvalue()


def probe_run(record, results_013, results_root, scratch, *, device, checkpoints_root=None):
    length = record["effective_configuration"]["probe"]["length"]
    run_root = Path(results_013) / f"probe013-L{length}" / record["run_id"]
    record = read_run(run_root)
    data = record["effective_configuration"]
    output = Path(results_root) / _config.experiment_id(length) / record["run_id"]
    config = ProbeBudgetConfig.from_dict(read_json(run_root / "experiment-config.json"))
    seed_everything(
        record["seed"], device=device, cpu_threads=data["reproducibility"]["cpu_threads"]
    )
    arrays = load_probe(config, scratch, results_root=results_013)
    if arrays.identity["record_hash"] != record["probe_identity_hash"]:
        raise RecordMismatch("The probe on disk is not the one the run trained on")
    tensors = ProbeTensors.place(arrays, device=device, placement="auto")
    reference = record["best_ref"]
    checkpoint = load_checkpoint(
        _checkpoint_path(reference, checkpoints_root),
        expected_sha256=reference["sha256"],
        expected_record=record,
    )
    model = build(data, input_size=len(record["feature_names"])).model
    model.load_state_dict(checkpoint["model_state_dict"])
    model.to(device)
    model.eval()
    # The same position for both models: the GRU has no segments, and the GRU + MC uses these.
    segment_end = _config_016.SEGMENT_SIZE - 1
    batch_size = data["evaluation"]["batch_size"]
    train = collect(
        model, ProbeBatches(tensors, "train", batch_size=batch_size), device, segment_end
    )
    validation = collect(
        model, ProbeBatches(tensors, "validation", batch_size=batch_size), device, segment_end
    )
    train_final, train_first, _, train_targets = train
    final, first, logits, targets = validation

    fitted, scores, metrics = {}, [], {}
    for name, train_states, states in (
        ("final", train_final, final),
        ("segment_0", train_first, first),
    ):
        fitted[name] = fit(train_states, train_targets)
        values, metrics[name] = measure(fitted[name], states, targets)
        scores.append(values)
    scores = np.stack(scores, axis=1).astype(np.float64)
    payload = _npy(scores)

    existing = output / "probe.json"
    if existing.is_file():
        sealed = _read_sealed(existing, "record_hash")
        if file_hash(output / "scores.npy") != sealed["scores_sha256"]:
            raise RecordMismatch(f"{output.name}/scores.npy differs from its sealed record")
        if not np.array_equal(np.load(output / "scores.npy", allow_pickle=False), scores):
            raise RecordMismatch(f"Probing {record['run_id']} again gives different scores")
        return sealed

    recorded = _recorded_pr_auc(run_root, reference["epoch"])
    model_pr_auc = ranking_metrics(logits, targets)["pr_auc"]
    difference = abs(model_pr_auc - recorded)
    result = {
        "schema_version": 1,
        "kind": "state_probe",
        "experiment_id": _config.experiment_id(length),
        "length": length,
        "model": record["model"],
        "seed": record["seed"],
        "run_id_013": record["run_id"],
        "run_state_013": record["state"],
        "run_record_hash_013": record["record_hash"],
        "checkpoint": {
            "path": reference["path"],
            "sha256": reference["sha256"],
            "epoch": reference["epoch"],
        },
        "probe_identity_hash": record["probe_identity_hash"],
        "windows": {"train": int(len(train_targets)), "validation": int(len(targets))},
        "positions": {"final": length - 1, "segment_0": segment_end},
        "scores_sha256": None,
        "reproduction": {
            "recorded_pr_auc": recorded,
            "model_pr_auc": model_pr_auc,
            "abs_difference": difference,
            "tolerance": _config.REPRODUCTION_TOLERANCE,
            "status": "reproduced"
            if difference <= _config.REPRODUCTION_TOLERANCE
            else "not_reproduced",
        },
        "probes": {name: {**fitted[name], **metrics[name]} for name in fitted},
        "settings": dict(_config.PROBE_SETTINGS),
        "environment": collect_environment(
            device=device, tracking_mode="disabled", root=REPOSITORY
        ),
        "created_at": datetime.now(UTC).isoformat(),
    }
    output.mkdir(parents=True, exist_ok=True)
    write_bytes(output / "scores.npy", payload)
    result["scores_sha256"] = file_hash(output / "scores.npy")
    result["commit"] = result["environment"]["git_commit"]
    write_json(existing, _sealed(result, "record_hash"))
    return _read_sealed(existing, "record_hash")


def probe(
    results_013,
    results_root,
    scratch,
    *,
    length,
    device,
    models=None,
    seeds=None,
    checkpoints_root=None,
):
    probed = {}
    for record in scope(results_013, length, models):
        if seeds is not None and record["seed"] not in seeds:
            continue
        result = probe_run(
            record,
            results_013,
            results_root,
            scratch,
            device=device,
            checkpoints_root=checkpoints_root,
        )
        probed[record["run_id"]] = {
            "reproduction": result["reproduction"]["status"],
            "model_pr_auc": result["reproduction"]["model_pr_auc"],
            "probe_pr_auc": {name: result["probes"][name]["pr_auc"] for name in _config.POSITIONS},
        }
    return {"experiment_id": _config.experiment_id(length), "runs": probed}
