"""Durable, strict scientific records. This module never reads a dataset."""

import errno
import fcntl
import hashlib
import json
import os
import re
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from ids_experiment.errors import ExitCode, ExperimentError

SENSITIVE_KEYS = {
    "password",
    "passwd",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "api_key",
    "apikey",
    "authorization",
    "credentials",
    "cookie",
    "private_key",
}


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("Nonfinite numbers are not valid scientific records")


def _validate_keys(value):
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("Record keys must be strings")
        for item in value.values():
            _validate_keys(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _validate_keys(item)


def canonical_json(value) -> bytes:
    _validate_keys(value)
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def hash_json(value) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def file_hash(path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def hash_files(paths, workers=8):
    """SHA-256 of several files at once; hashlib releases the GIL, so threads really overlap."""
    paths = list(paths)
    if not paths:
        return []
    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(paths)))) as pool:
        return list(pool.map(file_hash, paths))


def _check_target(path):
    if path.is_symlink():
        raise ValueError("Scientific record destinations must not be symlinks")


# Errors that mean "this filesystem does not offer the primitive" rather than "the write
# failed". Google Drive mounted on Colab (FUSE) reports them for hard links, directory
# fsync and advisory locks; the durable-write protocol then degrades explicitly, below.
_UNSUPPORTED_PRIMITIVE = frozenset(
    code
    for code in (
        getattr(errno, name, None)
        for name in ("EPERM", "ENOTSUP", "EOPNOTSUPP", "ENOSYS", "EINVAL", "EXDEV", "ENOLCK")
    )
    if code is not None
)


def _fsync(descriptor):
    try:
        os.fsync(descriptor)
    except OSError as exc:
        if exc.errno not in _UNSUPPORTED_PRIMITIVE:
            raise


def _fsync_directory(directory):
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        _fsync(descriptor)
    finally:
        os.close(descriptor)


def _flock(descriptor, operation):
    """Advisory lock; a filesystem without lock support proceeds unlocked, never silently
    overwriting: every writer still publishes through exclusive creation or append."""
    try:
        fcntl.flock(descriptor, operation)
    except OSError as exc:
        if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK) or (
            exc.errno not in _UNSUPPORTED_PRIMITIVE
        ):
            raise


def _publish_exclusively(temporary, path):
    """Hard-link publication is atomic and fails if a concurrent writer won.

    Where hard links do not exist (FUSE mounts such as Google Drive on Colab) the name is
    claimed first with an exclusive create, which preserves the never-overwrite rule, and
    the fully written temporary then replaces that empty claim atomically.
    """
    try:
        os.link(temporary, path)
        return
    except OSError as exc:
        if exc.errno not in _UNSUPPORTED_PRIMITIVE:
            raise
    claim = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    os.close(claim)
    os.replace(temporary, path)


def write_json(path, value, *, overwrite=False):
    """Publish atomically; replacement requires explicit caller ownership."""
    payload = canonical_json(value) + b"\n"
    write_bytes(path, payload, overwrite=overwrite)


def write_bytes(path, payload, *, overwrite=False):
    """Atomically publish an already serialized artifact without implicit replacement."""
    if not isinstance(payload, bytes):
        raise TypeError("Artifact payload must be bytes")
    path = Path(path)
    _check_target(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            _fsync(stream.fileno())
        _check_target(path)
        if overwrite:
            os.replace(temporary, path)
        else:
            _publish_exclusively(temporary, path)
        _fsync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(path):
    path = Path(path)
    _check_target(path)
    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=_unique_pairs,
        parse_constant=_reject_constant,
    )


def _parse_lines(payload):
    if payload and not payload.endswith(b"\n"):
        raise ValueError("Incomplete JSONL event; explicit recovery is required")
    values = []
    for line in payload.splitlines():
        if not line.strip():
            raise ValueError("Empty JSONL event")
        values.append(
            json.loads(
                line.decode("utf-8"),
                object_pairs_hook=_unique_pairs,
                parse_constant=_reject_constant,
            )
        )
    return values


def append_jsonl(path, value):
    payload = canonical_json(value) + b"\n"
    path = Path(path)
    _check_target(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "a+b") as stream:
        _flock(stream.fileno(), fcntl.LOCK_EX)
        try:
            stream.seek(0)
            _parse_lines(stream.read())
            stream.write(payload)
            stream.flush()
            _fsync(stream.fileno())
        finally:
            _flock(stream.fileno(), fcntl.LOCK_UN)
    _fsync_directory(path.parent)


