# Copied from src/ids_experiment/experiments/tracking.py at 85d4300 (feature 007, T636).
# Source sha256: ed9a6208357b7a059642709bac78439deebc78917f74795db283e95921deeb4e
# Changes: listed in src/ids_probe_experiment/COPIES.json; nothing else differs.
"""Conservative, bounded publication and reconciliation against local MLflow."""

import fcntl
import hashlib
import multiprocessing
import os
import platform
import sys
import time
from collections import Counter
from contextlib import contextmanager, redirect_stdout
from datetime import UTC, datetime
from pathlib import Path

from ids_experiment.experiments.records import (
    canonical_json,
    experiment_lock,
    hash_json,
    read_json,
    read_jsonl,
    write_json,
)
from ids_probe_experiment.experiments.tracking_records import (
    TrackingConflict,
    TrackingDestination,
    materialize_artifact,
    project_events,
    rebuild_events,
    require_ignored,
)


class PendingPublication(Exception):
    pass


def proven_terminated_boot(destination, original_boot):
    """True if `original_boot` is recorded as fully stopped with its processes gone.

    `original_boot=None` means no boot ever ran under this identity: trivially proven.
    Reused by both sync's `--reconcile-after-restart` recovery and the benchmark's
    pre-warm-up check for previously active mutations that might still be running.
    """
    if original_boot is None:
        return True
    from ids_experiment.experiments.tracking_server import process_terminated

    path = destination.root / "server-history.jsonl"
    history = read_jsonl(path) if path.exists() else []
    endings = [
        event
        for event in history
        if event.get("event") == "stop"
        and event.get("server_boot_id") == original_boot
        and event.get("status") == "stopped"
        and event.get("termination_proof")
    ]
    return (
        bool(endings)
        and bool(endings[-1].get("processes"))
        and all(process_terminated(identity) for identity in endings[-1]["processes"])
    )


@contextmanager
def destination_lock(destination):
    descriptor = os.open(
        destination.root / "writer.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600
    )
    with os.fdopen(descriptor, "a+b") as stream:
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise PendingPublication("destination_writer_busy") from exc
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _bindings(root):
    path = Path(root) / "tracking/bindings.json"
    return (
        read_json(path)
        if path.exists()
        else {"schema_version": 1, "destinations": {}, "active_destination_id": None}
    )


def _store_bindings(root, bindings):
    path = Path(root) / "tracking/bindings.json"
    require_ignored(Path(root) / "tracking", directory=True)
    with experiment_lock(Path(root) / "tracking"):
        merged = _bindings(root)
        active = bindings["active_destination_id"]
        merged["active_destination_id"] = active
        merged["destinations"][active] = bindings["destinations"][active]
        write_json(path, merged, overwrite=path.exists())


def _summary(events, delivery):
    counts = Counter(
        delivery.get(event["event_id"], {}).get("status", "pending") for event in events
    )
    status = (
        "conflict"
        if counts.get("conflict")
        else "synced"
        if events and counts.get("published", 0) == len(events)
        else "pending"
    )
    return {
        "status": status,
        "tracking_status": status,
        "counts": dict(counts),
        "total_events": len(events),
        "expected_events": len(events),
        **{
            f"{name}_events": counts.get(name, 0)
            for name in ("published", "pending", "uncertain", "failed", "conflict")
        },
    }


