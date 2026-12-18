"""Atomic, restricted tensor checkpoints with external content hashes.

Epoch snapshots are immutable. best.pt/last.pt are convenience copies, not the identity
of historical selections; last always refers to an already-persisted immutable best.
"""

import io
import math
from pathlib import Path

import torch

from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.records import (
    file_hash,
    hash_json,
    read_json,
    write_bytes,
    write_json,
)


class CheckpointError(ExperimentError):
    def __init__(self, message):
        super().__init__("CHECKPOINT_MISMATCH", message, ExitCode.ARTIFACT)


def _restricted(value):
    if isinstance(value, torch.Tensor):
        if value.is_floating_point() and not torch.isfinite(value).all():
            raise CheckpointError("Checkpoint contains nonfinite tensors")
    elif isinstance(value, dict):
        if not all(type(key) in (str, int) for key in value):
            raise CheckpointError("Invalid checkpoint mapping key")
        for item in value.values():
            _restricted(item)
    elif type(value) in (tuple, list):
        for item in value:
            _restricted(item)
    elif type(value) not in (str, int, float, bool, type(None)):
        raise CheckpointError("Checkpoint accepts only tensors and primitive values")
    elif type(value) is float and not math.isfinite(value):
        raise CheckpointError("Checkpoint contains a nonfinite number")


def checkpoint_hashes(record):
    return {
        "configuration": record["configuration_hash"],
        "preparation": record["preparation_hash"],
        "features": hash_json(record["feature_names"]),
        "sequences": record["sequence_hashes"],
        "code": record["environment"]["code_hash"],
        "lock": record["environment"]["lock_hash"],
    }


def save_checkpoint(directory, payload, *, kind):
    if kind not in ("best", "last") or type(payload.get("completed_epoch")) is not int:
        raise CheckpointError("Invalid checkpoint kind/epoch")
    _restricted(payload)
    directory = Path(directory)
    if directory.is_symlink():
        raise CheckpointError("Checkpoint directory must not be a symlink")
    snapshot = directory / f"epoch-{payload['completed_epoch']:06d}-{kind}.pt"
    buffer = io.BytesIO()
    torch.save({**payload, "kind": kind}, buffer)
    serialized = buffer.getvalue()
    write_bytes(snapshot, serialized)
    reference = {
        "path": str(snapshot.resolve()),
        "sha256": file_hash(snapshot),
        "epoch": payload["completed_epoch"],
        "kind": kind,
    }
    write_json(snapshot.with_suffix(".pt.sha256.json"), reference)
    alias = directory / f"{kind}.pt"
    write_bytes(alias, serialized, overwrite=True)
    write_json(alias.with_suffix(".pt.sha256.json"), reference, overwrite=True)
    return reference


def load_checkpoint(path, *, expected_sha256=None, expected_record=None):
    path = Path(path)
    if path.suffix != ".pt" or path.is_symlink() or any(p.is_symlink() for p in path.parents):
        raise CheckpointError("Only trusted local .pt files without symlinks are supported")
    try:
        if expected_sha256 is None:
            expected_sha256 = read_json(path.with_suffix(".pt.sha256.json"))["sha256"]
        if file_hash(path) != expected_sha256:
            raise CheckpointError("Checkpoint byte hash mismatch")
        payload = torch.load(path, map_location="cpu", weights_only=True)
        _restricted(payload)
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise CheckpointError("Unsupported checkpoint schema")
        if expected_record is not None:
            if (
                payload["hashes"] != checkpoint_hashes(expected_record)
                or payload["model_name"] != expected_record["model"]
                or payload["seed"] != expected_record["seed"]
                or payload["configuration"] != expected_record["effective_configuration"]
            ):
                raise CheckpointError("Checkpoint scientific controls differ from the run")
        if file_hash(path) != expected_sha256:
            raise CheckpointError("Checkpoint changed while being loaded")
        return payload
    except CheckpointError:
        raise
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        raise CheckpointError("Checkpoint cannot be safely reconstructed") from exc
