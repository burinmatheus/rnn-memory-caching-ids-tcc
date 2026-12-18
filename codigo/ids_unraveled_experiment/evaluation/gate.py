"""The pre-registered gate between the ceiling test and stage 2 (research.md R-12; FR-711).

- `gate_metrics`: each selected run's best checkpoint, evaluated once on the whole eligible
  Validation gate set (natural prevalence): PR-AUC, ROC-AUC, FPR and Recall per stage at 0.5
  and at the Validation-chosen threshold. Only Validation is read.
- `gate_evidence`: the three conditions (i), (ii) and (iii), with the numbers. It records; it
  never decides.
- `gate_decision`: the researcher's sealed decision. Approving a gate whose evidence fails is
  refused (the rule was pre-registered); rejecting is always possible.
- `require_gate_approved`: what every stage-2 command calls first.
"""

import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch

from ids_experiment.evaluation.metrics import from_logits, ranking_metrics
from ids_experiment.experiments.environment import resolve_device, seed_everything
from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    file_hash,
    read_jsonl,
    read_run,
    write_json,
)
from ids_experiment.models.factory import build_model
from ids_experiment.training.checkpoint import load_checkpoint
from ids_unraveled_experiment.config import (
    GATE_THRESHOLDS,
    ConfigurationError,
    ProfileConfig,
    UnraveledError,
)
from ids_unraveled_experiment.data.distances import read_distances
from ids_unraveled_experiment.data.loader import GateEvaluation, HostTensors
from ids_unraveled_experiment.experiments.runs import IDENTITY_KEYS, read_experiment

GATE_METRICS = "gate-metrics.json"
SELECTED = ("selected", "evaluating", "completed")
CEILING = re.compile(r"ceiling008-L(?P<length>\d+)")
STAGE_NAMES = {
    2: "establish_foothold",
    3: "maintain_access",
    4: "lateral_movement",
    5: "data_exfiltration",
    6: "cover_up",
}


def _numeric_failure(root, record):
    events = read_jsonl(Path(root) / record["run_id"] / "states.jsonl")
    return record["state"] == "failed" and events[-1]["details"].get("reason") == "non_finite"


def _latest_runs(root, experiment):
    """The latest attempt of every logical run: selected, or failed numerically.

    A numeric failure is a recorded result (it has no checkpoint, so no gate metric); any
    other state means training has not ended and the gate cannot be measured.
    """
    runs = {}
    for run_id in experiment["run_ids"]:
        record = read_run(root / run_id)
        runs[record["logical_run_id"]] = record
    pending = [
        name
        for name, record in runs.items()
        if record["state"] not in SELECTED and not _numeric_failure(root, record)
    ]
    if pending:
        raise RecordError(f"Runs not ended yet: {pending}")
    return runs


def _logits(model, loader, device):
    model.eval()
    values = []
    with torch.inference_mode():
        for features, _ in loader:
            values.append(model(features.to(device)).detach().cpu().numpy().astype(np.float64))
    return np.concatenate(values) if values else np.empty(0)


def _at(logits, targets, stages, threshold):
    counts = from_logits(logits, targets, threshold=threshold).metrics()
    predicted = 1 / (1 + np.exp(-logits)) >= threshold
    recall = {}
    for stage, name in STAGE_NAMES.items():
        positives = (targets == 1) & (stages == stage)
        recall[name] = float(predicted[positives].mean()) if positives.any() else None
    return {**counts, "recall_by_stage": recall}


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
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "Another admission than training's")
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
        built = build_model(
            record["effective_configuration"], input_size=len(record["feature_names"])
        )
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
                "population": "eligible gate set (APT stage >= 2 against benign), all of it",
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


def _condition(value, holds):
    return {"value": value, "fails_gate": holds}


def evaluate_conditions(ceiling, summary, thresholds):
    """Conditions (i), (ii) and (iii) of FR-711; any one that holds fails the gate.

    `ceiling` maps each seed to the L = 1 gate-set PR-AUC; `summary` is the Train and
    Validation distance summary of `distances.json`.
    """
    reached = [
        seed
        for seed, value in ceiling.items()
        if value is not None and value >= thresholds["ceiling_pr_auc"]
    ]
    median = summary["median"]
    reach = summary["within"][str(thresholds["reach_length"])]
    return {
        "i_ceiling": {
            **_condition(
                {"seeds_at_or_above": sorted(reached), "pr_auc_by_seed": ceiling},
                len(reached) >= thresholds["seeds_required"],
            ),
            "rule": "L = 1 Validation PR-AUC >= 0.99 on the gate set in >= 2 seeds fails",
        },
        "ii_distance": {
            # No evidence at all leaves the median undefined: nothing to test, the gate fails.
            **_condition(median, median is None or median < thresholds["min_median_distance"]),
            "rule": "median evidence distance < 64 history positions fails",
        },
        "iii_reach": {
            **_condition(reach, reach is None or reach < thresholds["min_reach_fraction"]),
            "rule": "fewer than half of the gate targets with evidence within 4096 fails",
        },
    }