def tracking_status(root):
    """Read-only: no import of MLflow, network access, dataset read, or queue repair."""
    try:
        events = project_events(root)
        queue = Path(root) / "tracking/events.jsonl"
        if queue.exists():
            queued = read_jsonl(queue)
            expected = {event["event_id"]: event for event in events}
            if len({event["event_id"] for event in queued}) != len(queued) or any(
                expected.get(event["event_id"]) != event for event in queued
            ):
                raise TrackingConflict(
                    "Local queue conflicts with authoritative scientific records"
                )
        bindings = _bindings(root)
        destination_id = bindings.get("active_destination_id")
        destination = bindings["destinations"].get(destination_id, {})
        delivery = destination.get("events", {})
        for event in events:
            previous = delivery.get(event["event_id"])
            if previous and previous["payload_hash"] != event["payload_hash"]:
                raise TrackingConflict(
                    "Local tracking acknowledgement conflicts with scientific records"
                )
        result = _summary(events, delivery)
        result["destination_id"] = destination_id
        result["bindings"] = destination.get("runs", {})
        result["experiment_id"] = Path(root).name
        result["scientific_status"] = read_json(Path(root) / "experiment.json")["state"]
        result["bindings_ref"] = "tracking/bindings.json"
        result["last_attempt_at"] = destination.get("last_attempt_at")
        return result
    except TrackingConflict as exc:
        return {"status": "conflict", "counts": {"conflict": 1}, "reason": str(exc)}

    except (OSError, ValueError, KeyError, TypeError):
        return {
            "status": "conflict",
            "counts": {"conflict": 1},
            "reason": "invalid_local_tracking_records",
        }


