# Copied from src/ids_experiment/evaluation/evaluator.py at bcce942 (feature 006, option B).
# Source sha256: 23a469878f2bb3a19bbbf72b2adcbb0f55fd2aa433edbb81fb95aebecf740d14
# Changes: listed in src/ids_rnn_experiment/COPIES.json; nothing else differs.
"""Test-only evaluation of frozen, selected checkpoints. Never fits; never reopens training.

Each invocation gets one evaluation_id shared by every run it processes. Test is opened
(logged before any byte is read) once per invocation via experiments/protocol.py, and every
run's outcome -- success or failure -- is logged and preserved, never overwritten by a later
attempt. A Test split lacking one of the two classes is a valid, persisted diagnostic
(`scientifically_valid=False`), not an exception, and never enters the final IDS aggregates.
"""

import hashlib
import io
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import numpy as np
import torch

from ids_experiment.data.preparation import materialize_test
from ids_experiment.data.schema import family_group, family_groups
from ids_experiment.data.sequences import TestInputs, TrainingInputs
from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.evaluation.metrics import from_logits, predictions, ranking_metrics
from ids_experiment.experiments.environment import collect_environment, resolve_device
from ids_experiment.experiments.protocol import (
    ProtocolError,
    TestAccessError,
    close_test_access,
    open_test_access,
    read_frozen_protocol,
)
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    read_json,
    read_run,
    transition_run,
    write_bytes,
    write_json,
)
from ids_experiment.training.checkpoint import load_checkpoint
from ids_rnn_experiment.config import sequence_options
from ids_rnn_experiment.evaluation.benchmark import run_benchmark
from ids_rnn_experiment.models.factory import build_model


class EvaluationError(ExperimentError):
    def __init__(self, message, exit_code=ExitCode.DATA):
        super().__init__("EMPTY_TEST", message, exit_code)


def _new_evaluation_id():
    return f"evaluation-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S%fZ')}-{uuid4().hex}"


