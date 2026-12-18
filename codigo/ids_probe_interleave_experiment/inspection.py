"""Gate inspection of the interleaved probe, by class (plan R-06).

For a cache run, the first `limit` positive and the first `limit` negative Validation windows (in
index order) are scored with the selected checkpoint. Segment `i` of a window covers positions
`[i * S, (i + 1) * S)`. Per window, from `streams`:
- the target segment holds the first flow of stream 0 (the trigger in a positive window);
- the distractor-trigger segments hold the first flow of every positive distractor, minus the
  target segment when they coincide (the coincidence is reported apart).
Per class: the mean weight of the target segment, the mean over windows of the mean weight of the
distractor-trigger segments, the mean weight of the last segment, the uniform 1/N, the share of
windows with the target segment weight at least 0.5 and the coincidence share. H-G (spec) is
`selective` when, in the positive windows, the target segment mean is at least 0.5 and above the
distractor-trigger mean.
"""

from datetime import UTC, datetime
from pathlib import Path

import torch

from ids_experiment.experiments.environment import seed_everything
from ids_experiment.experiments.records import RecordError, read_json, read_run, write_json
from ids_experiment.training.checkpoint import load_checkpoint
from ids_probe_experiment.models import build
from ids_probe_interleave_experiment.config import ProbeInterleaveConfig
from ids_probe_interleave_experiment.interleave import load_interleaved
from ids_probe_interleave_experiment.loader import InterleavedBatches, InterleavedTensors

SELECTIVE = 0.5


def segment_masks(streams, positives, segment_size):
    """Target and distractor-trigger segment masks `[B, N]` and the coincidence `[B]`."""
    batch, length = streams.shape
    segments = length // segment_size
    first = torch.zeros_like(streams, dtype=torch.bool)
    k = int(streams.max()) + 1 if streams.numel() else 1
    for stream in range(k):
        is_stream = streams == stream
        has = is_stream.any(dim=1)
        position = is_stream.to(torch.int8).argmax(dim=1)
        first[torch.arange(batch)[has], position[has]] = True
    segment_of = torch.arange(length) // segment_size
    target_position = (streams == 0).to(torch.int8).argmax(dim=1)
    target = torch.zeros(batch, segments, dtype=torch.bool)
    target[torch.arange(batch), segment_of[target_position]] = True
    distractor = torch.zeros(batch, segments, dtype=torch.bool)
    triggered = first & (streams > 0) & positives.gather(1, streams)
    rows, columns = triggered.nonzero(as_tuple=True)
    distractor[rows, segment_of[columns]] = True
    coincide = (distractor & target).any(dim=1)
    return target, distractor & ~target, coincide


def _summary(weights, target, distractor, coincide):
    if not len(weights):
        return {"windows": 0}
    segments = weights.shape[1]
    target_weight = (weights * target).sum(dim=1)
    has_distractor = distractor.any(dim=1)
    distractor_weight = (weights * distractor).sum(dim=1) / distractor.sum(dim=1).clamp(min=1)
    return {
        "windows": int(weights.shape[0]),
        "segments": segments,
        "uniform_weight": 1.0 / segments,
        "mean_weight_by_segment": weights.mean(dim=0).tolist(),
        "target_segment_mean_weight": float(target_weight.mean()),
        "target_segment_share_at_least_half": float((target_weight >= SELECTIVE).float().mean()),
        "distractor_trigger_segment_mean_weight": (
            float(distractor_weight[has_distractor].mean()) if has_distractor.any() else None
        ),
        "windows_with_distractor_triggers": int(has_distractor.sum()),
        "last_segment_mean_weight": float(weights[:, -1].mean()),
        "target_and_distractor_coincide_share": float(coincide.float().mean()),
    }


def reading(positive):
    """H-G: `selective` or `other` from the positive-window summary."""
    target = positive.get("target_segment_mean_weight")
    distractor = positive.get("distractor_trigger_segment_mean_weight")
    if target is None:
        return None
    if target >= SELECTIVE and (distractor is None or target > distractor):
        return "selective"
    return "other"


def inspect_run(root, scratch, *, run_id, limit=512, device="cpu"):
    root = Path(root)
    record = read_run(root / run_id)
    if record["model"] != "gru_mc":
        raise RecordError("Gate inspection is defined only for gru_mc")
    if not record.get("best_ref"):
        raise RecordError("The run has no selected checkpoint to inspect")
    config = ProbeInterleaveConfig.from_dict(read_json(root / run_id / "experiment-config.json"))
    data = record["effective_configuration"]
    seed_everything(
        record["seed"], device=device, cpu_threads=data["reproducibility"]["cpu_threads"]
    )
    arrays = load_interleaved(config, scratch)
    if arrays.identity["record_hash"] != record["probe_identity_hash"]:
        raise RecordError("The probe on disk is not the one the run trained on")
    tensors = InterleavedTensors.place(arrays, device=device, placement="memory")
    checkpoint = load_checkpoint(
        record["best_ref"]["path"],
        expected_sha256=record["best_ref"]["sha256"],
        expected_record=record,
    )
    model = build(data, input_size=len(record["feature_names"])).model
    model.load_state_dict(checkpoint["model_state_dict"])
    model.to(device)
    model.eval()
    segment_size = data["model"]["segment_size"]
    loader = InterleavedBatches(tensors, "validation", batch_size=data["evaluation"]["batch_size"])
    kept = {
        label: {"weights": [], "target": [], "distractor": [], "coincide": []} for label in (0, 1)
    }
    with torch.inference_mode():
        for windows, features, streams, targets in loader.batches():
            _, weights = model(features.to(device), return_cache_weights=True)
            weights = weights.float().cpu()
            streams, windows = streams.cpu(), windows.cpu()
            if weights.shape[1] != streams.shape[1] // segment_size:
                raise RecordError("The cache weights do not cover one weight per segment")
            pair = windows // 2
            positives = torch.cat(
                [
                    ((windows % 2) == 1)[:, None],
                    tensors.distractor_positive["validation"][pair].cpu(),
                ],
                dim=1,
            )
            target, distractor, coincide = segment_masks(streams, positives, segment_size)
            labels = targets.cpu().long()
            for label in (0, 1):
                needed = limit - sum(len(chunk) for chunk in kept[label]["weights"])
                if needed <= 0:
                    continue
                chosen = (labels == label).nonzero().flatten()[:needed]
                kept[label]["weights"].append(weights[chosen])
                kept[label]["target"].append(target[chosen])
                kept[label]["distractor"].append(distractor[chosen])
                kept[label]["coincide"].append(coincide[chosen])
            if all(sum(len(c) for c in kept[label]["weights"]) >= limit for label in (0, 1)):
                break
    summaries = {
        label: _summary(*(torch.cat(kept[label][name]) for name in kept[label])) for label in (0, 1)
    }
    result = {
        "schema_version": 1,
        "purpose": "gate diagnostic of the interleaved probe (H-G)",
        "experiment_id": record["experiment_id"],
        "run_id": run_id,
        "model": record["model"],
        "seed": record["seed"],
        "split": "validation",
        "k": data["interleave"]["k"],
        "length": arrays.length,
        "segment_size": segment_size,
        "checkpoint_sha256": record["best_ref"]["sha256"],
        "selection_rule": "first_windows_of_each_class_in_index_order",
        "requested_limit": limit,
        "negative": summaries[0],
        "positive": summaries[1],
        "reading": reading(summaries[1]),
        "created_at": datetime.now(UTC).isoformat(),
    }
    output = root / "inspection" / run_id / "inspection.json"
    write_json(output, result, overwrite=output.exists())
    return {"output": str(output), **result}
