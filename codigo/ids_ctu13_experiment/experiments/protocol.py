"""Frozen protocol of one stage-2 experiment (research.md R-13; the feature 007 rules).

The protocol is written once every planned run has ended (selected, or failed with a recorded
reason), before the Test scenarios are read, at the commit that trained the runs, and only
with the approved gate decision pinned by the profile. The Test-access log and its single
`access_intent` are those of feature 007 (imported unchanged).
"""

import uuid
from datetime import UTC, datetime
from pathlib import Path

from ids_ctu13_experiment.training.trainer import GATE_DECISION
from ids_experiment.experiments.environment import collect_environment
from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    experiment_lock,
    write_json,
)
from ids_probe_experiment.experiments.protocol import (
    failure_details,
    latest_attempts,
    probe_test_opened,
    record_test_access,
    require_unopened,
)
from ids_unraveled_experiment.evaluation.gate import require_gate_approved

__all__ = [
    "TEST_KIND",
    "freeze_experiment",
    "probe_test_opened",
    "read_protocol",
    "record_test_access",
    "require_unopened",
]

TEST_KIND = "ctu13_test"


def read_protocol(root):
    return _read_sealed(Path(root) / "frozen-protocol.json", "protocol_hash")


def freeze_experiment(root):
    root = Path(root)
    with experiment_lock(root):
        experiment = _read_sealed(root / "experiment.json", "record_hash")
        if experiment["state"] != "draft":
            raise RecordError("The experiment is already frozen")
        configuration = experiment["configuration"]
        if len(experiment["models"]) != 2:
            raise RecordError("Only a stage-2 experiment is frozen and opens the Test")
        decision = require_gate_approved(
            Path(configuration["runtime"]["results_root"]) / GATE_DECISION,
            expected_sha256=configuration["gate"]["decision_sha256"],
            final=experiment["experiment_kind"] == "final",
        )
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
        instant = datetime.now(UTC)
        protocol = _sealed(
            {
                "schema_version": 1,
                "protocol_id": f"protocol-{instant.strftime('%Y%m%dT%H%M%S%fZ')}-{uuid.uuid4().hex}",
                "experiment_id": experiment["experiment_id"],
                "experiment_kind": experiment["experiment_kind"],
                "test_kind": TEST_KIND,
                "length": experiment["length"],
                "models": experiment["models"],
                "admission_identity": experiment["admission_identity"],
                "preparation_hash": experiment["preparation_hash"],
                "configuration_hash": experiment["configuration_hash"],
                "comparison_fingerprint": experiment["comparison_fingerprint"],
                "gate_decision_hash": decision["decision_hash"],
                "code_hash": environment["code_hash"],
                "lock_hash": environment["lock_hash"],
                "threshold": configuration["evaluation"]["threshold"],
                "checkpoints": checkpoints,
                "failed": failed,
                "created_at": instant.isoformat(),
                "timestamp_ms": int(instant.timestamp() * 1000),
            },
            "protocol_hash",
        )
        write_json(root / "frozen-protocol.json", protocol)
        experiment.pop("record_hash")
        experiment.update(state="frozen", protocol_id=protocol["protocol_id"])
        write_json(root / "experiment.json", _sealed(experiment, "record_hash"), overwrite=True)
    return protocol
