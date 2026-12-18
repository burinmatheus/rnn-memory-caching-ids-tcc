"""Gate inspection on the probe Validation, by class (research.md R-10).

Development diagnostic, never a result: for a cache model, the mean weight of every segment
over the first positive and the first negative Validation windows, with the trigger segment
(segment 1, which holds position 0) beside the uniform 1/N.
"""

from datetime import UTC, datetime
from pathlib import Path

import torch

from ids_experiment.experiments.environment import seed_everything
from ids_experiment.experiments.records import RecordError, read_json, read_run, write_json
from ids_experiment.training.checkpoint import load_checkpoint
from ids_probe_experiment.config import MC_MODELS, ProbeConfig
from ids_probe_experiment.data.loader import ProbeBatches, ProbeTensors
from ids_probe_experiment.data.probe import load_probe
from ids_probe_experiment.models import build


def gate_weights(model, loader, device, limit):
    """Cache weights `[n, N]` of the first `limit` windows of each class."""
    kept = {0: [], 1: []}
    model.eval()
    with torch.inference_mode():
        for features, targets in loader:
            _, weights = model(features.to(device), return_cache_weights=True)
            weights, targets = weights.float().cpu(), targets.cpu()
            for label in (0, 1):
                needed = limit - sum(len(chunk) for chunk in kept[label])
                if needed > 0:
                    kept[label].append(weights[targets == label][:needed])
            if all(sum(len(c) for c in kept[label]) >= limit for label in (0, 1)):
                break
    return {label: torch.cat(chunks) for label, chunks in kept.items()}


def _summary(weights):
    segments = weights.shape[1]
    return {
        "windows": int(weights.shape[0]),
        "mean_weight_by_segment": weights.mean(dim=0).tolist(),
        "trigger_segment_mean_weight": float(weights[:, 0].mean()),
        "trigger_segment_share_at_least_half": float((weights[:, 0] >= 0.5).float().mean()),
        "max_segment_mean_weight": float(weights.mean(dim=0).max()),
        "segments": segments,
        "uniform_weight": 1.0 / segments,
    }


def inspect_run(root, scratch, *, run_id, limit=512, device="cpu"):
    root = Path(root)
    record = read_run(root / run_id)
    if record["model"] not in MC_MODELS:
        raise RecordError("Gate inspection is defined only for gru_mc and rnn_mc")
    if not record.get("best_ref"):
        raise RecordError("The run has no selected checkpoint to inspect")
    config = ProbeConfig.from_dict(read_json(root / run_id / "experiment-config.json"))
    data = record["effective_configuration"]
    seed_everything(
        record["seed"], device=device, cpu_threads=data["reproducibility"]["cpu_threads"]
    )
    arrays = load_probe(config, scratch)
    if arrays.identity["record_hash"] != record["probe_identity_hash"]:
        raise RecordError("The probe on disk is not the one the run trained on")
    tensors = ProbeTensors.place(arrays, device=device, placement="memory")
    checkpoint = load_checkpoint(
        record["best_ref"]["path"],
        expected_sha256=record["best_ref"]["sha256"],
        expected_record=record,
    )
    model = build(data, input_size=len(record["feature_names"])).model
    model.load_state_dict(checkpoint["model_state_dict"])
    model.to(device)
    loader = ProbeBatches(tensors, "validation", batch_size=data["evaluation"]["batch_size"])
    weights = gate_weights(model, loader, device, limit)
    created = datetime.now(UTC)
    result = {
        "schema_version": 1,
        "purpose": "gate diagnostic; never a result",
        "experiment_id": record["experiment_id"],
        "run_id": run_id,
        "model": record["model"],
        "seed": record["seed"],
        "split": "validation",
        "length": data["probe"]["length"],
        "segment_size": data["model"]["segment_size"],
        "checkpoint_sha256": record["best_ref"]["sha256"],
        "selection_rule": "first_windows_of_each_class_in_index_order",
        "requested_limit": limit,
        "negative": _summary(weights[0]),
        "positive": _summary(weights[1]),
        "created_at": created.isoformat(),
    }
    output = root / "inspection" / run_id / "inspection.json"
    write_json(output, result, overwrite=output.exists())
    return {"output": str(output), **result}
