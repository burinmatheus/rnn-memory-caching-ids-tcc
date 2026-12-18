"""The pre-registered gate of feature 009 (research.md R-11, R-12; FR-911).

- `gate_metrics`: each selected run's best checkpoint, evaluated once on the whole eligible
  Validation gate set: PR-AUC, ROC-AUC, FPR and Recall per Validation scenario, at 0.5 and at
  the Validation-chosen threshold. Only Validation is read.
- `gate_evidence`: the conditions of feature 008 (`evaluate_conditions`, imported unchanged).
  `scope="full"` reads the five `ceiling009-L<L>` experiments and the distances;
  `scope="distances_only"` reads only the distances, marks (i) as not evaluated, and its
  outcome is `fails` when (ii) or (iii) fails and `incomplete` otherwise. It records; it never
  decides.
- `gate_decision` and `require_gate_approved` are those of feature 008, imported unchanged:
  approving needs an outcome `passes`, which only a full evidence can have.
"""

import hashlib
import re
from pathlib import Path

import numpy as np

from ids_ctu13_experiment.config import ConfigurationError, Ctu13Error, ProfileConfig
from ids_ctu13_experiment.data.distances import read_distances
from ids_ctu13_experiment.data.tensors import HostTensors
from ids_ctu13_experiment.models import build
from ids_experiment.evaluation.metrics import from_logits, ranking_metrics
from ids_experiment.experiments.environment import resolve_device, seed_everything
from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    file_hash,
    write_json,
)
from ids_experiment.training.checkpoint import load_checkpoint
from ids_unraveled_experiment.config import GATE_THRESHOLDS
from ids_unraveled_experiment.data.loader import GateEvaluation
from ids_unraveled_experiment.evaluation.gate import (
    SELECTED,
    _latest_runs,
    _logits,
    evaluate_conditions,
    gate_decision,
    require_gate_approved,
)
from ids_unraveled_experiment.experiments.runs import IDENTITY_KEYS, read_experiment

__all__ = [
    "gate_decision",
    "gate_evidence",
    "gate_metrics",
    "require_gate_approved",
]

GATE_METRICS = "gate-metrics.json"
CEILING = re.compile(r"ceiling009-L(?P<length>\d+)")
LENGTHS = (1, 64, 256, 1024, 4096)


def _at(logits, targets, scenarios, threshold):
    counts = from_logits(logits, targets, threshold=threshold).metrics()
    predicted = 1 / (1 + np.exp(-logits)) >= threshold
    recall = {}
    for scenario in sorted(set(scenarios.tolist())):
        positives = (targets == 1) & (scenarios == scenario)
        recall[str(scenario)] = float(predicted[positives].mean()) if positives.any() else None
    return {**counts, "recall_by_scenario": recall}


def gate_metrics(results_root, experiment_id, admitted, *, device="auto", tensors=None):
    """Evaluate every selected run of a ceiling experiment once on the Validation gate set."""
    root = Path(results_root) / experiment_id
    experiment = read_experiment(root)
    config = ProfileConfig.from_dict(experiment["configuration"])
    device = resolve_device(device)
    data = config.to_dict()
    seed_everything(
        data["reproducibility"]["seeds"][0],
        device=device,
        cpu_threads=data["reproducibility"]["cpu_threads"],
    )
    if tensors is None:
        tensors = HostTensors.place(
            Path(admitted), device=device, placement=data["runtime"]["context_placement"]
        )
    if any(tensors.identity[key] != experiment["admission_identity"][key] for key in IDENTITY_KEYS):
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "Another admission than training's")
    loader = GateEvaluation(
        tensors, length=config.length, batch_size=data["evaluation"]["batch_size"]
    )
    targets = loader.targets.numpy().astype(np.int8)
    results = {}
    for logical, record in sorted(_latest_runs(root, experiment).items()):
        if record["state"] not in SELECTED:
            results[logical] = {"seed": record["seed"], "pr_auc": None, "failed": "non_finite"}
            continue
        path = root / record["run_id"] / GATE_METRICS
        if path.exists():
            results[logical] = _read_sealed(path, "record_hash")
            continue
        seed_everything(
            record["seed"], device=device, cpu_threads=data["reproducibility"]["cpu_threads"]
        )
        checkpoint = load_checkpoint(
            record["best_ref"]["path"], expected_sha256=record["best_ref"]["sha256"]
        )
        built = build(record["effective_configuration"], input_size=len(record["feature_names"]))
        model = built.model.to(device)
        model.load_state_dict(checkpoint["model_state_dict"])
        logits = _logits(model, loader, device)
        ranking = ranking_metrics(logits, targets)
        threshold = checkpoint["validation_threshold"]
        metrics = _sealed(
            {
                "schema_version": 1,
                "experiment_id": experiment_id,
                "run_id": record["run_id"],
                "logical_run_id": logical,
                "model": record["model"],
                "seed": record["seed"],
                "length": config.length,
                "partition": "validation",
                "population": "eligible gate set (non-C&C botnet against normal, DNS/HTTP/HTTPS)",
                "best_epoch": checkpoint["best_epoch"],
                "checkpoint_sha256": record["best_ref"]["sha256"],
                "admission_identity": experiment["admission_identity"],
                "num_targets": int(len(targets)),
                "positives": int(targets.sum()),
                "pr_auc": ranking["pr_auc"],
                "roc_auc": ranking["roc_auc"],
                "unavailable_reasons": ranking["unavailable_reasons"],
                "at_0_5": _at(logits, targets, loader.stages, 0.5),
                "validation_threshold": threshold,
                "at_validation_threshold": None
                if threshold is None
                else _at(logits, targets, loader.stages, threshold),
                "logits_sha256": hashlib.sha256(logits.tobytes()).hexdigest(),
                "test_read": False,
            },
            "record_hash",
        )
        write_json(path, metrics)
        results[logical] = metrics
    return {
        "experiment_id": experiment_id,
        "length": config.length,
        "runs": {
            name: {"seed": value["seed"], "pr_auc": value["pr_auc"]}
            for name, value in results.items()
        },
    }


