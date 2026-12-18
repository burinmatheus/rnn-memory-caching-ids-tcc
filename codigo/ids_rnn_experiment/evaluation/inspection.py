# Copied from src/ids_experiment/evaluation/inspection.py at bcce942 (feature 006, option B).
# Source sha256: 740127ea8dc67841340a01b8bfc92416e75fc05337344cdbf22ca9d366db9f5e
# Changes: listed in src/ids_rnn_experiment/COPIES.json; nothing else differs.
"""Cache-weight inspection for the Memory Caching model.

Read-only: it loads an already-selected checkpoint, runs eval-mode forwards, and writes a
local artifact. It never touches a run's own scientific state, and Test is only readable
once a real `evaluate` invocation has already opened it under a frozen protocol (US-007) --
inspection itself never opens Test, and it stays out of any benchmark timing.
"""

from pathlib import Path

import numpy as np
import torch

from ids_experiment.data.preparation import materialize_test
from ids_experiment.data.sequences import EntitySequenceIndex, TestInputs, TrainingInputs
from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.environment import resolve_device
from ids_experiment.experiments.protocol import TestAccessError, require_test_opened
from ids_experiment.experiments.records import read_json, read_run, write_json
from ids_experiment.training.checkpoint import load_checkpoint
from ids_rnn_experiment.config import sequence_options
from ids_rnn_experiment.models.factory import build_model

__all__ = ["InspectionError", "TestAccessError", "inspect_run"]


class InspectionError(ExperimentError):
    def __init__(self, message, exit_code=ExitCode.CONFIGURATION):
        super().__init__("INSPECTION_ERROR", message, exit_code)


def _segments(length, segment_size):
    starts = list(range(0, length, segment_size))
    return [{"start": start, "end": min(start + segment_size, length)} for start in starts]


def _same_partition(run_root, record, split, inputs, dataset):
    """Prove an imported preparation holds the run's own windows before inspecting it.

    A run trained elsewhere (Colab) records absolute paths that do not exist here, and a
    re-prepared copy carries a new `preparation_id` and a platform-dependent
    `preparation_hash`. What must be identical is the science: the feature set and the exact
    flow identities, blocks and window index of the inspected partition, which the run
    persisted in `sequence-<split>.json` when it was created.
    """
    recorded = read_json(run_root / f"sequence-{split}.json")
    if isinstance(dataset.index, EntitySequenceIndex):
        # Entity windows are identified by their ordered targets (FR-311), not by blocks.
        checks = {
            "feature_names": inputs.preparation["feature_names"] == record["feature_names"],
            "targets_flow_ids_hash": dataset.index.targets_flow_ids_hash
            == recorded.get("targets_flow_ids_hash"),
            "key": dataset.index.key == recorded.get("key"),
            "num_sequences": len(dataset) == recorded["num_sequences"],
        }
    else:
        checks = {
            "feature_names": inputs.preparation["feature_names"] == record["feature_names"],
            "flow_ids_hash": dataset.index.flow_ids_hash == recorded["flow_ids_hash"],
            "blocks": dataset.index.blocks == recorded["blocks"],
            "num_sequences": len(dataset) == recorded["num_sequences"],
        }
    if not all(checks.values()):
        failed = sorted(name for name, ok in checks.items() if not ok)
        raise InspectionError(
            f"The preparation at --preparation-path is not the run's {split} partition: "
            + ", ".join(failed)
            + " differ"
        )
    return {
        "preparation_id": inputs.preparation["preparation_id"],
        "run_preparation_id": record["preparation_id"],
        "verified": sorted(checks),
    }


TARGET_CLASSES = ("any", "attack", "benign")


def _selected_positions(dataset, limit, targets):
    """First `limit` windows in index order, optionally restricted to one target class.

    The class comes from the partition's own labels (Validation, or Test already opened);
    the rule is recorded in the artifact. Choosing windows *with* an attack is what lets the
    gate be read where a distant cue may exist; it is a diagnostic filter, never a result.
    """
    if targets == "any":
        return list(range(min(limit, len(dataset))))
    wanted = 1 if targets == "attack" else 0
    if isinstance(dataset.index, EntitySequenceIndex):
        labels = np.asarray(dataset.labels[dataset.index.partition_positions()])
    else:
        labels = np.array(
            [dataset.labels[dataset.index.entry(i)["end"] - 1] for i in range(len(dataset))]
        )
    return [int(i) for i in np.flatnonzero(labels == wanted)[:limit]]


