"""Learning, L*, positive evidence and the pre-registered outcome of feature 018 (plan R-07).

Reads records only. Per recipe (`rec018-<recipe>-L<L>`), the feature 009 table gives, per L and
seed, the RNN + MC's Validation gate-set PR-AUC and whether the run *learns* (≥ 0.99; a failed run
never learns), with the state, failure reason and largest epoch drop of the feature 011 helpers;
L*_MC(r) is the feature 009 L* (the largest L at which ≥ 2 of 3 seeds learn). The RNN of the same
recipe comes from the pinned feature 011 summary: whether each seed learns, L*_RNN(r) and the
Test PR-AUC per seed (through `comparison-018.json`).

The rule (spec, Hypothesis handling) is the pure function `decide`:
- E(r, L): the RNN + MC learns at L, the RNN does not, and `mc_minus_rnn011 > 0` in all three
  seeds (a missing pair fails it);
- `improves`: E(r, 256) for both recipes;
- `worsens`: L*_MC(r) < L*_RNN(r) for both recipes (a null L* is below any L);
- `no_improvement`: no E(r, L) anywhere and L*_MC(r) = L*_RNN(r) for both recipes;
- outcome: `mixed` when `improves` and `worsens` both hold, else the one that holds, else `mixed`.
"""

import re
from datetime import UTC, datetime
from pathlib import Path

import ids_ctu13_experiment.experiments.summary as _summary
from ids_ctu13_mc_recipe_experiment.config import LENGTHS, RECIPES
from ids_ctu13_mc_recipe_experiment.experiments.compare import OUTPUT as COMPARISON
from ids_ctu13_mc_recipe_experiment.reference import require_reference_010, require_reference_011
from ids_ctu13_stability_experiment.experiments.summary import ENDED, _runs
from ids_experiment.experiments.records import RecordError, _read_sealed, _sealed, write_json

PRIMARY_LENGTH = "256"
SEEDS_REQUIRED = 2
PAIRED_SEEDS = 3


def _pattern(recipe):
    return re.compile(rf"rec018-{re.escape(recipe)}-L(?P<length>\d+)")


def learns(seeds):
    """A model learns at one L when at least two of its seeds learn."""
    return sum(bool(run.get("learns")) for run in seeds.values()) >= SEEDS_REQUIRED


def below(left, right):
    """`left < right` for L*, where a null L* is below any L (and two nulls are not)."""
    if left is None:
        return right is not None
    return right is not None and left < right


def evidence(mc_runs, rnn_runs, tests):
    """E(r, L) for one recipe and L: seeds -> runs of each model; `tests`: seed -> per-seed row."""
    differences = [row.get("mc_minus_rnn011") for row in tests.values()]
    higher = len(differences) == PAIRED_SEEDS and all(
        value is not None and value > 0 for value in differences
    )
    mc, rnn = learns(mc_runs), learns(rnn_runs)
    return {
        "mc_learns": mc,
        "rnn_learns": rnn,
        "test_higher_all_seeds": higher,
        "holds": mc and not rnn and higher,
    }


def decide(recipes):
    """The outcome over `{recipe: {"l_star_mc", "l_star_rnn", "evidence": {L: {"holds"}}}}`."""
    improves = all(entry["evidence"][PRIMARY_LENGTH]["holds"] for entry in recipes.values())
    worsens = all(below(entry["l_star_mc"], entry["l_star_rnn"]) for entry in recipes.values())
    no_improvement = not any(
        value["holds"] for entry in recipes.values() for value in entry["evidence"].values()
    ) and all(entry["l_star_mc"] == entry["l_star_rnn"] for entry in recipes.values())
    conditions = {
        "improves": improves,
        "worsens": worsens,
        "no_improvement": no_improvement,
    }
    holding = [name for name, value in conditions.items() if value]
    return conditions, holding[0] if len(holding) == 1 else "mixed"


def _tests(root, pattern):
    tests = {}
    for length, (path, _) in _summary._experiments(root, pattern).items():
        if (path / COMPARISON).is_file():
            tests[str(length)] = _read_sealed(path / COMPARISON, "record_hash")["per_seed"]
    return tests


def _recipe(root, recipe, rnn011, *, final):
    pattern = _pattern(recipe)
    experiments = _summary._experiments(root, pattern)
    table = _summary._table(Path(root), pattern).get("rnn_mc", {})
    states = _runs(root, pattern)
    runs = {}
    for length, seeds in states.items():
        for seed, run in seeds.items():
            if final and run["state"] not in ENDED:
                raise RecordError(f"rec018-{recipe}-L{length} seed {seed} has not ended")
            runs.setdefault(str(length), {})[str(seed)] = {
                **table.get(length, {}).get(seed, {}),
                **run,
            }
    tests = _tests(root, pattern)
    if final:
        if sorted(experiments) != sorted(LENGTHS):
            raise RecordError(f"The {recipe} grid is missing lengths: {sorted(experiments)}")
        missing = [length for length in map(str, LENGTHS) if length not in tests]
        if missing:
            raise RecordError(f"The {recipe} grid has no comparison at L = {missing}")
    rnn_runs = {
        length: {str(seed): run for seed, run in seeds.items()}
        for length, seeds in rnn011["runs"].items()
    }
    lengths = sorted({*runs, *tests}, key=int)
    return {
        "learning_rate": RECIPES[recipe],
        "runs": runs,
        "rnn011": rnn_runs,
        "l_star_mc": _summary._l_star(table),
        "l_star_rnn": rnn011["l_star"],
        "failures": sum(
            run["state"] == "failed" for seeds in runs.values() for run in seeds.values()
        ),
        "non_finite": sum(
            run["reason"] == "non_finite" for seeds in runs.values() for run in seeds.values()
        ),
        "test": tests,
        "evidence": {
            length: evidence(runs.get(length, {}), rnn_runs.get(length, {}), tests.get(length, {}))
            for length in lengths
        },
    }


def summarize(results_root, results_010, results_011, output):
    root = Path(results_root)
    kinds = {
        experiment["experiment_kind"]
        for recipe in RECIPES
        for _, experiment in _summary._experiments(root, _pattern(recipe)).values()
    }
    if not kinds:
        raise RecordError("No feature 018 experiment under the results root")
    if len(kinds) != 1:
        raise RecordError("Final and development experiments are never summarized together")
    final = kinds == {"final"}
    reference_010 = require_reference_010(results_010, final=final)
    reference_011 = require_reference_011(results_011, final=final)
    recipes = {
        recipe: _recipe(root, recipe, reference_011["recipes"][recipe], final=final)
        for recipe in RECIPES
    }
    if not all(PRIMARY_LENGTH in entry["evidence"] for entry in recipes.values()):
        if final:
            raise RecordError(f"Both recipes need L = {PRIMARY_LENGTH} to apply the rule")
        conditions, outcome = None, None
    else:
        conditions, outcome = decide(recipes)
    summary = _sealed(
        {
            "schema_version": 1,
            "experiment_kind": "final" if final else "development",
            "learns_pr_auc": _summary.LEARNS_PR_AUC,
            "recipes": recipes,
            "reference_011": {
                "summary_record_hash": reference_011["summary_record_hash"],
                "l_star": {
                    recipe: entry["l_star"] for recipe, entry in reference_011["recipes"].items()
                },
            },
            "reference_010": {"summary_record_hash": reference_010["summary"]["record_hash"]},
            "conditions": conditions,
            "outcome": outcome,
            "created_at": datetime.now(UTC).isoformat(),
        },
        "record_hash",
    )
    output = Path(output)
    write_json(output, summary, overwrite=output.exists())
    return summary
