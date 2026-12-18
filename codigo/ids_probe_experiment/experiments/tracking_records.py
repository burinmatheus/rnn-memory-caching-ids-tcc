# Copied from src/ids_experiment/experiments/tracking_records.py at 85d4300 (feature 007, T636).
# Source sha256: df248835fc8ab3d75050133c5fac8f1a08cd115758644538bc8bb05ff3d2b21c
# Changes: listed in src/ids_probe_experiment/COPIES.json; nothing else differs.
"""Small, rebuildable tracking projections. Scientific records remain authoritative."""

import hashlib
import sqlite3
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.records import (
    _read_sealed,
    append_jsonl,
    canonical_json,
    experiment_lock,
    file_hash,
    hash_json,
    read_json,
    read_jsonl,
    read_run,
    sanitize_metadata,
    write_json,
)

# The one conflict class the unchanged MLflow transport raises: SyncEngine must catch it.
from ids_experiment.experiments.tracking_records import TrackingConflict


def require_ignored(path, *, directory=False):
    """Validate prospective state paths without changing Git configuration."""
    path = Path(path).absolute()
    ancestor = path.parent
    while not ancestor.exists() and ancestor.parent != ancestor:
        ancestor = ancestor.parent
    result = subprocess.run(
        ["git", "-C", str(ancestor), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        root = Path(result.stdout.strip())
        if path.is_relative_to(root):
            ignored = subprocess.run(
                [
                    "git",
                    "-C",
                    str(root),
                    "check-ignore",
                    "--quiet",
                    "--",
                    str(path) + ("/" if directory else ""),
                ],
                capture_output=True,
                check=False,
            )
            if ignored.returncode:
                raise ExperimentError(
                    "UNPROTECTED_TRACKING_STORAGE",
                    "Ignore the configured tracking state path before using it",
                    ExitCode.CONFIGURATION,
                )
            if directory:
                tracked = subprocess.run(
                    ["git", "-C", str(root), "ls-files", "--", str(path)],
                    capture_output=True,
                    check=False,
                )
                if tracked.returncode or tracked.stdout:
                    raise ExperimentError(
                        "TRACKED_TRACKING_STORAGE",
                        "Tracking state must not already be tracked by Git",
                        ExitCode.CONFIGURATION,
                    )


def _identity(identity):
    allowed = {"experiment_id", "scope", "run_id", "evaluation_id", "comparison_id"}
    if set(identity) - allowed or identity.get("scope") not in (
        "training",
        "evaluation",
        "comparison",
    ):
        raise TrackingConflict("Invalid tracking scope or identity fields")
    required = {"experiment_id", "scope"}
    if identity["scope"] != "comparison":
        required.add("run_id")
    if identity["scope"] == "evaluation":
        required.add("evaluation_id")
    if identity["scope"] == "comparison":
        required.add("comparison_id")
    if set(identity) != required:
        raise TrackingConflict("Missing or extraneous scope identity")
    from ids_experiment.experiments.records import _identifier

    for value in identity.values():
        _identifier(value)


def make_event(
    *, identity, event_type, key, step, timestamp, payload, source_record_ref, source_record_hash
):
    _identity(identity)
    if (
        event_type not in ("run", "params", "metric", "artifact")
        or type(step) is not int
        or (step < 0 or type(timestamp) is not int or timestamp < 0)
    ):
        raise TrackingConflict("Invalid tracking event type or original coordinates")
    stable = {"identity": identity, "event_type": event_type, "key": key, "step": step}
    event = {
        "schema_version": 1,
        **stable,
        "event_id": hash_json(stable),
        "timestamp": timestamp,
        "payload": sanitize_metadata(payload),
        "source_record_ref": source_record_ref,
        "source_record_hash": source_record_hash,
    }
    event["payload_hash"] = hash_json(event)
    return event


def _validate_event(event):
    expected = make_event(
        **{
            key: event[key]
            for key in (
                "identity",
                "event_type",
                "key",
                "step",
                "timestamp",
                "payload",
                "source_record_ref",
                "source_record_hash",
            )
        }
    )
    if event != expected:
        raise TrackingConflict("Tracking event identity or payload was changed")


def enqueue(root, event):
    enqueue_many(root, [event])


def enqueue_many(root, events):
    """Append missing events in order under one lock; git protection is checked once."""
    root = Path(root)
    for event in events:
        _validate_event(event)
    path = root / "tracking/events.jsonl"
    require_ignored(root / "tracking", directory=True)
    with experiment_lock(root / "tracking"):
        previous = read_jsonl(path) if path.exists() else []
        known = {existing["event_id"]: existing for existing in previous}
        for event in events:
            existing = known.get(event["event_id"])
            if existing is None:
                append_jsonl(path, event)
                known[event["event_id"]] = event
            elif existing != event:
                raise TrackingConflict("An existing event has different immutable content")


def _event(identity, kind, key, step, timestamp, payload, reference, digest):
    return make_event(
        identity=identity,
        event_type=kind,
        key=key,
        step=step,
        timestamp=timestamp,
        payload=payload,
        source_record_ref=reference,
        source_record_hash=digest,
    )


def _artifact(identity, key, step, timestamp, content, reference, digest, limit):
    sanitized = sanitize_metadata(content)
    serialized = canonical_json(sanitized) + b"\n"
    # Payload identity is independent of transport limits; large data are not copied
    # into the queue. Delivery records carry any size-limit/coverage diagnostics.
    payload = {
        "format": "json",
        "sha256": hashlib.sha256(serialized).hexdigest(),
        "size_bytes": len(serialized),
    }
    return _event(identity, "artifact", key, step, timestamp, payload, reference, digest)


COMPARISON_COLUMNS = (
    "model",
    "seed",
    "sequence_length",
    "segment_size",
    "precision",
    "recall",
    "f1",
    "fpr",
    "throughput_sequences_per_second",
    "pr_auc",
    "roc_auc",
    "validation_threshold",
    "recall_at_validation_threshold",
    "fpr_at_validation_threshold",
)
UNIT_INTERVAL_COLUMNS = {4, 5, 6, 7, 9, 10, 11, 12, 13}


def validate_comparison_csv(payload):
    import csv
    import io
    import math

    try:
        reader = csv.reader(io.StringIO(payload.decode("utf-8")), strict=True)
        if tuple(next(reader)) != COMPARISON_COLUMNS:
            raise TrackingConflict("Comparison CSV has non-allowlisted columns")
        count = 0
        for row in reader:
            if len(row) != len(COMPARISON_COLUMNS) or row[0] not in (
                "gru",
                "gru_mc",
                "rnn",
                "rnn_mc",
            ):
                raise TrackingConflict("Comparison CSV is not a model-level numeric summary")
            for index, value in enumerate(row[1:], start=1):
                if not value:
                    if index in (1, 2):
                        raise TrackingConflict("Comparison CSV requires seed and sequence length")
                    continue
                numeric = float(value)
                if not math.isfinite(numeric) or numeric < 0:
                    raise TrackingConflict("Comparison CSV contains invalid numerical data")
                if index in (1, 2, 3) and (
                    not numeric.is_integer() or (index != 1 and numeric <= 0)
                ):
                    raise TrackingConflict("Comparison CSV has an invalid integer parameter")
                if index in UNIT_INTERVAL_COLUMNS and numeric > 1:
                    raise TrackingConflict("Comparison CSV metric is outside its range")
            count += 1
        if not count:
            raise TrackingConflict("Comparison CSV has no model rows")
    except (UnicodeError, ValueError, StopIteration, csv.Error) as exc:
        if isinstance(exc, TrackingConflict):
            raise
        raise TrackingConflict("Comparison CSV cannot be validated") from exc


def materialize_artifact(root, event):
    from ids_experiment.data.audit import relative_artifact

    path = relative_artifact(root, event["source_record_ref"])
    if event["payload"]["format"] == "csv":
        relative = path.relative_to(Path(root).resolve())
        if (
            len(relative.parts) != 3
            or relative.parts[0] != "comparisons"
            or relative.name != "comparison.csv"
        ):
            raise TrackingConflict("CSV artifact is not a comparison summary")
        payload = path.read_bytes()
        validate_comparison_csv(payload)
        digest = hashlib.sha256(payload).hexdigest()
        if (
            digest != event["source_record_hash"]
            or digest != event["payload"]["sha256"]
            or (len(payload) != event["payload"]["size_bytes"])
        ):
            raise TrackingConflict("Comparison CSV reference hash mismatch")
        return payload
    if path.suffix == ".jsonl":
        matches = [row for row in read_jsonl(path) if hash_json(row) == event["source_record_hash"]]
        if len(matches) != 1:
            raise TrackingConflict("Source event is missing or duplicated")
        content = matches[0]
    elif path.suffix == ".json":
        if file_hash(path) != event["source_record_hash"]:
            raise TrackingConflict("Source artifact has changed")
        content = read_json(path)
    else:
        raise TrackingConflict("Only allowlisted scientific JSON/JSONL may be projected")
    payload = canonical_json(sanitize_metadata(content)) + b"\n"
    if len(payload) != event["payload"]["size_bytes"] or (
        hashlib.sha256(payload).hexdigest() != event["payload"]["sha256"]
    ):
        raise TrackingConflict("Projected artifact does not match its immutable reference")
    return payload


def _metric_events(identity, section, metrics, step, timestamp, reference, digest):
    import math

    for key, value in metrics.items():
        if type(value) in (int, float):
            if not math.isfinite(value):
                raise TrackingConflict("Nonfinite scientific metrics cannot be published")
            yield _event(
                identity,
                "metric",
                f"{section}/{key}",
                step,
                timestamp,
                {"value": value},
                reference,
                digest,
            )


def _construction_of(report):
    """`sequence.key`/`history` of a comparison report, from its per-run rows (feature 004)."""
    rows = report.get("per_run") or []
    if rows and isinstance(rows[0], dict) and "sequence_key" in rows[0]:
        return {"key": rows[0]["sequence_key"], "history": rows[0]["sequence_history"]}
    keys = report.get("keys")
    if isinstance(keys, dict):  # construction comparison: A vs B
        return {"key": f"{keys['A']}->{keys['B']}", "history": report.get("history", "file")}
    return {}


def _coverage_metrics(coverage):
    if not isinstance(coverage, dict) or not isinstance(coverage.get("total"), dict):
        return None
    return {name: value for name, value in coverage["total"].items() if type(value) is int}


def _family_group_metrics(diagnostics):
    if not isinstance(diagnostics, dict) or not diagnostics.get("available"):
        return None
    chosen = (diagnostics.get("by_threshold") or {}).get("validation") or (
        diagnostics.get("by_threshold") or {}
    ).get("reference")
    if not chosen or "recall_by_family_group" not in chosen:
        return None
    return {
        group: entry["recall"]
        for group, entry in chosen["recall_by_family_group"].items()
        if entry.get("recall") is not None
    }


def _report_experiment_id(report):
    """`experiment_id`, or side A of a construction comparison (feature 004 records)."""
    if "experiment_id" in report:
        return report["experiment_id"]
    experiments = report.get("experiments")
    if isinstance(experiments, dict) and "A" in experiments:
        return experiments["A"]
    raise TrackingConflict("Report does not name its experiment")


def _bound_protocol(root, report):
    protocol = _read_sealed(root / "frozen-protocol.json", "protocol_hash")
    if report["protocol_id"] != protocol["protocol_id"] or (
        report["protocol_hash"] != protocol["protocol_hash"]
        or _report_experiment_id(report) != protocol["experiment_id"]
    ):
        raise TrackingConflict("Report is not bound to its immutable frozen protocol")
    return protocol


# Feature 007: every window is a destination-host history inside one capture file.
PROBE_CONSTRUCTION = {"key": "destination_host", "history": "file"}


def _origin_environment(report, protocol):
    """A feature 007 comparison records no environment: its code and lock come from the
    frozen protocol it is bound to, read from the same sealed records."""
    if "environment" in report:
        return report["environment"]
    return {
        "source": "frozen-protocol.json",
        "code_hash": protocol["code_hash"],
        "lock_hash": protocol["lock_hash"],
    }


def _report_events(root, path, report, experiment, *, scope, training_record=None, limit=1048576):
    protocol = _bound_protocol(root, report)
    environment = _origin_environment(report, protocol)
    identity = {"experiment_id": experiment["experiment_id"], "scope": scope}
    timestamp = report["timestamp_ms"]
    if type(timestamp) is not int or timestamp < 0:
        raise TrackingConflict("Reports require their original timestamp in milliseconds")
    if scope == "evaluation":
        identity.update(run_id=report["run_id"], evaluation_id=report["evaluation_id"])
        if path.parent.name != report["evaluation_id"] or (
            report["run_id"] != training_record["run_id"]
            or report["model"] != training_record["model"]
            or report["seed"] != training_record["seed"]
            or report["split"] != "test"
        ):
            raise TrackingConflict(
                "Evaluation identity/model/seed does not match its training parent"
            )
        parent = {
            "experiment_id": experiment["experiment_id"],
            "scope": "training",
            "run_id": report["run_id"],
        }
    else:
        identity["comparison_id"] = report["comparison_id"]
        if path.parent.name != report["comparison_id"]:
            raise TrackingConflict("Comparison directory and identity disagree")
        parent = None
    reference = path.relative_to(root).as_posix()
    digest = file_hash(path)
    sequence = report.get("sequence") or PROBE_CONSTRUCTION
    payload = {
        "model": report.get("model") if scope == "evaluation" else None,
        "seed": report.get("seed") if scope == "evaluation" else None,
        "parent_identity": parent,
        "experiment_kind": experiment["experiment_kind"],
        # Feature 004 columns: the construction is a scientific control of every table.
        "sequence_key": sequence.get("key", _construction_of(report).get("key", "global")),
        "sequence_history": sequence.get(
            "history", _construction_of(report).get("history", "block")
        ),
        "kind": report.get("kind", scope),
        "configuration_hash": experiment["configuration_hash"],
        "effective_configuration_hash": report["record_hash"],
        "origin_environment_hash": hash_json(environment),
        "origin_environment": sanitize_metadata(environment),
        "logical_run_id": training_record["logical_run_id"] if training_record else None,
        "protocol_id": report["protocol_id"],
        "protocol_hash": report["protocol_hash"],
        "evaluation_id": report.get("evaluation_id"),
        "comparison_id": report.get("comparison_id"),
    }
    events = [
        _event(identity, "run", "create", 0, timestamp, payload, reference, digest),
        _artifact(identity, path.name, 0, timestamp, report, reference, digest, limit),
    ]
    if scope == "evaluation":
        for section, metrics in (
            ("test", report.get("metrics")),
            ("test_validation_threshold", report.get("metrics_at_validation_threshold")),
            ("test_ranking", report.get("ranking")),
            ("test_coverage", _coverage_metrics(report.get("coverage"))),
            ("test_recall_by_family_group", _family_group_metrics(report.get("diagnostics"))),
        ):
            if metrics is not None:
                events.extend(
                    _metric_events(identity, section, metrics, 0, timestamp, reference, digest)
                )
        for index, measurement in enumerate(report.get("benchmark", {}).get("passes", [])):
            if measurement.get("pass_index") != index:
                raise TrackingConflict("Benchmark passes must be ordered and unique")
            events.extend(
                _metric_events(
                    identity, "benchmark", measurement, index, timestamp, reference, digest
                )
            )
    elif report.get("csv_sha256") is not None:
        csv_path = path.with_name("comparison.csv")
        if csv_path.is_symlink():
            raise TrackingConflict("Comparison CSV cannot be a symlink")
        serialized = csv_path.read_bytes()
        validate_comparison_csv(serialized)
        csv_hash = hashlib.sha256(serialized).hexdigest()
        if csv_hash != report["csv_sha256"]:
            raise TrackingConflict("Comparison CSV differs from its scientific record")
        events.append(
            _event(
                identity,
                "artifact",
                "comparison.csv",
                0,
                timestamp,
                {"format": "csv", "size_bytes": len(serialized), "sha256": csv_hash},
                csv_path.relative_to(root).as_posix(),
                csv_hash,
            )
        )
    return events


def _primary_family_metrics(record):
    """`detected_fraction` per family/model on the primary key (feature 005, T438): the
    episode-level counterpart of `_family_group_metrics` for a regular evaluation."""
    by_family = (record["aggregate"]["by_group"] or {}).get(record["primary_key_kind"], {})
    metrics = {}
    for family, by_model in by_family.items():
        for model, entry in by_model.items():
            if entry.get("detected_fraction") is not None:
                metrics[f"{family}/{model}/detected_fraction"] = entry["detected_fraction"]
    return metrics or None


def _early_detection_events(root, path, record, experiment, *, limit=1048576):
    """An `early-detection` record (feature 005) publishes as a comparison-scope report:
    one JSON artifact plus the primary key's `detected_fraction` per family and model.
    Flat files (`early-detection/<record_id>.json`, data-model §6), unlike the nested
    `<comparison_id>/comparison.json` layout `_report_events` expects -- hence its own
    small event builder instead of reusing that one."""
    _bound_protocol(root, record)
    identity = {
        "experiment_id": experiment["experiment_id"],
        "scope": "comparison",
        "comparison_id": record["record_id"],
    }
    timestamp = record["timestamp_ms"]
    reference = path.relative_to(root).as_posix()
    digest = file_hash(path)
    payload = {
        "model": None,
        "seed": None,
        "parent_identity": None,
        "experiment_kind": experiment["experiment_kind"],
        "sequence_key": record["primary_key_kind"],
        "sequence_history": "file",
        "kind": record["kind"],
        "configuration_hash": experiment["configuration_hash"],
        "effective_configuration_hash": record["record_hash"],
        "origin_environment_hash": hash_json(record["environment"]),
        "origin_environment": sanitize_metadata(record["environment"]),
        "logical_run_id": None,
        "protocol_id": record["protocol_id"],
        "protocol_hash": record["protocol_hash"],
        "evaluation_id": record.get("evaluation_id"),
        "comparison_id": record["record_id"],
    }
    events = [
        _event(identity, "run", "create", 0, timestamp, payload, reference, digest),
        _artifact(identity, path.name, 0, timestamp, record, reference, digest, limit),
    ]
    metrics = _primary_family_metrics(record)
    if metrics is not None:
        events.extend(
            _metric_events(
                identity, "early_detection_primary", metrics, 0, timestamp, reference, digest
            )
        )
    return events


def project_events(root, *, max_artifact_bytes=1048576):
    """Pure local reads of allowlisted records; never load datasets or checkpoints."""
    root = Path(root)
    try:
        experiment = _read_sealed(root / "experiment.json", "record_hash")
        events = []
        for run_id in experiment["run_ids"]:
            run_root = root / run_id
            record = read_run(run_root)
            identity = {
                "experiment_id": experiment["experiment_id"],
                "scope": "training",
                "run_id": run_id,
            }
            timestamp = record["timestamp_ms"]
            reference = f"{run_id}/config.json"
            digest = file_hash(run_root / "config.json")
            parent = (
                {
                    "experiment_id": experiment["experiment_id"],
                    "scope": "training",
                    "run_id": record["parent_run_id"],
                }
                if record["parent_run_id"]
                else None
            )
            payload = {
                "model": record["model"],
                "seed": record["seed"],
                "parent_identity": parent,
                "experiment_kind": record["experiment_kind"],
                "configuration_hash": record["configuration_hash"],
                "effective_configuration_hash": hash_json(record["effective_configuration"]),
                "origin_environment_hash": hash_json(record["environment"]),
                "origin_environment": sanitize_metadata(record["environment"]),
                "logical_run_id": record["logical_run_id"],
            }
            events.append(
                _event(identity, "run", "create", 0, timestamp, payload, reference, digest)
            )
            effective = record["effective_configuration"]
            probe = effective["probe"]
            params = {
                "model": record["model"],
                "seed": record["seed"],
                "dataset": "cicids2018_improved_planted_probe",
                "num_features": len(record["feature_names"]),
                "sequence_length": probe["length"],
                "sequence_key": probe["background"]["key"],
                "sequence_history": PROBE_CONSTRUCTION["history"],
                "probe/partition_rule": probe["partition_rule"],
                "probe/generation_seed": probe["generation_seed"],
                **{f"probe/pairs/{name}": value for name, value in probe["pairs"].items()},
                "probe_identity_hash": record["probe_identity_hash"],
                **{f"model/{key}": value for key, value in effective["model"].items()},
                "batch_size": effective["training"]["batch_size"],
                "learning_rate": effective["training"]["learning_rate"],
                "max_epochs": effective["training"]["max_epochs"],
                "experiment_kind": record["experiment_kind"],
            }
            events.append(
                _event(identity, "params", "configuration", 0, timestamp, params, reference, digest)
            )
            for name in ("config.json", "environment.json", "features.json"):
                path = run_root / name
                events.append(
                    _artifact(
                        identity,
                        name,
                        0,
                        timestamp,
                        read_json(path),
                        f"{run_id}/{name}",
                        file_hash(path),
                        max_artifact_bytes,
                    )
                )
            for event in read_jsonl(run_root / "states.jsonl"):
                events.append(
                    _artifact(
                        identity,
                        f"state/{event['sequence']}.json",
                        event["sequence"],
                        event["timestamp_ms"],
                        event,
                        f"{run_id}/states.jsonl",
                        hash_json(event),
                        max_artifact_bytes,
                    )
                )
            history_path = run_root / "history.jsonl"
            if history_path.exists():
                history = read_jsonl(history_path)
                epochs = [item["epoch"] for item in history]
                if len(set(epochs)) != len(epochs) or epochs != sorted(epochs):
                    raise TrackingConflict("Scientific epoch history is not unique and ordered")
                for entry in history:
                    epoch, timestamp = entry["epoch"], entry["timestamp_ms"]
                    reference, digest = f"{run_id}/history.jsonl", hash_json(entry)
                    events.append(
                        _artifact(
                            identity,
                            f"epoch/{epoch}.json",
                            epoch,
                            timestamp,
                            entry,
                            reference,
                            digest,
                            max_artifact_bytes,
                        )
                    )
                    for section in ("train", "validation"):
                        events.extend(
                            _metric_events(
                                identity,
                                section,
                                entry[section],
                                epoch,
                                timestamp,
                                reference,
                                digest,
                            )
                        )
            # Checkpoint references travel in immutable epoch/state snapshots, never by
            # replacing a mutable "latest checkpoint" artifact or reading its weight bytes.
            for path in sorted((run_root / "evaluations").glob("*/metrics.json")):
                report = _read_sealed(path, "record_hash")
                events.extend(
                    _report_events(
                        root,
                        path,
                        report,
                        experiment,
                        scope="evaluation",
                        training_record=record,
                        limit=max_artifact_bytes,
                    )
                )
        for directory in ("comparisons", "construction-comparisons"):
            # `construction-comparisons/*/comparison.json` (feature 004) is allowlisted as a
            # comparison-scope report bound to this experiment's frozen protocol; its CSV has
            # its own columns and is not projected (no `csv_sha256` key).
            for path in sorted((root / directory).glob("*/comparison.json")):
                report = _read_sealed(path, "record_hash")
                events.extend(
                    _report_events(
                        root,
                        path,
                        report,
                        experiment,
                        scope="comparison",
                        limit=max_artifact_bytes,
                    )
                )
        # `early-detection/<record_id>.json` (feature 005): flat files, not nested by id.
        for path in sorted((root / "early-detection").glob("*.json")):
            record = _read_sealed(path, "record_hash")
            events.extend(
                _early_detection_events(root, path, record, experiment, limit=max_artifact_bytes)
            )
        ids = [event["event_id"] for event in events]
        if len(ids) != len(set(ids)):
            raise TrackingConflict("Projection contains duplicate event identities")
        for event in events:
            _validate_event(event)
        return events
    except (OSError, ValueError, KeyError, TypeError) as exc:
        if isinstance(exc, TrackingConflict):
            raise
        raise TrackingConflict(
            "Scientific source cannot be projected without inconsistency"
        ) from exc


def rebuild_events(root, *, max_artifact_bytes=1048576):
    root = Path(root)
    expected = project_events(root, max_artifact_bytes=max_artifact_bytes)
    path = root / "tracking/events.jsonl"
    existing = read_jsonl(path) if path.exists() else []
    if len({event["event_id"] for event in existing}) != len(existing):
        raise TrackingConflict("Tracking queue contains duplicate event identities")
    by_id = {event["event_id"]: event for event in expected}
    for event in existing:
        if by_id.get(event["event_id"]) != event:
            raise TrackingConflict(
                "Queued content is absent from or conflicts with scientific records"
            )
    enqueue_many(root, expected)
    return expected


@dataclass(frozen=True)
class TrackingDestination:
    root: Path
    record: dict

    @property
    def destination_id(self):
        return self.record["destination_id"]

    @classmethod
    def initialize(cls, profile):
        data = profile.to_dict()
        root = Path(data["storage_root"]).resolve()
        require_ignored(root, directory=True)
        path = root / "destination.json"
        database = root / data["database_filename"]
        artifacts = root / data["artifacts_directory"]
        if database.is_symlink() or artifacts.is_symlink():
            raise TrackingConflict("Tracking backend paths cannot be symlinks")
        if path.exists():
            record = read_json(path)
            if (
                record.get("schema_version") != 1
                or record.get("database_path") != str(database)
                or (record.get("artifacts_path") != str(artifacts))
            ):
                raise TrackingConflict(
                    "Changing backend cannot reuse an existing destination identity"
                )
            destination = cls(root, record)
            if record.get("backend_initialized"):
                destination.verify_backend()
            return destination
        if database.exists() or artifacts.exists():
            raise TrackingConflict("Existing backend has no managed destination identity")
        root.mkdir(parents=True, exist_ok=True)
        record = {
            "schema_version": 1,
            "destination_id": uuid.uuid4().hex,
            "database_path": str(database),
            "artifacts_path": str(artifacts),
            "server_version": "3.16.0",
            "server": None,
            "backend_initialized": False,
        }
        write_json(path, record)
        return cls(root, record)

    def verify_backend(self):
        database = Path(self.record["database_path"])
        if not database.is_file() or database.is_symlink():
            raise TrackingConflict("Managed backend is missing; refuse silent reinitialization")
        try:
            with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=2) as connection:
                rows = connection.execute(
                    "SELECT destination_id FROM _ids_tracking_destination"
                ).fetchall()
            if rows != [(self.destination_id,)]:
                raise TrackingConflict("Backend and destination identity disagree")
        except sqlite3.Error as exc:
            raise TrackingConflict("Cannot verify the persistent backend identity") from exc

    def bind_new_backend(self):
        """Called only by the launcher after its first healthy server initialization."""
        if self.record.get("backend_initialized"):
            self.verify_backend()
            return
        database = Path(self.record["database_path"])
        if not database.is_file():
            raise TrackingConflict("MLflow did not initialize the configured database")
        with sqlite3.connect(database, timeout=2) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS _ids_tracking_destination "
                "(singleton INTEGER PRIMARY KEY CHECK(singleton=1), destination_id TEXT NOT NULL)"
            )
            rows = connection.execute(
                "SELECT destination_id FROM _ids_tracking_destination"
            ).fetchall()
            if rows and rows != [(self.destination_id,)]:
                raise TrackingConflict("Existing backend belongs to another destination")
            if not rows:
                connection.execute(
                    "INSERT INTO _ids_tracking_destination VALUES(1,?)", (self.destination_id,)
                )

    @classmethod
    def load(cls, profile):
        root = Path(profile.to_dict()["storage_root"]).resolve()
        if not (root / "destination.json").is_file():
            return None
        return cls.initialize(profile)

    def journal(self):
        path = self.root / "journal.jsonl"
        return read_jsonl(path) if path.exists() else []

    def append(self, record):
        append_jsonl(self.root / "journal.jsonl", record)
