"""One reading of the Test scenarios per stage-2 experiment (research.md R-13; FR-912, FR-913).

The experiment must be frozen. The access intent is logged first; then the Test labels are read
(the only stage-2 reading of them), the tensors are placed with the Test targets (the eligible
Test flows of class 0, 1 or 2), and every selected run is scored at its frozen checkpoint:
- all Test targets, at 0.5 and at the Validation-chosen threshold, with PR-AUC and ROC-AUC;
- per Test scenario, the gate set (DNS, HTTP, HTTPS), and Recall on C&C and non-C&C positives
  (pre-registered slices that never select a model);
- the cost, with the feature 006 benchmark imported unchanged.
Predictions are persisted with their hash. Runs that failed numerically stay unevaluated.
"""

import hashlib
import io
import math
import uuid
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch

from ids_ctu13_experiment.config import ProfileConfig
from ids_ctu13_experiment.data.labels import map_test_labels
from ids_ctu13_experiment.data.tensors import HostTensors
from ids_ctu13_experiment.experiments.protocol import TEST_KIND, read_protocol, record_test_access
from ids_ctu13_experiment.models import build
from ids_experiment.evaluation.metrics import from_logits, ranking_metrics
from ids_experiment.experiments.environment import collect_environment, seed_everything
from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    experiment_lock,
    read_run,
    transition_run,
    write_bytes,
    write_json,
)
from ids_experiment.training.checkpoint import load_checkpoint
from ids_rnn_experiment.evaluation.benchmark import run_benchmark


class PositionBatches:
    """Windows of fixed target positions, in order (`(features, targets)` batches)."""

    def __init__(self, tensors, positions, targets, *, length, batch_size):
        self.tensors = tensors
        self.positions = positions
        self.targets = targets
        self.length = length
        self.batch_size = batch_size

    def __len__(self):
        return math.ceil(len(self.positions) / self.batch_size)

    def __iter__(self):
        device = torch.device(self.tensors.device)
        for chosen, labels in zip(
            self.positions.split(self.batch_size),
            self.targets.split(self.batch_size),
            strict=True,
        ):
            yield self.tensors.windows(chosen, self.length), labels.to(device)


def _score(model, loader, device):
    model.eval()
    values = []
    with torch.inference_mode():
        for features, _ in loader:
            values.append(model(features.to(device)).float().cpu().numpy())
    return np.concatenate(values).astype(np.float32) if values else np.empty(0, np.float32)


def _slice(logits, targets, mask, threshold):
    if not mask.any():
        return None
    ranking = ranking_metrics(logits[mask], targets[mask])
    return {
        "targets": int(mask.sum()),
        "positives": int(targets[mask].sum()),
        "at_threshold": from_logits(logits[mask], targets[mask], threshold=threshold).metrics(),
        "pr_auc": ranking["pr_auc"],
        "roc_auc": ranking["roc_auc"],
    }


def _recall(logits, mask, threshold):
    if not mask.any():
        return None
    return float((1 / (1 + np.exp(-logits[mask])) >= threshold).mean())


def _predictions(directory, logits, evaluation_id, run_id):
    buffer = io.BytesIO()
    np.save(buffer, logits, allow_pickle=False)
    payload = buffer.getvalue()
    digest = hashlib.sha256(payload).hexdigest()
    write_bytes(directory / "predictions.npy", payload)
    write_json(
        directory / "predictions.json",
        {
            "schema_version": 1,
            "evaluation_id": evaluation_id,
            "run_id": run_id,
            "num_targets": int(logits.size),
            "order": "admitted order of the eligible Test targets",
            "dtype": "float32",
            "predictions_sha256": digest,
        },
    )
    return {"path": "predictions.npy", "num_targets": int(logits.size), "sha256": digest}