def gate_evidence(results_root, distances_path, output):
    """Evaluate conditions (i), (ii) and (iii) and seal `gate-evidence.json`."""
    output = Path(output)
    experiments = _ceilings(results_root)
    if 1 not in experiments:
        raise RecordError("The L = 1 ceiling experiment is missing")
    distances = read_distances(distances_path)
    gates = {
        length: experiment["configuration"]["gate"]
        for length, (_, experiment) in experiments.items()
    }
    thresholds = {key: gates[1][key] for key in GATE_THRESHOLDS}
    if any({key: gate[key] for key in GATE_THRESHOLDS} != thresholds for gate in gates.values()):
        raise ConfigurationError("Ceiling experiments disagree on the gate")
    identities = {
        hash_key: {
            experiment["admission_identity"][hash_key] for _, experiment in experiments.values()
        }
        for hash_key in IDENTITY_KEYS
    }
    if any(len(values) != 1 for values in identities.values()) or (
        distances["targets_hash"] not in identities["targets_hash"]
    ):
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "Gate inputs of different admissions")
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
    summary = distances["summary"]["train_and_validation"]
    conditions = evaluate_conditions(table["1"]["pr_auc_by_seed"], summary, thresholds)
    kinds = {entry["experiment_kind"] for entry in table.values()}
    evidence = _sealed(
        {
            "schema_version": 1,
            "evidence_kind": "final" if kinds == {"final"} else "development",
            "thresholds": thresholds,
            "admission_identity": {key: next(iter(values)) for key, values in identities.items()},
            "distances_hash": distances["distances_hash"],
            "distances_sha256": file_hash(distances_path),
            "distance_summary": summary,
            "ceiling": table,
            "conditions": conditions,
            "outcome": "fails"
            if any(condition["fails_gate"] for condition in conditions.values())
            else "passes",
            "decided": False,
            "test_read": False,
        },
        "evidence_hash",
    )
    write_json(output, evidence, overwrite=output.exists())
    return evidence


def gate_decision(evidence_path, decision, spec_reference, output):
    """The researcher's decision, sealed, bound to the evidence file (write-once)."""
    evidence = _read_sealed(Path(evidence_path), "evidence_hash")
    if decision not in ("approved", "rejected"):
        raise UnraveledError("GATE_NOT_APPROVED", "The decision is approved or rejected")
    if not isinstance(spec_reference, str) or not spec_reference.strip():
        raise UnraveledError("GATE_NOT_APPROVED", "The decision cites the spec (Clarifications)")
    if decision == "approved" and evidence["outcome"] != "passes":
        raise UnraveledError(
            "GATE_NOT_APPROVED", "The pre-registered gate fails: it cannot be approved"
        )
    record = _sealed(
        {
            "schema_version": 1,
            "decision": decision,
            "spec_reference": spec_reference.strip(),
            "decided_at": datetime.now(UTC).isoformat(),
            "evidence_hash": evidence["evidence_hash"],
            "evidence_sha256": file_hash(evidence_path),
            "evidence_outcome": evidence["outcome"],
            "evidence_kind": evidence["evidence_kind"],
            "admission_identity": evidence["admission_identity"],
        },
        "decision_hash",
    )
    output = Path(output)
    write_json(output, record)
    return {**record, "decision_sha256": file_hash(output)}


def require_gate_approved(path, *, expected_sha256=None, final=True):
    """Refuse stage 2 without an approved, untampered decision (and the expected file)."""
    path = Path(path)
    if not path.exists():
        raise UnraveledError("GATE_NOT_APPROVED", "No gate-decision.json")
    try:
        record = _read_sealed(path, "decision_hash")
    except RecordError:
        raise UnraveledError("GATE_NOT_APPROVED", "gate-decision.json failed its seal") from None
    if record["decision"] != "approved":
        raise UnraveledError("GATE_NOT_APPROVED", "The gate was rejected: stage 2 never runs")
    if final and record["evidence_kind"] != "final":
        raise UnraveledError("GATE_NOT_APPROVED", "A development gate cannot open stage 2")
    if expected_sha256 is not None and file_hash(path) != expected_sha256:
        raise UnraveledError("GATE_NOT_APPROVED", "Not the decision pinned in the profile")
    return record