def _ceilings(results_root):
    experiments = {}
    for path in sorted(Path(results_root).iterdir()):
        match = CEILING.fullmatch(path.name)
        if match is None or not (path / "experiment.json").exists():
            continue
        experiment = read_experiment(path)
        if experiment["models"] != ["gru"]:
            continue
        experiments[int(match["length"])] = (path, experiment)
    return experiments


def _ceiling_table(results_root, distances):
    experiments = _ceilings(results_root)
    if 1 not in experiments:
        raise RecordError("The L = 1 ceiling experiment is missing")
    gates = [experiment["configuration"]["gate"] for _, experiment in experiments.values()]
    thresholds = {key: gates[0][key] for key in GATE_THRESHOLDS}
    if any({key: gate[key] for key in GATE_THRESHOLDS} != thresholds for gate in gates):
        raise ConfigurationError("Ceiling experiments disagree on the gate")
    identities = {
        key: {experiment["admission_identity"][key] for _, experiment in experiments.values()}
        for key in IDENTITY_KEYS
    }
    if any(len(values) != 1 for values in identities.values()) or (
        distances["targets_hash"] not in identities["targets_hash"]
    ):
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "Gate inputs of different admissions")
    table = {}
    for length, (path, experiment) in sorted(experiments.items()):
        values = {}
        for logical, record in sorted(_latest_runs(path, experiment).items()):
            if record["state"] not in SELECTED:  # failed numerically: no score, never >= 0.99
                values[str(record["seed"])] = None
                continue
            metrics_path = path / record["run_id"] / GATE_METRICS
            if not metrics_path.exists():
                raise RecordError(f"No gate metrics for {logical}")
            values[str(record["seed"])] = _read_sealed(metrics_path, "record_hash")["pr_auc"]
        table[str(length)] = {
            "experiment_kind": experiment["experiment_kind"],
            "pr_auc_by_seed": values,
        }
    identity = {key: next(iter(values)) for key, values in identities.items()}
    return table, thresholds, identity


def gate_evidence(distances_path, output, *, results_root=None, scope="full"):
    """Evaluate the gate conditions and seal `gate-evidence.json`."""
    if scope not in ("full", "distances_only"):
        raise ConfigurationError("scope is full or distances_only")
    output = Path(output)
    distances = read_distances(distances_path)
    summary = distances["summary"]["train_and_validation"]
    if scope == "full":
        if results_root is None:
            raise ConfigurationError("A full evidence reads the ceiling experiments")
        table, thresholds, identity = _ceiling_table(results_root, distances)
        conditions = evaluate_conditions(table["1"]["pr_auc_by_seed"], summary, thresholds)
        kinds = {entry["experiment_kind"] for entry in table.values()}
        kind = "final" if kinds == {"final"} else "development"
        failed = any(condition["fails_gate"] for condition in conditions.values())
        outcome = "fails" if failed else "passes"
    else:
        table, thresholds = None, dict(GATE_THRESHOLDS)
        identity = {
            key: distances[key]
            for key in ("admission_hash", "partition_hash", "labels_hash", "targets_hash")
        }
        conditions = evaluate_conditions({}, summary, thresholds)
        conditions["i_ceiling"] = {
            "value": None,
            "fails_gate": None,
            "not_evaluated": True,
            "rule": conditions["i_ceiling"]["rule"],
        }
        kind = "final"
        failed = any(conditions[name]["fails_gate"] for name in ("ii_distance", "iii_reach"))
        outcome = "fails" if failed else "incomplete"
    evidence = _sealed(
        {
            "schema_version": 1,
            "evidence_scope": scope,
            "evidence_kind": kind,
            "thresholds": thresholds,
            "admission_identity": identity,
            "distances_hash": distances["distances_hash"],
            "distances_sha256": file_hash(distances_path),
            "distance_summary": summary,
            "ceiling": table,
            "conditions": conditions,
            "outcome": outcome,
            "decided": False,
            "test_read": False,
        },
        "evidence_hash",
    )
    write_json(output, evidence, overwrite=output.exists())
    return evidence