def _evaluate_run(root, protocol, checkpoint_info, evaluation_id, device, environment):
    run_root = root / checkpoint_info["run_id"]
    record = read_run(run_root)
    checkpoint = load_checkpoint(
        checkpoint_info["checkpoint_path"],
        expected_sha256=checkpoint_info["checkpoint_sha256"],
        expected_record=record,
    )
    built = build_model(
        record["effective_configuration"], input_size=len(protocol["feature_names"])
    )
    model = built.model.to(device)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()

    config = record["effective_configuration"]
    construction = sequence_options(config["sequence"])
    inputs = TestInputs.load(
        protocol["preparation_ref"],
        length=config["sequence"]["length"],
        stride=config["sequence"]["stride"],
        **construction,
    )
    if len(inputs.test) == 0:
        raise EvaluationError("Test partition contains no complete sequences")
    placement = config["runtime"].get("context_placement", "mmap")
    inputs.place_context(placement, device=device)
    # One ordered pass keeps every logit: the fixed reference threshold, the Validation-chosen
    # threshold frozen in the protocol, and the threshold-free scores all derive from it.
    all_logits, all_targets = [], []
    with torch.inference_mode():
        for features, targets in inputs.loader(batch_size=config["evaluation"]["batch_size"]):
            logits = model(features.to(device))
            all_logits.append(logits.detach().cpu().numpy().astype(np.float64))
            all_targets.append(targets.numpy().astype(np.int8))
    all_logits, all_targets = np.concatenate(all_logits), np.concatenate(all_targets)
    counts = from_logits(all_logits, all_targets, threshold=protocol["threshold"])
    metrics = counts.metrics()
    scientifically_valid = metrics["support_attack"] > 0 and metrics["support_normal"] > 0
    validation_threshold = checkpoint_info.get("validation_threshold")
    if validation_threshold is not None and (
        checkpoint.get("validation_threshold") != validation_threshold
    ):
        raise EvaluationError(
            "Frozen validation threshold differs from the selected checkpoint", ExitCode.ARTIFACT
        )
    metrics_at_validation_threshold = (
        from_logits(all_logits, all_targets, threshold=validation_threshold).metrics()
        if validation_threshold is not None
        else None
    )
    ranking = ranking_metrics(all_logits, all_targets)
    diagnostics = _diagnostics(
        protocol["preparation_ref"],
        inputs.test.index,
        all_logits,
        all_targets,
        thresholds={
            "reference": protocol["threshold"],
            "validation": validation_threshold,
        },
        schema=config["preprocessing"]["schema"],
    )

    training_inputs = TrainingInputs.load(
        protocol["preparation_ref"],
        length=config["sequence"]["length"],
        stride=config["sequence"]["stride"],
        train_stride=config["sequence"]["train_stride"],
        **construction,
    )
    training_inputs.place_context(placement, device=device)
    warmup_loader, _ = training_inputs.loaders(
        batch_size=config["evaluation"]["batch_size"], seed=0
    )
    benchmark = run_benchmark(
        model,
        warmup_loader=warmup_loader,
        test_loader=inputs.loader(batch_size=config["evaluation"]["batch_size"]),
        device=device,
        warmup_batches=config["evaluation"]["warmup_batches"],
        benchmark_passes=config["evaluation"]["benchmark_passes"],
        quantile_min_batches=config["evaluation"]["quantile_min_batches"],
        tracking_mode=config["tracking"]["mode"],
        model_state_dict=checkpoint["model_state_dict"],
        model_config=record["effective_configuration"],
        feature_count=len(protocol["feature_names"]),
    )

    created_at, timestamp_ms = (
        datetime.now(UTC).isoformat(),
        int(datetime.now(UTC).timestamp() * 1000),
    )
    # Feature 004: one logit per Test window, in index order, so that a later comparison
    # between constructions can intersect targets by flow_id without reopening Test.
    predictions_record = _write_predictions(
        run_root / f"evaluations/{evaluation_id}",
        all_logits,
        inputs.test.index,
        evaluation_id,
        record["run_id"],
    )
    index_record = inputs.test.index.to_dict()
    evaluation = _sealed(
        {
            "schema_version": 1,
            "experiment_id": protocol["experiment_id"],
            "experiment_kind": protocol["experiment_kind"],
            "evaluation_id": evaluation_id,
            "protocol_id": protocol["protocol_id"],
            "protocol_hash": protocol["protocol_hash"],
            "run_id": record["run_id"],
            "model": record["model"],
            "seed": record["seed"],
            "split": "test",
            "checkpoint_hash": checkpoint_info["checkpoint_sha256"],
            "threshold": protocol["threshold"],
            "metrics": metrics,
            "validation_threshold": validation_threshold,
            "metrics_at_validation_threshold": metrics_at_validation_threshold,
            "ranking": ranking,
            "diagnostics": diagnostics,
            "sequence": {
                **construction,
                "algorithm": index_record["algorithm"],
                "sequence_index_hash": index_record["sequence_index_hash"],
                "targets_flow_ids_hash": index_record.get("targets_flow_ids_hash"),
                "num_sequences": index_record["num_sequences"],
            },
            "coverage": index_record.get("coverage"),
            "predictions_ref": predictions_record,
            "scientifically_valid": scientifically_valid,
            "benchmark": benchmark,
            "environment": environment,
            "created_at": created_at,
            "timestamp_ms": timestamp_ms,
        },
        "record_hash",
    )
    write_json(run_root / f"evaluations/{evaluation_id}/metrics.json", evaluation)
    if scientifically_valid:
        write_json(
            run_root / "metrics.json",
            {
                "schema_version": 1,
                "evaluation_id": evaluation_id,
                "reference": f"evaluations/{evaluation_id}/metrics.json",
                "record_hash": evaluation["record_hash"],
            },
            overwrite=True,
        )
    return evaluation


def _write_predictions(directory, logits, index, evaluation_id, run_id):
    """Persist `predictions.npy` (float32, index order) and its sealed descriptor."""
    values = np.asarray(logits, dtype=np.float32)
    buffer = io.BytesIO()
    np.save(buffer, values, allow_pickle=False)
    payload = buffer.getvalue()
    digest = hashlib.sha256(payload).hexdigest()
    write_bytes(directory / "predictions.npy", payload)
    metadata = index.to_dict()
    descriptor = {
        "schema_version": 1,
        "evaluation_id": evaluation_id,
        "run_id": run_id,
        "algorithm": metadata["algorithm"],
        "sequence_index_hash": metadata["sequence_index_hash"],
        "targets_flow_ids_hash": metadata.get(
            "targets_flow_ids_hash", metadata.get("flow_ids_hash")
        ),
        "num_sequences": int(values.size),
        "dtype": "float32",
        "predictions_sha256": digest,
    }
    write_json(directory / "predictions.json", descriptor)
    return {
        "path": "predictions.npy",
        "descriptor": "predictions.json",
        "num_sequences": int(values.size),
        "predictions_sha256": digest,
    }