class SyncEngine:
    def __init__(self, root, profile, *, transport, destination):
        self.root = Path(root)
        self.data = profile.to_dict()
        self.transport = transport
        self.destination = destination
        self.latest = {}
        self.bindings = None
        self.delivery = None
        self.run_bindings = None
        self.run_events = {}
        self.current_event = None
        self.reconcile_after_restart = False

    def _read(self, operation):
        for attempt in range(self.data["reconciliation_max_attempts"]):
            try:
                return operation()
            except TrackingConflict:
                raise
            except Exception:
                if attempt + 1 == self.data["reconciliation_max_attempts"]:
                    raise PendingPublication("bounded_reconciliation_read_failed") from None
        raise PendingPublication("bounded_reconciliation_read_failed")

    def _boot(self):
        record = read_json(self.destination.root / "destination.json")
        return record.get("server")

    def _recovery_proven(self, original_boot):
        if not self.reconcile_after_restart or original_boot is None:
            return False
        current = self._boot()
        if (
            not current
            or current["status"] != "running"
            or current["server_boot_id"] == original_boot
        ):
            return False
        return proven_terminated_boot(self.destination, original_boot)

    def _journal(self, operation_id, expected_hash, status, *, reason=None, boot=None):
        previous = self.latest.get(operation_id, {})
        entry = {
            "schema_version": 1,
            "operation_id": operation_id,
            "event_id": self.current_event["event_id"] if self.current_event else None,
            "experiment_id": self.current_event["identity"]["experiment_id"]
            if self.current_event
            else None,
            "expected_hash": expected_hash,
            "status": status,
            "reason": reason,
            "server_boot_id": boot if boot is not None else previous.get("server_boot_id"),
            "attempts": previous.get("attempts", 0) + (status == "in_flight"),
            "timestamp_ms": int(time.time() * 1000),
        }
        self.destination.append(entry)
        self.latest[operation_id] = entry

    def _operation(self, identity, action, key, expected, lookup, mutate):
        operation_id = hash_json({"identity": identity, "action": action, "key": key})
        expected_hash = hash_json(expected)
        previous = self.latest.get(operation_id)
        if previous and (
            previous["expected_hash"] != expected_hash or previous["status"] == "conflict"
        ):
            raise TrackingConflict("Destination operation identity has conflicting content")
        if previous and previous["status"] == "in_flight":
            self._journal(operation_id, expected_hash, "uncertain", reason="interrupted_client")
            previous = self.latest[operation_id]
        found = self._read(lookup)
        if found is not None:
            if not previous or previous["status"] != "published":
                self._journal(operation_id, expected_hash, "published")
            return found
        if previous and previous["status"] == "published":
            raise TrackingConflict("A previously acknowledged remote value disappeared")
        if (
            previous
            and previous["status"] == "uncertain"
            and not self._recovery_proven(previous.get("server_boot_id"))
        ):
            raise PendingPublication("uncertain_absence_requires_proved_server_restart")
        boot = self._boot()
        self._journal(
            operation_id, expected_hash, "in_flight", boot=boot["server_boot_id"] if boot else None
        )
        try:
            mutate()
            found = self._read(lookup)
            if found is None:
                raise PendingPublication("mutation_not_confirmed")
        except TrackingConflict:
            self._journal(operation_id, expected_hash, "conflict", reason="remote_content_conflict")
            raise
        except Exception:
            self._journal(
                operation_id, expected_hash, "uncertain", reason="mutation_response_unconfirmed"
            )
            raise PendingPublication("mutation_response_unconfirmed") from None
        self._journal(operation_id, expected_hash, "published")
        return found

    def _experiment(self, event):
        experiment_id = event["identity"]["experiment_id"]
        name = f"ids/{experiment_id}"
        tags = {
            "ids.experiment_id": experiment_id,
            "ids.experiment_kind": event["payload"]["experiment_kind"],
            "ids.configuration_hash": event["payload"]["configuration_hash"],
            "ids.project": "gru-memory-caching-ids",
        }

        def lookup():
            found = self.transport.find_experiments(name)
            if not found:
                return None
            if (
                len(found) != 1
                or found[0]["lifecycle_stage"] != "active"
                or any(found[0]["tags"].get(key) != value for key, value in tags.items())
            ):
                raise TrackingConflict(
                    "MLflow experiment identity is deleted, duplicated, or conflicting"
                )
            return found[0]["experiment_id"]

        return self._operation(
            {"experiment_id": experiment_id},
            "experiment",
            "create",
            tags,
            lookup,
            lambda: self.transport.create_experiment(name, tags),
        )

    def _run(self, identity):
        identity_hash = hash_json(identity)
        event = self.run_events[identity_hash]
        experiment_id = self._experiment(event)
        payload = event["payload"]
        tags = {f"ids.{key}": str(value) for key, value in identity.items()}
        tags.update(
            {
                "ids.identity_hash": identity_hash,
                "ids.payload_hash": event["payload_hash"],
                "ids.configuration_hash": payload["configuration_hash"],
                "ids.origin_environment_hash": payload["origin_environment_hash"],
            }
        )
        for key in (
            "model",
            "seed",
            "logical_run_id",
            "protocol_id",
            "protocol_hash",
            "evaluation_id",
            "comparison_id",
        ):
            if payload.get(key) is not None:
                tags[f"ids.{key}"] = str(payload[key])
        if payload.get("parent_identity"):
            tags["mlflow.parentRunId"] = self._run(payload["parent_identity"])

        def lookup():
            found = self.transport.find_runs(experiment_id, identity)
            if not found:
                return None
            if (
                len(found) != 1
                or found[0]["lifecycle_stage"] != "active"
                or any(found[0]["tags"].get(key) != value for key, value in tags.items())
                or found[0]["start_time"] != event["timestamp"]
            ):
                raise TrackingConflict("MLflow run identity is deleted, duplicated, or conflicting")
            return found[0]["run_id"]

        run_id = self._operation(
            identity,
            "run",
            "create",
            {"tags": tags, "timestamp": event["timestamp"]},
            lookup,
            lambda: self.transport.create_run(experiment_id, tags, event["timestamp"]),
        )
        self.run_bindings[identity_hash] = {
            "identity": identity,
            "mlflow_experiment_id": experiment_id,
            "mlflow_run_id": run_id,
            "identity_hash": identity_hash,
            "configuration_hash": payload["configuration_hash"],
            "origin_environment": payload["origin_environment"],
            "model": payload.get("model"),
            "seed": payload.get("seed"),
            "parent_identity": payload.get("parent_identity"),
            "protocol_id": payload.get("protocol_id"),
            "evaluation_id": payload.get("evaluation_id"),
            "comparison_id": payload.get("comparison_id"),
        }
        return run_id

    def _apply(self, event):
        identity, payload = event["identity"], event["payload"]
        run_id = self._run(identity)
        kind = event["event_type"]
        if kind == "run":
            return
        if kind == "params":
            for key, value in sorted(payload.items()):
                encoded = canonical_json(value).decode("utf-8")

                def lookup(key=key, encoded=encoded):
                    found = self.transport.get_params(run_id).get(key)
                    if found is not None and found != encoded:
                        raise TrackingConflict("Immutable MLflow parameter conflicts")
                    return found

                self._operation(
                    identity,
                    "param",
                    key,
                    encoded,
                    lookup,
                    lambda key=key, encoded=encoded: self.transport.log_param(run_id, key, encoded),
                )
        elif kind == "metric":
            expected = {
                "key": event["key"],
                "step": event["step"],
                "timestamp": event["timestamp"],
                "value": payload["value"],
            }

            def lookup():
                history = self.transport.get_metric_history(run_id, event["key"])
                relevant = [point for point in history if point["step"] == event["step"]]
                if not relevant:
                    return None
                if len(relevant) != 1 or relevant[0] != expected:
                    raise TrackingConflict(
                        "Metric history contains a duplicate or conflicting point"
                    )
                return relevant[0]

            self._operation(
                identity,
                "metric",
                f"{event['key']}:{event['step']}",
                expected,
                lookup,
                lambda: self.transport.log_metric(
                    run_id, event["key"], payload["value"], event["timestamp"], event["step"]
                ),
            )
        elif kind == "artifact":
            if payload["size_bytes"] > self.data["max_artifact_bytes"]:
                raise PendingPublication("required_artifact_exceeds_max_artifact_bytes")
            serialized = materialize_artifact(self.root, event)
            extension = "csv" if payload["format"] == "csv" else "json"
            path = f"events/{event['event_id']}/{event['payload_hash']}/artifact.{extension}"

            def lookup():
                found = self.transport.read_artifact(run_id, path)
                if found is not None and (
                    len(found) != payload["size_bytes"]
                    or hashlib.sha256(found).hexdigest() != payload["sha256"]
                ):
                    raise TrackingConflict("Immutable remote artifact bytes conflict")
                return found

            self._operation(
                identity,
                "artifact",
                path,
                payload,
                lookup,
                lambda: self.transport.log_artifact(run_id, path, serialized),
            )

    def sync(self, *, reconcile_after_restart=False):
        self.reconcile_after_restart = reconcile_after_restart
        started = time.monotonic()
        try:
            with destination_lock(self.destination):
                events = rebuild_events(
                    self.root, max_artifact_bytes=self.data["max_artifact_bytes"]
                )
                self.run_events = {
                    hash_json(event["identity"]): event
                    for event in events
                    if event["event_type"] == "run"
                }
                self.bindings = _bindings(self.root)
                destination_id = self.destination.destination_id
                self.bindings["active_destination_id"] = destination_id
                scoped = self.bindings["destinations"].setdefault(
                    destination_id, {"events": {}, "runs": {}}
                )
                scoped["publisher_environment"] = {
                    "python": platform.python_version(),
                    "platform": platform.platform(),
                    "pid": os.getpid(),
                }
                scoped["last_attempt_at"] = datetime.now(UTC).isoformat()
                self.delivery, self.run_bindings = scoped["events"], scoped["runs"]
                for entry in self.destination.journal():
                    self.latest[entry["operation_id"]] = entry
                pending = [
                    event
                    for event in events
                    if self.delivery.get(event["event_id"], {}).get("status") != "published"
                ]
                published = [
                    event
                    for event in events
                    if self.delivery.get(event["event_id"], {}).get("status") == "published"
                ]
                reason = None
                for event in (pending + published)[: self.data["max_events_per_sync"]]:
                    if time.monotonic() - started >= self.data["sync_deadline_seconds"]:
                        reason = "sync_deadline_exhausted"
                        break
                    self.current_event = event
                    previous = self.delivery.get(event["event_id"])
                    if previous and previous["payload_hash"] != event["payload_hash"]:
                        raise TrackingConflict("Event content differs from its destination binding")
                    try:
                        self._apply(event)
                        status = "published"
                    except TrackingConflict as exc:
                        status, reason = "conflict", str(exc)
                    except PendingPublication as exc:
                        potentially_applied = any(
                            item.get("event_id") == event["event_id"]
                            and item["status"] in ("in_flight", "uncertain")
                            for item in self.latest.values()
                        )
                        status = "uncertain" if potentially_applied else "pending"
                        reason = str(exc)
                    self.delivery[event["event_id"]] = {
                        "status": status,
                        "payload_hash": event["payload_hash"],
                        "reason": reason,
                    }
                    _store_bindings(self.root, self.bindings)
                    if status != "published":
                        break
                result = _summary(events, self.delivery)
                result.update(destination_id=destination_id, reason=reason)
                return result
        except TrackingConflict as exc:
            return {"status": "conflict", "counts": {"conflict": 1}, "reason": str(exc)}
        except PendingPublication as exc:
            return {"status": "pending", "counts": {}, "reason": str(exc)}


