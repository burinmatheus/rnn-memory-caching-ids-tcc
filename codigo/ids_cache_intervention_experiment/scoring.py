"""Scoring of the sealed feature 013 GRU + MC runs in the three conditions (R-01, R-02, R-05, R-06).

- `require_reference`: the feature 007 pins (those of feature 013), the sealed feature 013 summary,
  and the feature 007 probe identities installed under the feature 013 results root.
- `scope`: the last attempt of every `gru_mc` run of one L, all six seeds, `completed`, with a
  selected checkpoint and the state-key gate over 64-flow segments.
- `score_run`: loads the checkpoint (sha256 checked against the sealed record) and the probe of the
  run (every array checked by the feature 007 `load_probe` against the identity the run trained
  on), scores the Validation in window order in the three conditions plus `swap_all`, and writes
  `logits.npy` and the sealed `intervention.json`. The original condition must reproduce the run's
  Validation PR-AUC of its selected epoch; otherwise the run is `not_reproduced`. Scoring a run
  already recorded only checks it: different logits are refused.
"""

import io
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch

from ids_cache_intervention_experiment import config as _config
from ids_cache_intervention_experiment.config import RecordMismatch, ReferenceMismatch
from ids_cache_intervention_experiment.intervention import (
    cache_states,
    check_pairs,
    readout,
    require_architecture,
    swap,
)
from ids_experiment.evaluation.metrics import ranking_metrics
from ids_experiment.experiments.environment import collect_environment, seed_everything
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    file_hash,
    read_json,
    read_jsonl,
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

REPOSITORY = Path(__file__).resolve().parents[2]


def require_reference(results_007, results_013):
    reference = require_reference_007(results_007)
    root = Path(results_013)
    if file_hash(root / "summary.json") != _config.SUMMARY_013_SHA256:
        raise ReferenceMismatch("The feature 013 summary.json is not the pinned file")
    for length in _config.LENGTHS:
        path = root / f"probe-identity-L{length}.json"
        if not path.is_file() or file_hash(path) != _config_013.PROBE_007_SHA256[length]:
            raise ReferenceMismatch(f"The feature 013 probe identity of L = {length} is not pinned")
    runs = {str(length): [r["run_id"] for r in scope(root, length)] for length in _config.LENGTHS}
    return {
        "reference_007": reference,
        "summary_013_sha256": _config.SUMMARY_013_SHA256,
        "runs": runs,
    }


def scope(results_013, length):
    root = Path(results_013) / f"probe013-L{length}"
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    records = [r for r in latest_attempts(root, experiment).values() if r["model"] == _config.MODEL]
    records.sort(key=lambda record: record["seed"])
    if tuple(record["seed"] for record in records) != _config.SEEDS:
        raise RecordMismatch(f"probe013-L{length} does not have the six gru_mc seeds")
    for record in records:
        data = record["effective_configuration"]
        if record["state"] != "completed" or not record.get("best_ref"):
            raise RecordMismatch(f"{record['run_id']} is not completed with a selected checkpoint")
        if data["model"].get("mc_architecture_version") != _config.ARCHITECTURE:
            raise RecordMismatch(f"{record['run_id']} does not use {_config.ARCHITECTURE}")
        if data["model"]["segment_size"] != _config.SEGMENT_SIZE:
            raise RecordMismatch(f"{record['run_id']} does not use 64-flow segments")
        if data["probe"]["length"] != length:
            raise RecordMismatch(f"{record['run_id']} is not a run of L = {length}")
    return records


def _checkpoint_path(reference, checkpoints_root):
    path = Path(reference["path"])
    return (
        path if checkpoints_root is None else Path(checkpoints_root) / path.parent.name / path.name
    )


def _recorded_pr_auc(run_root, epoch):
    for entry in read_jsonl(run_root / "history.jsonl"):
        if entry["epoch"] == epoch:
            return entry["validation"]["pr_auc"]
    raise RecordMismatch(f"{run_root.name} has no history entry for its selected epoch {epoch}")


def _logits(model, loader, device):
    """Logits `[W, 3]`, the `swap_all` logits `[W]`, the gate weights `[W, 3, N]`, the targets."""
    logits, swapped, weights, targets = [], [], [], []
    with torch.inference_mode():
        for x, batch_targets in loader:
            x, batch_targets = x.to(device), batch_targets.to(device)
            check_pairs(x, batch_targets)
            states = cache_states(model, x)
            row_logits, row_weights = [], []
            for condition in _config.CONDITIONS:
                value, gate = readout(model, x, swap(states, condition), return_weights=True)
                row_logits.append(value.float())
                row_weights.append(gate.float())
            swapped.append(readout(model, x, swap(states, "swap_all")).float().cpu())
            logits.append(torch.stack(row_logits, dim=1).cpu())
            weights.append(torch.stack(row_weights, dim=1).cpu())
            targets.append(batch_targets.cpu())
    return (
        torch.cat(logits).numpy().astype(np.float32),
        torch.cat(swapped).numpy().astype(np.float32),
        torch.cat(weights).numpy(),
        torch.cat(targets).numpy().astype(np.int8),
    )