def evaluate_experiment(root, admitted, source, admission_config, *, device):
    root = Path(root)
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    if experiment["state"] != "frozen":
        raise RecordError("Only a frozen, never evaluated experiment reads the Test")
    protocol = read_protocol(root)
    config = ProfileConfig.from_dict(experiment["configuration"])
    data = config.to_dict()
    # Deterministic cuBLAS must be configured before `collect_environment` initializes CUDA.
    seed_everything(
        data["reproducibility"]["seeds"][0],
        device=device,
        cpu_threads=data["reproducibility"]["cpu_threads"],
    )
    environment = collect_environment(device=device, tracking_mode="disabled")
    if environment["code_hash"] != protocol["code_hash"]:
        raise RecordError("Evaluate at the commit that trained and froze the runs")
    instant = datetime.now(UTC)
    evaluation_id = f"evaluation-{instant.strftime('%Y%m%dT%H%M%S%fZ')}-{uuid.uuid4().hex}"
    with experiment_lock(root):
        record_test_access(
            root,
            {"event": "access_intent", "evaluation_id": evaluation_id, "prior_test_access": False},
        )
    test_classes, test_record = map_test_labels(admission_config, admitted, source)
    tensors = HostTensors.place(
        Path(admitted),
        device=device,
        placement=data["runtime"]["context_placement"],
        test_classes=test_classes,
    )
    if any(
        tensors.identity[key] != protocol["admission_identity"][key]
        for key in protocol["admission_identity"]
    ):
        raise RecordError("The admitted data is not the one the protocol froze")
    positions, targets = tensors.positions["test"], tensors.targets["test"]
    labels = targets.numpy().astype(np.int8)
    gate = tensors.gate["test"].numpy()
    scenarios = tensors.stages["test"]
    classes = tensors.signatures["test"]
    evaluation = data["evaluation"]
    results = {}
    for key, entry in sorted(protocol["checkpoints"].items()):
        run_root = root / entry["run_id"]
        transition_run(run_root, "evaluating", details={"evaluation_id": evaluation_id})
        record = read_run(run_root)
        checkpoint = load_checkpoint(
            entry["checkpoint_path"],
            expected_sha256=entry["checkpoint_sha256"],
            expected_record=record,
        )
        model = build(record["effective_configuration"], input_size=len(record["feature_names"]))
        model = model.model
        model.load_state_dict(checkpoint["model_state_dict"])
        model.to(device)
        loader = PositionBatches(
            tensors, positions, targets, length=config.length, batch_size=evaluation["batch_size"]
        )
        logits = _score(model, loader, device)
        threshold = protocol["threshold"]
        everything = np.ones(len(labels), dtype=bool)
        ranking = ranking_metrics(logits, labels)
        metrics = from_logits(logits, labels, threshold=threshold).metrics()
        validation_threshold = entry["validation_threshold"]
        directory = run_root / "evaluations" / evaluation_id
        predictions = _predictions(directory, logits, evaluation_id, record["run_id"])
        warmup = PositionBatches(
            tensors,
            tensors.positions["train"][: evaluation["batch_size"] * 4],
            tensors.targets["train"][: evaluation["batch_size"] * 4],
            length=config.length,
            batch_size=evaluation["batch_size"],
        )
        benchmark = run_benchmark(
            model,
            warmup_loader=warmup,
            test_loader=loader,
            device=device,
            warmup_batches=evaluation["warmup_batches"],
            benchmark_passes=evaluation["benchmark_passes"],
            quantile_min_batches=evaluation["quantile_min_batches"],
            tracking_mode="disabled",
            feature_count=len(record["feature_names"]),
        )
        valid = ranking["pr_auc"] is not None and not metrics["unavailable_reasons"]
        report = _sealed(
            {
                "schema_version": 1,
                "experiment_id": experiment["experiment_id"],
                "experiment_kind": experiment["experiment_kind"],
                "evaluation_id": evaluation_id,
                "protocol_id": protocol["protocol_id"],
                "protocol_hash": protocol["protocol_hash"],
                "run_id": record["run_id"],
                "logical_run_id": record["logical_run_id"],
                "model": record["model"],
                "seed": record["seed"],
                "split": "test",
                "test_kind": TEST_KIND,
                "length": protocol["length"],
                "checkpoint_hash": entry["checkpoint_sha256"],
                "best_epoch": entry["best_epoch"],
                "threshold": threshold,
                "metrics": metrics,
                "ranking": ranking,
                "validation_threshold": validation_threshold,
                "metrics_at_validation_threshold": None
                if validation_threshold is None
                else from_logits(logits, labels, threshold=validation_threshold).metrics(),
                "slices": {
                    "all": _slice(logits, labels, everything, threshold),
                    "gate_set": _slice(logits, labels, gate, threshold),
                    "by_scenario": {
                        str(number): _slice(logits, labels, scenarios == number, threshold)
                        for number in sorted(set(scenarios.tolist()))
                    },
                    "recall_cc": _recall(logits, classes == 2, threshold),
                    "recall_botnet_non_cc": _recall(logits, classes == 1, threshold),
                },
                "test_labels": test_record,
                "predictions_ref": predictions,
                "scientifically_valid": valid,
                "benchmark": benchmark,
                "environment": environment,
                "created_at": datetime.now(UTC).isoformat(),
            },
            "record_hash",
        )
        write_json(directory / "metrics.json", report)
        write_json(
            run_root / "metrics.json",
            {
                "schema_version": 1,
                "evaluation_id": evaluation_id,
                "reference": f"evaluations/{evaluation_id}/metrics.json",
                "record_hash": report["record_hash"],
            },
            overwrite=(run_root / "metrics.json").exists(),
        )
        with experiment_lock(root):
            record_test_access(
                root,
                {
                    "event": "access_outcome",
                    "evaluation_id": evaluation_id,
                    "run_id": record["run_id"],
                    "model": record["model"],
                    "seed": record["seed"],
                    "success": True,
                    "reason": None,
                },
            )
        transition_run(
            run_root,
            "completed",
            details={"evaluation_id": evaluation_id, "scientifically_valid": valid},
        )
        results[key] = {"run_id": record["run_id"], "pr_auc": ranking["pr_auc"], "valid": valid}
    with experiment_lock(root):
        current = _read_sealed(root / "experiment.json", "record_hash")
        current.pop("record_hash")
        current.update(state="evaluated", evaluation_id=evaluation_id)
        write_json(root / "experiment.json", _sealed(current, "record_hash"), overwrite=True)
    return {
        "experiment_id": experiment["experiment_id"],
        "evaluation_id": evaluation_id,
        "test_targets": int(len(labels)),
        "runs": results,
    }