def _worker(connection, root, profile_data, reconcile):
    from ids_experiment.config import TrackingProfile
    from ids_experiment.experiments.mlflow_transport import MLflowTransport

    with redirect_stdout(sys.stderr):
        try:
            profile = TrackingProfile.from_dict(profile_data)
            destination = TrackingDestination.load(profile)
            result = SyncEngine(
                root, profile, transport=MLflowTransport(profile), destination=destination
            ).sync(reconcile_after_restart=reconcile)
        except TrackingConflict as exc:
            result = {"status": "conflict", "counts": {"conflict": 1}, "reason": str(exc)}
        except Exception:
            result = {"status": "pending", "counts": {}, "reason": "publication_worker_failed"}
        connection.send(result)
        connection.close()


def sync_tracking(root, profile, *, reconcile_after_restart=False):
    """Supervise one isolated SDK process; timeout never means server cancellation."""
    started = time.monotonic()
    process, receiver, sender = None, None, None
    try:
        rebuild_events(root, max_artifact_bytes=profile.to_dict()["max_artifact_bytes"])
        destination = TrackingDestination.load(profile)
        if (
            destination is None
            or not destination.record.get("server")
            or (destination.record["server"]["status"] != "running")
        ):
            result = tracking_status(root)
            result.update(status="pending", reason="managed_server_not_running")
            return result
        context = multiprocessing.get_context("spawn")
        receiver, sender = context.Pipe(duplex=False)
        process = context.Process(
            target=_worker, args=(sender, str(root), profile.to_dict(), reconcile_after_restart)
        )
        process.start()
        sender.close()
        remaining = max(
            0, profile.to_dict()["sync_deadline_seconds"] - (time.monotonic() - started)
        )
        result = receiver.recv() if receiver.poll(remaining) else None
        if result is None:
            process.terminate()
        process.join(timeout=1)
        if process.is_alive():
            process.kill()
            process.join(timeout=1)
        receiver.close()
        if result is None:
            # Persist uncertainty for any request whose acknowledgement was not durable.
            with destination_lock(destination):
                latest = {}
                for entry in destination.journal():
                    latest[entry["operation_id"]] = entry
                for entry in latest.values():
                    if entry["status"] == "in_flight":
                        destination.append(
                            {
                                **entry,
                                "status": "uncertain",
                                "reason": "publication_process_deadline",
                                "timestamp_ms": int(time.time() * 1000),
                            }
                        )
            result = tracking_status(root)
            result.update(status="pending", reason="publication_process_deadline")
        return result
    except TrackingConflict as exc:
        return {"status": "conflict", "counts": {"conflict": 1}, "reason": str(exc)}
    except (OSError, EOFError, PendingPublication):
        return {"status": "pending", "counts": {}, "reason": "publication_incomplete"}
    finally:
        if process is not None and process.pid is not None:
            if process.is_alive():
                process.kill()
            process.join(timeout=1)
        for connection in (receiver, sender):
            if connection is not None:
                connection.close()