def target_positions(index):
    """Position of every window target inside `<split>/*.npy`, for either index algorithm."""
    if hasattr(index, "partition_positions"):
        return np.asarray(index.partition_positions())
    return np.array([index.entry(i)["end"] - 1 for i in range(len(index))], dtype=np.int64)


def _window_files(index, block_files):
    """Capture file of every window's target, in index order."""
    if hasattr(index, "partition_positions"):
        # entity_history_v1: `EntitySequenceIndex._block_of` for every window in one search.
        # One `entry` per window rebuilt its whole record, minutes for ~6 M Test windows.
        starts = np.array([block["start"] for block in index.blocks], dtype=np.int64)
        which = np.searchsorted(starts, np.asarray(index.partition_positions()), side="right")
        names = np.array([block_files[block["block_id"]] for block in index.blocks], dtype=object)
        return names[which - 1]
    window_file = np.empty(len(index), dtype=object)
    for position in range(len(index)):
        window_file[position] = block_files[index.entry(position)["block_id"]]
    return window_file


def _diagnostics(preparation_ref, index, logits, targets, *, thresholds, schema=None):
    """Recall per attack family (and per pre-registered group) and FPR per source file.

    Families come from the persisted `families.npy` written beside the binary target; they
    are a post-hoc breakdown of an already authorized evaluation, never a selection input.
    Absent family codes (older preparations) yield an explicit unavailability, not zeros.
    Feature 005: with `attempted.npy` beside the families, recall per family is also given
    without the `Attempted` flows, and groups follow the schema (`family_groups(schema)`).
    """
    root = Path(preparation_ref)
    families_path = root / "test/families.npy"
    if not families_path.exists():
        return {"available": False, "reason": "families_not_persisted_by_preparation"}
    codes = np.load(families_path, mmap_mode="r", allow_pickle=False)
    registry = read_json(root / "test/families.json")["codes"]
    positions = target_positions(index)
    window_family = np.asarray(codes)[positions].astype(np.int64)
    attempted_path = root / "test/attempted.npy"
    window_attempted = None
    if attempted_path.exists():
        attempted = np.load(attempted_path, mmap_mode="r", allow_pickle=False)
        window_attempted = np.asarray(attempted)[positions].astype(np.int64) >= 0
    block_files = {
        block["block_id"]: f"{block['capture_id']}:{block['boundary_id']}" for block in index.blocks
    }
    window_file = _window_files(index, block_files)
    groups = {name: family_group(name, schema) for name in registry}
    result = {
        "available": True,
        "family_codes": registry,
        "family_groups": {name: group for name, group in groups.items() if group is not None},
        "family_group_registry": family_groups(schema),
        "attempted_available": window_attempted is not None,
        "by_threshold": {},
    }
    for name, threshold in thresholds.items():
        if threshold is None:
            result["by_threshold"][name] = None
            continue
        predicted = predictions(logits, threshold)
        by_family = {}
        excluding_attempted = {} if window_attempted is not None else None
        attempted_fraction = {} if window_attempted is not None else None
        for code in np.unique(window_family):
            mask = window_family == code
            positives = mask & (targets == 1)
            negatives = mask & (targets == 0)
            by_family[registry[int(code)]] = {
                "support": int(mask.sum()),
                "recall": float(predicted[positives].mean()) if positives.any() else None,
                "fpr": float(predicted[negatives].mean()) if negatives.any() else None,
            }
            if window_attempted is not None and positives.any():
                successful = positives & ~window_attempted
                excluding_attempted[registry[int(code)]] = {
                    "support_attack": int(successful.sum()),
                    "recall": (float(predicted[successful].mean()) if successful.any() else None),
                }
                attempted_fraction[registry[int(code)]] = float(window_attempted[positives].mean())
        by_group = {}
        for group in ("sequential_structure_expected", "controls_no_structure_expected", "other"):
            members = [f for f in by_family if groups.get(f) == group]
            mask = np.isin(window_family, [registry.index(f) for f in members])
            positives = mask & (targets == 1)
            by_group[group] = {
                "families": members,
                "support_attack": int(positives.sum()),
                "recall": float(predicted[positives].mean()) if positives.any() else None,
            }
        by_file = {}
        for name_file in sorted(set(window_file.tolist())):
            mask = window_file == name_file
            positives = mask & (targets == 1)
            negatives = mask & (targets == 0)
            by_file[name_file] = {
                "support_attack": int(positives.sum()),
                "support_normal": int(negatives.sum()),
                "recall": float(predicted[positives].mean()) if positives.any() else None,
                "fpr": float(predicted[negatives].mean()) if negatives.any() else None,
            }
        result["by_threshold"][name] = {
            "threshold": threshold,
            "recall_by_family": by_family,
            "recall_by_family_group": by_group,
            "by_capture_file": by_file,
        }
        if window_attempted is not None:
            # Only schemas with an Attempted column add these keys: 2017 records keep
            # their exact shape.
            result["by_threshold"][name]["recall_by_family_excluding_attempted"] = (
                excluding_attempted
            )
            result["by_threshold"][name]["attempted_fraction_by_family"] = attempted_fraction
    return result


