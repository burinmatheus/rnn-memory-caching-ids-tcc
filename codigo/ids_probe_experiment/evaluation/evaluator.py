"""One opening of the probe Test per experiment (research.md R-09).

Every selected run is scored on the probe Test at the frozen checkpoint, its predictions are
persisted with their hash, and the cost is measured by the feature 006 benchmark imported
unchanged. Runs that failed numerically stay in the protocol without an evaluation.
"""

import hashlib
import io
import uuid
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch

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
from ids_probe_experiment.config import ProbeConfig
from ids_probe_experiment.data.loader import ProbeBatches, ProbeTensors
from ids_probe_experiment.data.probe import load_probe
from ids_probe_experiment.experiments.protocol import (
    TEST_KIND,
    read_protocol,
    record_test_access,
)
from ids_probe_experiment.models import build
from ids_rnn_experiment.evaluation.benchmark import run_benchmark


def _now():
    instant = datetime.now(UTC)
    return instant, instant.isoformat(), int(instant.timestamp() * 1000)


def score(model, loader, device):
    """Logits and targets of a partition, in window order (pair-major: negative, positive)."""
    logits, targets = [], []
    model.eval()
    with torch.inference_mode():
        for features, batch_targets in loader:
            logits.append(model(features.to(device)).float().cpu().numpy())
            targets.append(batch_targets.cpu().numpy())
    return np.concatenate(logits).astype(np.float32), np.concatenate(targets).astype(np.int8)


def _predictions(directory, logits, evaluation_id, run_id):
    buffer = io.BytesIO()
    np.save(buffer, logits, allow_pickle=False)
    payload = buffer.getvalue()
    digest = hashlib.sha256(payload).hexdigest()
    write_bytes(directory / "predictions.npy", payload)
    descriptor = {
        "schema_version": 1,
        "evaluation_id": evaluation_id,
        "run_id": run_id,
        "num_windows": int(logits.size),
        "order": "pair_major_negative_then_positive",
        "dtype": "float32",
        "predictions_sha256": digest,
    }
    write_json(directory / "predictions.json", descriptor)
    return {
        "path": "predictions.npy",
        "descriptor": "predictions.json",
        "num_windows": int(logits.size),
        "predictions_sha256": digest,
    }


def evaluate_experiment(root, scratch, *, device):
    root = Path(root)
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    if experiment["state"] != "frozen":
        raise RecordError("Only a frozen, never evaluated experiment opens the probe Test")
    protocol = read_protocol(root)
    config = ProbeConfig.from_dict(experiment["configuration"])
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
    arrays = load_probe(config, scratch)
    if arrays.identity["record_hash"] != protocol["probe_identity_hash"]:
        raise RecordError("The probe on disk is not the one the protocol froze")
    tensors = ProbeTensors.place(
        arrays, device=device, placement=data["runtime"]["context_placement"]
    )
    evaluation = data["evaluation"]
    instant, _, _ = _now()
    evaluation_id = f"evaluation-{instant.strftime('%Y%m%dT%H%M%S%fZ')}-{uuid.uuid4().hex}"
    with experiment_lock(root):
        record_test_access(
            root,
            {"event": "access_intent", "evaluation_id": evaluation_id, "prior_test_access": False},
        )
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
        test_loader = ProbeBatches(tensors, "test", batch_size=evaluation["batch_size"])
        logits, targets = score(model, test_loader, device)
        metrics = from_logits(logits, targets, threshold=protocol["threshold"]).metrics()
        at_validation = from_logits(
            logits, targets, threshold=entry["validation_threshold"]
        ).metrics()
        ranking = ranking_metrics(logits, targets)
        directory = run_root / "evaluations" / evaluation_id
        predictions = _predictions(directory, logits, evaluation_id, record["run_id"])
        benchmark = run_benchmark(
            model,
            warmup_loader=ProbeBatches(tensors, "train", batch_size=evaluation["batch_size"]),
            test_loader=ProbeBatches(tensors, "test", batch_size=evaluation["batch_size"]),
            device=device,
            warmup_batches=evaluation["warmup_batches"],
            benchmark_passes=evaluation["benchmark_passes"],
            quantile_min_batches=evaluation["quantile_min_batches"],
            tracking_mode="disabled",
            feature_count=len(record["feature_names"]),
        )
        valid = ranking["pr_auc"] is not None and not metrics["unavailable_reasons"]
        _, created_at, timestamp_ms = _now()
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
                "learned_epoch": entry["learned_epoch"],
                "threshold": protocol["threshold"],
                "metrics": metrics,
                "validation_threshold": entry["validation_threshold"],
                "metrics_at_validation_threshold": at_validation,
                "ranking": ranking,
                "predictions_ref": predictions,
                "scientifically_valid": valid,
                "benchmark": benchmark,
                "environment": environment,
                "created_at": created_at,
                "timestamp_ms": timestamp_ms,
            },
            "record_hash",
        )
        write_json(directory / "metrics.json", report)
        pointer = {
            "schema_version": 1,
            "evaluation_id": evaluation_id,
            "reference": f"evaluations/{evaluation_id}/metrics.json",
            "record_hash": report["record_hash"],
        }
        write_json(
            run_root / "metrics.json", pointer, overwrite=(run_root / "metrics.json").exists()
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
        "runs": results,
    }
