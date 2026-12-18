"""Frozen protocol of one single-RNN+MC feature 018 experiment (plan R-04).

The feature 011 `freeze_experiment` freezes an experiment of the RNN alone, so this is its copy
for the RNN + Memory Caching alone (`rec018-*`), conditioned on the pinned feature 010 records
(gate decision, view, summary) and the pinned feature 011 summary, whose pins are added to the
protocol as `reference_010` and `reference_011`. Everything else is unchanged: the protocol is
written once every planned run has ended (selected, or failed with a recorded reason), before the
Test scenarios are read, at the commit that trained the runs, in the feature 009 format, so the
feature 009 evaluator reads it as is.
"""

import uuid
from datetime import UTC, datetime
from pathlib import Path

from ids_ctu13_experiment.experiments.protocol import TEST_KIND, read_protocol
from ids_ctu13_mc_recipe_experiment.config import MODELS, parse_experiment_id
from ids_ctu13_mc_recipe_experiment.reference import require_reference_010, require_reference_011
from ids_experiment.experiments.environment import collect_environment
from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    experiment_lock,
    write_json,
)
from ids_probe_experiment.experiments.protocol import failure_details, latest_attempts

__all__ = ["freeze_experiment", "read_protocol"]


def freeze_experiment(root, results_010, results_011):
    root = Path(root)
    parse_experiment_id(root.name)
    with experiment_lock(root):
        experiment = _read_sealed(root / "experiment.json", "record_hash")
        if experiment["state"] != "draft":
            raise RecordError("The experiment is already frozen")
        if experiment["models"] != MODELS:
            raise RecordError("A feature 018 experiment trains the RNN + Memory Caching alone")
        final = experiment["experiment_kind"] == "final"
        reference = require_reference_010(results_010, final=final)
        reference_011 = require_reference_011(results_011, final=final)
        if experiment["admission_identity"].get("targets_hash") != reference["view_hash"]:
            raise RecordError("The runs were not trained on the pinned C&C-only view")
        latest = latest_attempts(root, experiment)
        planned = {(model, seed) for model in MODELS for seed in experiment["seeds"]}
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
                "gate_decision_hash": reference["decision"]["decision_hash"],
                "reference_010": {
                    "decision_sha256": reference["decision_sha256"],
                    "view_sha256": reference["view_sha256"],
                    "view_hash": reference["view_hash"],
                },
                "reference_011": {
                    "summary_sha256": reference_011["summary_sha256"],
                    "summary_record_hash": reference_011["summary_record_hash"],
                },
                "code_hash": environment["code_hash"],
                "lock_hash": environment["lock_hash"],
                "threshold": experiment["configuration"]["evaluation"]["threshold"],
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