def evaluate_experiment(root, *, device):
    root = Path(root)
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    if experiment["state"] == "draft":
        raise TestAccessError("evaluate requires a frozen protocol; this experiment is a draft")
    protocol = read_frozen_protocol(root)
    if protocol["experiment_id"] != experiment["experiment_id"]:
        raise ProtocolError("Frozen protocol does not belong to this experiment")
    resolved_device = resolve_device(device)
    evaluation_id = _new_evaluation_id()
    access = open_test_access(root, evaluation_id=evaluation_id)  # before any Test byte is read
    environment = collect_environment(device=resolved_device, tracking_mode="disabled")
    outcomes = []
    results = {}
    try:
        materialize_test(protocol["preparation_ref"])
        for key, checkpoint_info in protocol["checkpoints"].items():
            run_root = root / checkpoint_info["run_id"]
            try:
                if read_run(run_root)["state"] == "evaluating":
                    # An earlier invocation lost its runtime while scoring this run, before
                    # any outcome was recorded: hand it back to `selected`, on the record.
                    transition_run(
                        run_root,
                        "selected",
                        details={
                            "evaluation_id": evaluation_id,
                            "reason": "evaluation_interrupted_by_a_lost_runtime",
                        },
                    )
                transition_run(run_root, "evaluating", details={"evaluation_id": evaluation_id})
                evaluation = _evaluate_run(
                    root, protocol, checkpoint_info, evaluation_id, resolved_device, environment
                )
                transition_run(
                    run_root,
                    "completed",
                    details={
                        "evaluation_id": evaluation_id,
                        "scientifically_valid": evaluation["scientifically_valid"],
                    },
                )
                outcomes.append(
                    {
                        "run_id": checkpoint_info["run_id"],
                        "model": checkpoint_info["model"],
                        "seed": checkpoint_info["seed"],
                        "success": evaluation["scientifically_valid"],
                        "reason": None if evaluation["scientifically_valid"] else "missing_class",
                    }
                )
                results[key] = evaluation
            except Exception as exc:
                transition_run(
                    run_root,
                    "selected",
                    details={"evaluation_id": evaluation_id, "reason": type(exc).__name__},
                )
                outcomes.append(
                    {
                        "run_id": checkpoint_info["run_id"],
                        "model": checkpoint_info["model"],
                        "seed": checkpoint_info["seed"],
                        "success": False,
                        "reason": type(exc).__name__,
                    }
                )
                raise
    finally:
        access_summary = close_test_access(root, evaluation_id=evaluation_id, outcomes=outcomes)
    benchmark_comparable, benchmark_reason = _benchmark_pair_equivalence(results)
    return {
        "status": access_summary["state"],
        "evaluation_id": evaluation_id,
        "protocol_id": protocol["protocol_id"],
        "prior_test_access": access["prior_test_access"],
        "benchmark_comparable": benchmark_comparable,
        "benchmark_comparable_reason": benchmark_reason,
        "results": {
            key: {
                "run_id": evaluation["run_id"],
                "model": evaluation["model"],
                "seed": evaluation["seed"],
                "scientifically_valid": evaluation["scientifically_valid"],
                "metrics": evaluation["metrics"],
                "benchmark_available": evaluation["benchmark"]["available"],
            }
            for key, evaluation in results.items()
        },
    }


def _benchmark_pair_equivalence(results):
    """Cost is only comparable across the pair under equivalent device/tracking conditions.

    Divergence invalidates the *cost* comparison alone; it never touches IDS metrics.
    """
    entries = list(results.values())
    if len(entries) < 2:
        return None, "fewer_than_two_runs"
    if not all(entry["benchmark"]["available"] for entry in entries):
        return False, "benchmark_unavailable_for_at_least_one_run"
    contexts = {
        (
            context["mode"],
            context["service_state_before"],
            context["service_state_after"],
        )
        for context in (entry["benchmark"]["tracking_context"] for entry in entries)
    }
    if len(contexts) != 1:
        return False, "divergent_tracking_context_across_the_pair"
    return True, None