def condition_metrics(logits, targets, weights):
    """PR-AUC and ROC-AUC (the project's ranking metrics), paired accuracy, logits and gate."""
    ranking = ranking_metrics(logits, targets)
    negative, positive = logits[0::2], logits[1::2]
    gate = {}
    for name, label in (("negative", 0), ("positive", 1)):
        chosen = weights[targets == label]
        gate[name] = {
            "last_segment": float(chosen[:, -1].mean()),
            "segment_0": float(chosen[:, 0].mean()),
            "uniform": 1.0 / chosen.shape[1],
        }
    return {
        "pr_auc": ranking["pr_auc"],
        "roc_auc": ranking["roc_auc"],
        "paired_accuracy": float(np.mean(positive > negative)),
        "mean_logit": {"negative": float(negative.mean()), "positive": float(positive.mean())},
        "gate": gate,
    }


def _npy(array):
    buffer = io.BytesIO()
    np.save(buffer, array, allow_pickle=False)
    return buffer.getvalue()


def score_run(record, results_013, results_root, scratch, *, device, checkpoints_root=None):
    run_root = (
        Path(results_013) / f"probe013-L{record['effective_configuration']['probe']['length']}"
    )
    run_root = run_root / record["run_id"]
    record = read_run(run_root)
    data = record["effective_configuration"]
    length = data["probe"]["length"]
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
    require_architecture(model)
    batch_size = data["evaluation"]["batch_size"]
    if batch_size % 2:
        raise RecordMismatch("The evaluation batch size must hold whole matched pairs")
    loader = ProbeBatches(tensors, "validation", batch_size=batch_size)
    logits, swap_all, weights, targets = _logits(model, loader, device)
    payload = _npy(logits)

    existing = output / "intervention.json"
    if existing.is_file():
        sealed = _read_sealed(existing, "record_hash")
        if file_hash(output / "logits.npy") != sealed["logits_sha256"]:
            raise RecordMismatch(f"{output.name}/logits.npy differs from its sealed record")
        if not np.array_equal(np.load(output / "logits.npy", allow_pickle=False), logits):
            raise RecordMismatch(f"Scoring {record['run_id']} again gives different logits")
        return sealed

    partner = np.arange(len(logits)) ^ 1
    metrics = {
        condition: condition_metrics(logits[:, column], targets, weights[:, column])
        for column, condition in enumerate(_config.CONDITIONS)
    }
    recorded = _recorded_pr_auc(run_root, reference["epoch"])
    difference = abs(metrics["original"]["pr_auc"] - recorded)
    result = {
        "schema_version": 1,
        "kind": "cache_intervention",
        "experiment_id": _config.experiment_id(length),
        "length": length,
        "run_id_013": record["run_id"],
        "seed": record["seed"],
        "run_record_hash_013": record["record_hash"],
        "checkpoint": {
            "path": reference["path"],
            "sha256": reference["sha256"],
            "epoch": reference["epoch"],
        },
        "probe_identity_hash": record["probe_identity_hash"],
        "conditions": list(_config.CONDITIONS),
        "windows": int(len(logits)),
        "pairs": int(len(logits) // 2),
        "logits_sha256": None,
        "reproduction": {
            "recorded_pr_auc": recorded,
            "original_pr_auc": metrics["original"]["pr_auc"],
            "abs_difference": difference,
            "tolerance": _config.REPRODUCTION_TOLERANCE,
            "status": "reproduced"
            if difference <= _config.REPRODUCTION_TOLERANCE
            else "not_reproduced",
        },
        "swap_all_max_abs_difference": float(np.abs(swap_all - logits[partner, 0]).max()),
        "metrics": metrics,
        "environment": collect_environment(
            device=device, tracking_mode="disabled", root=REPOSITORY
        ),
        "created_at": datetime.now(UTC).isoformat(),
    }
    if result["swap_all_max_abs_difference"] > _config.SWAP_ALL_TOLERANCE:
        raise RecordMismatch("swap_all does not reproduce the pair's logits")
    output.mkdir(parents=True, exist_ok=True)
    write_bytes(output / "logits.npy", payload)
    result["logits_sha256"] = file_hash(output / "logits.npy")
    result["commit"] = result["environment"]["git_commit"]
    write_json(existing, _sealed(result, "record_hash"))
    return _read_sealed(existing, "record_hash")


def score(results_013, results_root, scratch, *, length, device, seeds=None, checkpoints_root=None):
    records = scope(results_013, length)
    chosen = [r for r in records if seeds is None or r["seed"] in seeds]
    scored = {}
    for record in chosen:
        result = score_run(
            record,
            results_013,
            results_root,
            scratch,
            device=device,
            checkpoints_root=checkpoints_root,
        )
        scored[record["run_id"]] = {
            "reproduction": result["reproduction"]["status"],
            "pr_auc": {c: result["metrics"][c]["pr_auc"] for c in _config.CONDITIONS},
        }
    return {"experiment_id": _config.experiment_id(length), "runs": scored}
