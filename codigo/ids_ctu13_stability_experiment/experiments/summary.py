"""L* per recipe, stability, and the pre-registered outcome of feature 011 (plan R-06).

Reads records only. Per recipe (`stab011-<recipe>-L<L>`), the feature 009 table gives, per L and
seed, the Validation gate-set PR-AUC and whether the run *learns* (≥ 0.99; a failed run never
learns), and L* is the largest L at which ≥ 2 of 3 seeds learn (both from feature 009). Added
here, per run: the state, the failure reason and `max_epoch_drop` (the largest fall of the
Validation PR-AUC between consecutive epochs); per recipe: the failures, the `non_finite`
failures, `valid` (no `non_finite` failure and a non-null L*) and the Test comparisons.

Outcome (spec, Hypothesis handling): with L*_est the largest L* of the valid recipes and L*_MC
that of the sealed feature 010 summary,
- `inconclusive`: no valid recipe;
- `H-S` (stability explains the feature 010 advantage): L*_est ≥ L*_MC;
- `intermediate`: L*_est is the grid length just below the largest (1 024);
- `H-R` (memory reach explains it): any other L*_est < L*_MC.
"""

import re
from datetime import UTC, datetime
from pathlib import Path

import ids_ctu13_experiment.experiments.summary as _summary
from ids_ctu13_stability_experiment.config import LENGTHS, RECIPES
from ids_ctu13_stability_experiment.experiments.compare import OUTPUT as COMPARISON
from ids_ctu13_stability_experiment.reference import require_reference
from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    read_jsonl,
    write_json,
)
from ids_probe_experiment.experiments.protocol import failure_details, latest_attempts

ENDED = ("selected", "failed", "evaluating", "completed")


def max_epoch_drop(values):
    """Largest `values[e − 1] − values[e]` over consecutive epochs; 0 when it never falls."""
    values = [value for value in values if value is not None]
    return max([0.0, *(before - after for before, after in zip(values, values[1:], strict=False))])


def _pattern(recipe):
    return re.compile(rf"stab011-{re.escape(recipe)}-L(?P<length>\d+)")


def _runs(root, pattern):
    """Per L and seed: state, failure reason and the largest epoch drop."""
    runs = {}
    for length, (path, experiment) in _summary._experiments(root, pattern).items():
        for record in latest_attempts(path, experiment).values():
            run_root = path / record["run_id"]
            history = (
                read_jsonl(run_root / "history.jsonl")
                if (run_root / "history.jsonl").is_file()
                else []
            )
            runs.setdefault(length, {})[record["seed"]] = {
                "state": record["state"],
                "reason": failure_details(run_root).get("reason")
                if record["state"] == "failed"
                else None,
                "epochs": len(history),
                "max_epoch_drop": max_epoch_drop(
                    [entry["validation"].get("pr_auc") for entry in history]
                ),
            }
    return runs


def _tests(root, pattern):
    tests = {}
    for length, (path, _) in _summary._experiments(root, pattern).items():
        if (path / COMPARISON).is_file():
            tests[length] = _read_sealed(path / COMPARISON, "record_hash")["per_seed"]
    return tests


def outcome(l_star_est, l_star_mc):
    if l_star_est is None:
        return "inconclusive"
    if l_star_mc is None or l_star_est >= l_star_mc:
        return "H-S"
    if l_star_est == LENGTHS[-2]:
        return "intermediate"
    return "H-R"


def _recipe(root, recipe, *, final):
    pattern = _pattern(recipe)
    experiments = _summary._experiments(root, pattern)
    learns = _summary._table(Path(root), pattern).get("rnn", {})
    states = _runs(root, pattern)
    runs = {}
    for length, seeds in states.items():
        for seed, run in seeds.items():
            if final and run["state"] not in ENDED:
                raise RecordError(f"stab011-{recipe}-L{length} seed {seed} has not ended")
            runs.setdefault(str(length), {})[str(seed)] = {
                **learns.get(length, {}).get(seed, {}),
                **run,
            }
    if final and sorted(experiments) != sorted(LENGTHS):
        raise RecordError(f"The {recipe} grid is missing lengths: {sorted(experiments)}")
    l_star = _summary._l_star(learns)
    reasons = [run["reason"] for seeds in runs.values() for run in seeds.values()]
    failures = sum(run["state"] == "failed" for seeds in runs.values() for run in seeds.values())
    non_finite = reasons.count("non_finite")
    return {
        "learning_rate": RECIPES[recipe],
        "runs": runs,
        "l_star": l_star,
        "failures": failures,
        "non_finite": non_finite,
        "valid": non_finite == 0 and l_star is not None,
        "test": {str(length): seeds for length, seeds in _tests(root, pattern).items()},
    }


def summarize(results_root, results_010, output):
    root = Path(results_root)
    kinds = {
        experiment["experiment_kind"]
        for recipe in RECIPES
        for _, experiment in _summary._experiments(root, _pattern(recipe)).values()
    }
    if not kinds:
        raise RecordError("No feature 011 experiment under the results root")
    if len(kinds) != 1:
        raise RecordError("Final and development experiments are never summarized together")
    final = kinds == {"final"}
    reference = require_reference(results_010, final=final)
    l_star_010 = reference["summary"]["l_star"]
    recipes = {recipe: _recipe(root, recipe, final=final) for recipe in RECIPES}
    valid = [recipe["l_star"] for recipe in recipes.values() if recipe["valid"]]
    l_star_est = max(valid) if valid else None
    summary = _sealed(
        {
            "schema_version": 1,
            "experiment_kind": "final" if final else "development",
            "learns_pr_auc": _summary.LEARNS_PR_AUC,
            "recipes": recipes,
            "reference_010": {
                "summary_record_hash": reference["summary"]["record_hash"],
                "l_star_rnn_mc": l_star_010["rnn_mc"],
                "l_star_rnn": l_star_010["rnn"],
            },
            "l_star_rnn_est": l_star_est,
            "outcome": outcome(l_star_est, l_star_010["rnn_mc"]),
            "created_at": datetime.now(UTC).isoformat(),
        },
        "record_hash",
    )
    output = Path(output)
    write_json(output, summary, overwrite=output.exists())
    return summary
