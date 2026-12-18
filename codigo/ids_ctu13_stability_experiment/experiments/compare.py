"""Test of one evaluated feature 011 experiment against the sealed feature 010 grid (plan R-05).

Reads only sealed records: the Test reports of the feature 011 runs (through the feature 009
metrics pointer) and the feature 010 `grid010-L<L>` comparison of the same L. Per seed it records
the stabilized RNN's Test PR-AUC and ROC-AUC and the paired differences
`mc010_minus_stab` (RNN + MC of feature 010 − stabilized RNN) and `stab_minus_rnn010`
(stabilized RNN − RNN of feature 010); a difference is null when either side failed or is
missing. The feature 010 Test is never opened again.
"""

from datetime import UTC, datetime
from pathlib import Path

from ids_ctu13_experiment.experiments.compare import _report
from ids_ctu13_stability_experiment.config import ReferenceMismatch, parse_experiment_id
from ids_ctu13_stability_experiment.experiments.protocol import read_protocol
from ids_ctu13_stability_experiment.reference import require_reference
from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    read_json,
    write_json,
)

OUTPUT = "comparison-011.json"


def read_comparison_010(results_010, length):
    root = Path(results_010) / f"grid010-L{length}"
    try:
        pointer = read_json(root / "comparison.json")
        comparison = _read_sealed(root / pointer["reference"], "record_hash")
    except (OSError, KeyError, RecordError):
        raise ReferenceMismatch(f"No sealed feature 010 comparison of grid010-L{length}") from None
    if comparison["record_hash"] != pointer["record_hash"]:
        raise ReferenceMismatch(f"The grid010-L{length} pointer does not match its comparison")
    if comparison["experiment_id"] != root.name:
        raise ReferenceMismatch(f"The comparison under {root.name} is of another experiment")
    return comparison


def _difference(left, right):
    if not left or not right or "evaluated" != left["status"] or "evaluated" != right["status"]:
        return None
    return left["pr_auc"] - right["pr_auc"]


def compare_experiment(root, results_010):
    root = Path(root)
    recipe, length = parse_experiment_id(root.name)
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    if experiment["state"] != "evaluated":
        raise RecordError("Only an evaluated experiment is compared")
    require_reference(results_010, final=experiment["experiment_kind"] == "final")
    protocol = read_protocol(root)
    if "reference_010" not in protocol:
        raise RecordError("The protocol was not frozen by feature 011")
    own = {}
    for key in sorted(set(protocol["checkpoints"]) | set(protocol["failed"])):
        if key in protocol["failed"]:
            entry = protocol["failed"][key]
            own[entry["seed"]] = {"status": "failed", "reason": entry["reason"]}
            continue
        entry = protocol["checkpoints"][key]
        report = _report(root / entry["run_id"])
        own[entry["seed"]] = {
            "status": "evaluated",
            "pr_auc": report["ranking"]["pr_auc"],
            "roc_auc": report["ranking"]["roc_auc"],
            "report_hash": report["record_hash"],
        }
    reference = read_comparison_010(results_010, length)
    rows_010 = {(row["model"], row["seed"]): row for row in reference["per_run"]}
    per_seed = {}
    for seed in experiment["seeds"]:
        row = own.get(seed)
        evaluated = bool(row) and row["status"] == "evaluated"
        per_seed[str(seed)] = {
            "status": row["status"] if row else "missing",
            "test_pr_auc": row["pr_auc"] if evaluated else None,
            "test_roc_auc": row["roc_auc"] if evaluated else None,
            "mc010_minus_stab": _difference(rows_010.get(("rnn_mc", seed)), row),
            "stab_minus_rnn010": _difference(row, rows_010.get(("rnn", seed))),
        }
    comparison = _sealed(
        {
            "schema_version": 1,
            "experiment_id": experiment["experiment_id"],
            "recipe": recipe,
            "length": length,
            "protocol_hash": protocol["protocol_hash"],
            "evaluation_id": experiment.get("evaluation_id"),
            "reference_010": {
                "experiment_id": reference["experiment_id"],
                "comparison_record_hash": reference["record_hash"],
            },
            "per_seed": per_seed,
            "created_at": datetime.now(UTC).isoformat(),
        },
        "record_hash",
    )
    write_json(root / OUTPUT, comparison, overwrite=(root / OUTPUT).exists())
    return comparison