def inspect_run(
    run_root,
    *,
    split,
    limit,
    output,
    device=None,
    checkpoint_path=None,
    preparation_path=None,
    targets="any",
):
    if split not in ("validation", "test"):
        raise InspectionError(f"Unsupported split: {split!r}")
    if type(limit) is not int or limit < 1:
        raise InspectionError("--limit must be a positive integer")
    if targets not in TARGET_CLASSES:
        raise InspectionError(f"--targets must be one of {TARGET_CLASSES}")
    if preparation_path is not None and split != "validation":
        raise InspectionError("--preparation-path is only defined for the validation split")
    run_root = Path(run_root)
    record = read_run(run_root)
    if record["model"] != "rnn_mc":
        raise InspectionError("Cache inspection is only defined for the rnn_mc model")
    if record["best_ref"] is None:
        raise InspectionError("The run has no selected checkpoint to inspect", ExitCode.ARTIFACT)
    if split == "test":
        # Test must already be open from a real evaluate() call; inspection never opens it.
        require_test_opened(run_root.parent, purpose=f"inspect:{run_root.name}")
    config = record["effective_configuration"]
    resolved_device = resolve_device(device if device is not None else config["runtime"]["device"])
    # A relocated checkpoint is still held to the run's recorded bytes and controls.
    checkpoint = load_checkpoint(
        record["best_ref"]["path"] if checkpoint_path is None else checkpoint_path,
        expected_sha256=record["best_ref"]["sha256"],
        expected_record=record,
    )
    built = build_model(config, input_size=len(record["feature_names"]))
    model = built.model.to(resolved_device)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()

    location_overrides = None
    construction = sequence_options(config["sequence"])
    if split == "validation":
        inputs = TrainingInputs.load(
            record["preparation_ref"] if preparation_path is None else preparation_path,
            length=config["sequence"]["length"],
            stride=config["sequence"]["stride"],
            train_stride=config["sequence"]["train_stride"],
            **construction,
        )
        dataset = inputs.validation
        if preparation_path is not None:
            location_overrides = {
                "checkpoint_path": None if checkpoint_path is None else str(checkpoint_path),
                "preparation_path": str(preparation_path),
                "partition_identity": _same_partition(run_root, record, split, inputs, dataset),
            }
    else:
        materialize_test(record["preparation_ref"])
        dataset = TestInputs.load(
            record["preparation_ref"],
            length=config["sequence"]["length"],
            stride=config["sequence"]["stride"],
            **construction,
        ).test
    if location_overrides is None and checkpoint_path is not None:
        location_overrides = {"checkpoint_path": str(checkpoint_path), "preparation_path": None}
    positions = _selected_positions(dataset, limit, targets)
    if not positions:
        raise InspectionError(f"No {split} window has a {targets} target", ExitCode.DATA)
    segments = _segments(config["sequence"]["length"], config["model"]["segment_size"])
    entity_index = isinstance(dataset.index, EntitySequenceIndex)

    samples = []
    with torch.inference_mode():
        # First `limit` IDs in the fixed, publication-ordered index (optionally of one target
        # class): no post-hoc selection by how the weights happen to look.
        for position in positions:
            entry = dataset.index.entry(position)
            x, y = dataset[position]
            logits, weights = model(x.unsqueeze(0).to(resolved_device), return_cache_weights=True)
            sample = {
                "index_position": position,
                "target_flow_id": entry["target_flow_id"],
                "block_id": entry["block_id"],
                "target_label": int(y.item()),
                "logit": float(logits.item()),
                "cache_weights": [float(value) for value in weights.squeeze(0).tolist()],
            }
            if entity_index:
                sample.update(
                    {
                        "entity_key": entry["entity_key"],
                        "availability_span_ranks": entry["availability_span_ranks"],
                        "availability_span_seconds": entry["availability_span_seconds"],
                        "context_partitions": entry["context_partitions"],
                    }
                )
            samples.append(sample)

    # Mean weight per segment over the inspected windows: the probe's pre-registered gate
    # criterion compares the segment holding the distant cue against the uniform 1/N.
    stacked = torch.tensor([sample["cache_weights"] for sample in samples], dtype=torch.float64)
    result = {
        "schema_version": 1,
        "run_id": record["run_id"],
        "experiment_id": record["experiment_id"],
        "checkpoint_sha256": record["best_ref"]["sha256"],
        "architecture_version": model.architecture_version,
        "split": split,
        "requested_limit": limit,
        "targets": targets,
        "selection_rule": "first_n_in_index_order"
        if targets == "any"
        else f"first_n_by_target_label={targets}",
        "purpose": "gate diagnostic; never a result",
        "sequence": {
            **construction,
            "algorithm": dataset.index.to_dict()["algorithm"],
            "sequence_index_hash": dataset.index.index_hash,
        },
        "num_samples": len(samples),
        "sequence_length": config["sequence"]["length"],
        "segment_size": config["model"]["segment_size"],
        "segments": segments,
        "mean_cache_weights_by_segment": [float(v) for v in stacked.mean(dim=0).tolist()],
        "uniform_weight": 1 / len(segments),
        "device": resolved_device,
        "location_overrides": location_overrides,
        "samples": samples,
    }
    output_path = Path(output) / "inspection.json"
    write_json(output_path, result)
    return {
        "status": "ok",
        "run_id": record["run_id"],
        "experiment_id": record["experiment_id"],
        "split": split,
        "num_samples": len(samples),
        "output": str(output_path),
    }