def read_jsonl(path):
    path = Path(path)
    _check_target(path)
    with path.open("rb") as stream:
        _flock(stream.fileno(), fcntl.LOCK_SH)
        try:
            return _parse_lines(stream.read())
        finally:
            _flock(stream.fileno(), fcntl.LOCK_UN)


def sanitize_metadata(value):
    """Return a redacted copy; never mutate the source scientific configuration."""
    if isinstance(value, dict):
        return {
            key: sanitize_metadata(item)
            for key, item in value.items()
            if key.lower().replace("-", "_") not in SENSITIVE_KEYS
        }
    if isinstance(value, (list, tuple)):
        return [sanitize_metadata(item) for item in value]
    if isinstance(value, str):
        if value.lower().startswith("bearer "):
            return "[REDACTED]"
        if "://" in value:
            try:
                parsed = urlsplit(value)
                if parsed.username or parsed.password or parsed.query or parsed.fragment:
                    return "[REDACTED_URL]"
            except ValueError:
                return "[REDACTED_URL]"
    return value


# Experiment records: scientific authority, independent of any tracking transport.


class RecordError(ExperimentError):
    def __init__(self, message):
        super().__init__("INVALID_EXPERIMENT_RECORD", message, ExitCode.ARTIFACT)


def new_id():
    return f"run-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S%fZ')}-{uuid.uuid4().hex}"


def _identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
        raise RecordError("Invalid local experiment or run identifier")
    return value


def _timestamp():
    instant = datetime.now(UTC)
    return instant.isoformat(), int(instant.timestamp() * 1000)


def _sealed(value, field):
    return {**value, field: hash_json(value)}


def _read_sealed(path, field):
    value = read_json(path)
    if (
        not isinstance(value, dict)
        or value.get("schema_version") != 1
        or hash_json({key: item for key, item in value.items() if key != field}) != value.get(field)
    ):
        raise RecordError("Scientific record integrity failure")
    return value


