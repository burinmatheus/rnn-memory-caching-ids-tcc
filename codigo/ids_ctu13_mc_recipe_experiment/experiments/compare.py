"""Test of one evaluated feature 018 experiment against feature 011 and feature 010 (plan R-06).

Reads only sealed records: the Test reports of the feature 018 runs (through the feature 009
metrics pointer), the pinned feature 011 summary (the RNN of the same recipe, L and seed) and the
feature 010 `grid010-L<L>` comparison of the same L (the RNN + MC trained at lr 1e-3). Per seed it
records the RNN + MC's Test PR-AUC and ROC-AUC and the paired differences `mc_minus_rnn011` (the
pair of the outcome rule) and `mc_minus_mc010` (descriptive only); a difference is null when
either side failed or is missing. Neither the feature 011 nor the feature 010 Test is opened again.
"""

from datetime import UTC, datetime
from pathlib import Path

from ids_ctu13_experiment.experiments.compare import _report
from ids_ctu13_mc_recipe_experiment.config import parse_experiment_id
from ids_ctu13_mc_recipe_experiment.experiments.protocol import read_protocol
from ids_ctu13_mc_recipe_experiment.reference import require_reference_010, require_reference_011
from ids_ctu13_stability_experiment.experiments.compare import read_comparison_010
from ids_experiment.experiments.records import RecordError, _read_sealed, _sealed, write_json

OUTPUT = "comparison-018.json"


def _difference(left, right):
    if left is None or right is None:
        return None
    return left - right


def own_results(root, protocol):
    """Seed -> status, Test PR-AUC and ROC-AUC of the feature 018 runs of one experiment."""
    own = {}
    for key in sorted(set(protocol["checkpoints"]) | set(protocol["failed"])):
        if key in protocol["failed"]:
            entry = protocol["failed"][key]
            own[entry["seed"]] = {"status": "failed", "reason": entry["reason"]}
            continue
        entry = protocol["checkpoints"][key]
        report = _report(Path(root) / entry["run_id"])
        own[entry["seed"]] = {
            "status": "evaluated",
            "pr_auc": report["ranking"]["pr_auc"],
            "roc_auc": report["ranking"]["roc_auc"],
            "report_hash": report["record_hash"],
        }
    return own


def compare_experiment(root, results_010, results_011):
    root = Path(root)
    recipe, length = parse_experiment_id(root.name)
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    if experiment["state"] != "evaluated":
        raise RecordError("Only an evaluated experiment is compared")
    final = experiment["experiment_kind"] == "final"
    require_reference_010(results_010, final=final)
    reference_011 = require_reference_011(results_011, final=final)
    protocol = read_protocol(root)
    if "reference_011" not in protocol:
        raise RecordError("The protocol was not frozen by feature 018")
    own = own_results(root, protocol)
    rnn011 = reference_011["recipes"][recipe]["test"].get(str(length), {})
    comparison_010 = read_comparison_010(results_010, length)
    mc010 = {
        row["seed"]: row["pr_auc"]
        for row in comparison_010["per_run"]
        if row["model"] == "rnn_mc" and row["status"] == "evaluated"
    }
    per_seed = {}
    for seed in experiment["seeds"]:
        row = own.get(seed)
        mc = row["pr_auc"] if row and row["status"] == "evaluated" else None
        per_seed[str(seed)] = {
            "status": row["status"] if row else "missing",
            "test_pr_auc": mc,
            "test_roc_auc": row["roc_auc"] if mc is not None else None,
            "rnn011_test_pr_auc": rnn011.get(seed),
            "mc_minus_rnn011": _difference(mc, rnn011.get(seed)),
            "mc010_test_pr_auc": mc010.get(seed),
            "mc_minus_mc010": _difference(mc, mc010.get(seed)),
        }
    comparison = _sealed(
        {
            "schema_version": 1,
            "experiment_id": experiment["experiment_id"],
            "recipe": recipe,
            "length": length,
            "protocol_hash": protocol["protocol_hash"],
            "evaluation_id": experiment.get("evaluation_id"),
            "reference_011": {"summary_record_hash": reference_011["summary_record_hash"]},
            "reference_010": {
                "experiment_id": comparison_010["experiment_id"],
                "comparison_record_hash": comparison_010["record_hash"],
            },
            "per_seed": per_seed,
            "created_at": datetime.now(UTC).isoformat(),
        },
        "record_hash",
    )
    write_json(root / OUTPUT, comparison, overwrite=(root / OUTPUT).exists())
    return comparison
