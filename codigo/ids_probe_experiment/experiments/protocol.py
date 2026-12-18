"""Frozen protocol and probe-Test access log of one experiment (research.md R-09).

The protocol is written once every planned run has ended (selected, or failed with a
recorded reason), before the probe Test is opened, at the commit that trained the runs.
"""

import uuid
from datetime import UTC, datetime
from pathlib import Path

from ids_experiment.experiments.environment import collect_environment
from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    append_jsonl,
    experiment_lock,
    read_jsonl,
    read_run,
    write_json,
)

TEST_KIND = "probe_constructed"


def _now():
    instant = datetime.now(UTC)
    return instant, instant.isoformat(), int(instant.timestamp() * 1000)


def latest_attempts(root, experiment):
    """The last attempt of each logical run, in the order the runs were created."""
    latest = {}
    for run_id in experiment["run_ids"]:
        record = read_run(Path(root) / run_id)
        latest[record["logical_run_id"]] = record
    return latest


def failure_details(run_root):
    events = read_jsonl(Path(run_root) / "states.jsonl")
    return events[-1].get("details", {}) if events else {}


def read_protocol(root):
    return _read_sealed(Path(root) / "frozen-protocol.json", "protocol_hash")


def freeze_experiment(root):
    root = Path(root)
    with experiment_lock(root):
        experiment = _read_sealed(root / "experiment.json", "record_hash")
        if experiment["state"] != "draft":
            raise RecordError("The experiment is already frozen")
        latest = latest_attempts(root, experiment)
        planned = {(model, seed) for model in experiment["models"] for seed in experiment["seeds"]}
        found = {(record["model"], record["seed"]) for record in latest.values()}
        if found != planned:
            raise RecordError("Every planned (model, seed) run must exist before the freeze")
        checkpoints, failed, code_hashes = {}, {}, set()
        for record in latest.values():
            key = f"{record['model']}:{record['seed']}"
            code_hashes.add(record["environment"]["code_hash"])
            if record["state"] == "selected":
                summary = record["selection_summary"]
                checkpoints[key] = {
                    "run_id": record["run_id"],
                    "model": record["model"],
                    "seed": record["seed"],
                    "best_epoch": summary["best_epoch"],
                    "best_validation_value": summary["best_value"],
                    "validation_threshold": summary["validation_threshold"],
                    "learned_epoch": summary["learned_epoch"],
                    "checkpoint_path": record["best_ref"]["path"],
                    "checkpoint_sha256": record["best_ref"]["sha256"],
                }
            elif record["state"] == "failed":
                details = failure_details(root / record["run_id"])
                failed[key] = {
                    "run_id": record["run_id"],
                    "model": record["model"],
                    "seed": record["seed"],
                    "reason": details.get("reason"),
                    "in_progress_epoch": details.get("in_progress_epoch"),
                }
            else:
                raise RecordError(f"{record['run_id']} has not ended ({record['state']})")
        if len(code_hashes) != 1:
            raise RecordError("The runs of one experiment were trained by different code")
        environment = collect_environment(device="cpu", tracking_mode="disabled")
        if environment["code_hash"] not in code_hashes:
            raise RecordError("Freeze at the commit that trained the runs")
        instant, created_at, timestamp_ms = _now()
        protocol = _sealed(
            {
                "schema_version": 1,
                "protocol_id": f"protocol-{instant.strftime('%Y%m%dT%H%M%S%fZ')}-{uuid.uuid4().hex}",
                "experiment_id": experiment["experiment_id"],
                "experiment_kind": experiment["experiment_kind"],
                "test_kind": TEST_KIND,
                "length": experiment["length"],
                "probe_identity_hash": experiment["probe_identity_hash"],
                "preparation_hash": experiment["preparation_hash"],
                "configuration_hash": experiment["configuration_hash"],
                "comparison_fingerprint": experiment["comparison_fingerprint"],
                "code_hash": environment["code_hash"],
                "lock_hash": environment["lock_hash"],
                "threshold": experiment["configuration"]["evaluation"]["threshold"],
                "checkpoints": checkpoints,
                "failed": failed,
                "created_at": created_at,
                "timestamp_ms": timestamp_ms,
            },
            "protocol_hash",
        )
        write_json(root / "frozen-protocol.json", protocol)
        experiment.pop("record_hash")
        experiment.update(state="frozen", protocol_id=protocol["protocol_id"])
        write_json(root / "experiment.json", _sealed(experiment, "record_hash"), overwrite=True)
    return protocol


def record_test_access(root, event):
    """Append one probe-Test access event; the log is append-only and numbered."""
    path = Path(root) / "test-access.jsonl"
    previous = read_jsonl(path) if path.exists() else []
    if event["event"] == "access_intent" and any(
        item["event"] == "access_intent" for item in previous
    ):
        raise RecordError("The probe Test of this experiment was already opened")
    _, _, timestamp_ms = _now()
    append_jsonl(
        path,
        {
            "schema_version": 1,
            "sequence": len(previous),
            "timestamp_ms": timestamp_ms,
            **event,
        },
    )


def probe_test_opened(root):
    path = Path(root) / "test-access.jsonl"
    return path.exists() and any(item["event"] == "access_intent" for item in read_jsonl(path))


def require_unopened(root):
    """Refuse any step that must precede the single opening of the probe Test."""
    if probe_test_opened(root):
        raise RecordError("The probe Test of this experiment was already opened")