@contextmanager
def experiment_lock(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / ".experiment.lock"
    _check_target(path)
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "a+b") as stream:
        _flock(stream.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            _flock(stream.fileno(), fcntl.LOCK_UN)


def comparison_configuration(configuration):
    """Scientific controls, excluding operational paths and MC-only parameters.

    `sequence.key` and `sequence.history` (feature 004) are scientific controls and stay in
    the fingerprint: two constructions never meet in a plain `compare`, only in
    `compare-constructions` over the common target set.
    """
    result = json.loads(canonical_json(configuration))
    for name in ("runtime", "tracking", "model_name", "seed"):
        result.pop(name, None)
    for name in ("root", "inventory", "temporal_evidence"):
        result["source"].pop(name, None)
    for name in ("segment_size", "gate_size", "mc_architecture_version"):
        result["model"].pop(name, None)
    return result


def create_run(
    *, config, prepared, experiment_id, model, seed, device, run_id=None, parent_run_id=None
):
    # Imports are local to avoid coupling the foundational I/O module to datasets.
    from ids_experiment.data.sequences import TrainingInputs
    from ids_experiment.experiments.environment import (
        collect_environment,
        resolve_device,
        seed_everything,
    )

    data = config.to_dict()
    _identifier(experiment_id)
    run_id = _identifier(new_id() if run_id is None else run_id)
    if parent_run_id is not None:
        _identifier(parent_run_id)
    device = resolve_device(device)
    effective = config.effective(model=model, seed=seed, device=device)
    prepared = Path(prepared).resolve()
    inputs = TrainingInputs.load(
        prepared,
        length=data["sequence"]["length"],
        stride=data["sequence"]["stride"],
        train_stride=data["sequence"]["train_stride"],
        key=effective["sequence"]["key"],
        history=effective["sequence"]["history"],
    )
    source_config = read_json(prepared / "source-config.json")
    if any(source_config[key] != data[key] for key in ("source", "split", "preprocessing")):
        raise RecordError("Training data configuration differs from the admitted preparation")
    seed_everything(seed, device=device, cpu_threads=data["reproducibility"]["cpu_threads"])
    environment = collect_environment(device=device, tracking_mode=data["tracking"]["mode"])
    indexes = {
        "train": inputs.train.index.to_dict(),
        "validation": inputs.validation.index.to_dict(),
    }
    scientific = {
        "configuration": comparison_configuration(data),
        "preparation_hash": inputs.preparation["preparation_hash"],
        "feature_names": inputs.preparation["feature_names"],
        "sequence_hashes": {name: index["sequence_index_hash"] for name, index in indexes.items()},
        "code_hash": environment["code_hash"],
        "lock_hash": environment["lock_hash"],
    }
    fingerprint = hash_json(scientific)
    configuration_hash = hash_json(data)
    root = Path(data["runtime"]["results_root"]) / experiment_id
    with experiment_lock(root):
        experiment_path = root / "experiment.json"
        if experiment_path.exists():
            experiment = _read_sealed(experiment_path, "record_hash")
            if experiment["configuration_hash"] != configuration_hash or (
                experiment["comparison_fingerprint"] != fingerprint
            ):
                raise RecordError(
                    "Existing experiment has different configuration or scientific controls"
                )
            if experiment["state"] != "draft":
                raise RecordError("Training cannot extend a frozen or opened experiment")
        else:
            created_at, timestamp_ms = _timestamp()
            experiment = _sealed(
                {
                    "schema_version": 1,
                    "experiment_id": experiment_id,
                    "experiment_kind": data["experiment_kind"],
                    "configuration_hash": configuration_hash,
                    "configuration": data,
                    "models": data["models"],
                    "seeds": data["reproducibility"]["seeds"],
                    "preparation_id": inputs.preparation["preparation_id"],
                    "preparation_hash": inputs.preparation["preparation_hash"],
                    "comparison_fingerprint": fingerprint,
                    "scientific_controls": scientific,
                    "created_at": created_at,
                    "timestamp_ms": timestamp_ms,
                    "state": "draft",
                    "run_ids": [],
                },
                "record_hash",
            )
            write_json(experiment_path, experiment)
        parent = None
        if parent_run_id is not None:
            parent = read_run(root / parent_run_id)
            if parent["state"] not in ("interrupted", "failed") or (
                parent["model"] != model or parent["seed"] != seed
            ):
                raise RecordError("Resume requires the same interrupted logical model/seed")
        run_root = root / run_id
        run_root.mkdir(exist_ok=False)
        created_at, timestamp_ms = _timestamp()
        write_json(run_root / "config.json", effective)
        write_json(run_root / "experiment-config.json", data)
        write_json(run_root / "environment.json", environment)
        write_json(run_root / "features.json", inputs.preparation["feature_names"])
        for name, index in indexes.items():
            write_json(run_root / f"sequence-{name}.json", index)
        artifacts = {
            path.name: file_hash(path) for path in sorted(run_root.iterdir()) if path.is_file()
        }
        record = _sealed(
            {
                "schema_version": 1,
                "experiment_id": experiment_id,
                "run_id": run_id,
                "logical_run_id": parent["logical_run_id"] if parent else run_id,
                "parent_run_id": parent_run_id,
                "experiment_kind": data["experiment_kind"],
                "model": model,
                "seed": seed,
                "sampler_seed": seed,
                "state": "created",
                "created_at": created_at,
                "timestamp_ms": timestamp_ms,
                "updated_at": created_at,
                "configuration_hash": configuration_hash,
                "effective_configuration": effective,
                "comparison_fingerprint": fingerprint,
                "preparation_ref": str(prepared),
                "preparation_id": inputs.preparation["preparation_id"],
                "preparation_hash": inputs.preparation["preparation_hash"],
                "feature_names": inputs.preparation["feature_names"],
                # Feature 005: provenance of the schemas that carry a label map (`null` for
                # 2017); never part of `scientific`, so the comparison fingerprint of every
                # feature 004 profile is unaffected by these two fields existing at all.
                "label_map_hash": inputs.preparation.get("label_map_hash"),
                "attempted_policy": inputs.preparation.get("attempted_policy"),
                "sequence_hashes": scientific["sequence_hashes"],
                "environment": environment,
                "initialization_hash": None,
                "artifacts": artifacts,
                "history_ref": "history.jsonl",
                "best_ref": None,
                "last_ref": None,
                "selection_summary": None,
                "tracking_mode": data["tracking"]["mode"],
            },
            "record_hash",
        )
        write_json(run_root / "run.json", record)
        append_jsonl(
            run_root / "states.jsonl",
            {
                "schema_version": 1,
                "sequence": 0,
                "state": "created",
                "timestamp_ms": timestamp_ms,
                "details": {},
            },
        )
        experiment.pop("record_hash")
        experiment["run_ids"].append(run_id)
        write_json(experiment_path, _sealed(experiment, "record_hash"), overwrite=True)
    return run_root


def read_run(root):
    try:
        root = Path(root)
        record = _read_sealed(root / "run.json", "record_hash")
        if record["run_id"] != root.name or record["experiment_id"] != root.parent.name:
            raise RecordError("Run identity differs from its directory")
        for name, digest in record["artifacts"].items():
            if (
                Path(name).name != name
                or (root / name).is_symlink()
                or file_hash(root / name) != digest
            ):
                raise RecordError("Run artifact hash mismatch")
        states = read_jsonl(root / "states.jsonl")
        if not states or states[-1]["state"] != record["state"]:
            raise RecordError("Run summary and durable state history disagree")
        return record
    except (ValueError, OSError, KeyError, TypeError) as exc:
        if isinstance(exc, RecordError):
            raise
        raise RecordError("Run record cannot be reconstructed") from exc


def reconstruct_run(root):
    root = Path(root)
    record = read_run(root)
    return {
        "record": record,
        "configuration": read_json(root / "config.json"),
        "feature_names": read_json(root / "features.json"),
        "environment": read_json(root / "environment.json"),
        "sequence_indexes": {
            name: read_json(root / f"sequence-{name}.json") for name in ("train", "validation")
        },
    }


RUN_TRANSITIONS = {
    "created": {"training", "failed"},
    "training": {"selected", "interrupted", "failed"},
    "selected": {"evaluating"},
    "evaluating": {"completed", "selected", "failed"},
    "completed": {"evaluating"},
    "interrupted": set(),
    "failed": set(),
}


def transition_run(root, state, *, details=None, updates=None):
    root = Path(root)
    with experiment_lock(root.parent):
        record = read_run(root)
        progress_snapshot = record["state"] == state == "training" and bool(updates)
        if not progress_snapshot and state not in RUN_TRANSITIONS.get(record["state"], set()):
            raise RecordError("Invalid scientific run transition")
        updates = {} if updates is None else updates
        permitted = {"best_ref", "last_ref", "initialization_hash", "selection_summary"}
        if "selection_summary" in updates and state != "selected":
            raise RecordError("A selection summary is written only when a run is selected")
        if not set(updates) <= permitted:
            raise RecordError("State changes cannot rewrite immutable scientific controls")
        record.update(updates)
        if state == "selected":
            checkpoint = record.get("best_ref")
            history = (
                read_jsonl(root / "history.jsonl") if (root / "history.jsonl").exists() else []
            )
            if (
                not checkpoint
                or not history
                or file_hash(checkpoint["path"]) != checkpoint["sha256"]
            ):
                raise RecordError(
                    "Selection requires verified best checkpoint and Validation history"
                )
        updated_at, timestamp_ms = _timestamp()
        events = read_jsonl(root / "states.jsonl")
        event = {
            "schema_version": 1,
            "sequence": len(events),
            "state": state,
            "timestamp_ms": timestamp_ms,
            "details": sanitize_metadata(details or {}),
            "updates": sanitize_metadata(updates),
        }
        append_jsonl(root / "states.jsonl", event)
        record.pop("record_hash")
        record.update(state=state, updated_at=updated_at)
        write_json(root / "run.json", _sealed(record, "record_hash"), overwrite=True)
    return read_run(root)


def record_epoch(root, entry):
    root = Path(root)
    with experiment_lock(root.parent):
        record = read_run(root)
        if record["state"] != "training":
            raise RecordError("Epochs can only be recorded during training")
        epoch = entry.get("epoch")
        if (
            type(epoch) is not int
            or epoch < 1
            or type(entry.get("timestamp_ms")) is not int
            or (
                entry["timestamp_ms"] < 0
                or not isinstance(entry.get("train"), dict)
                or not isinstance(entry.get("validation"), dict)
            )
        ):
            raise RecordError("Invalid epoch record")
        path = root / "history.jsonl"
        history = read_jsonl(path) if path.exists() else []
        if history and epoch != history[-1]["epoch"] + 1:
            raise RecordError("Epoch history must be strictly contiguous without overwrite")
        if not history and record["parent_run_id"] is None and epoch != 1:
            raise RecordError("A new logical run starts at epoch one")
        if epoch > record["effective_configuration"]["training"]["max_epochs"]:
            raise RecordError("Epoch exceeds the configured training budget")
        append_jsonl(path, {"schema_version": 1, **entry})
