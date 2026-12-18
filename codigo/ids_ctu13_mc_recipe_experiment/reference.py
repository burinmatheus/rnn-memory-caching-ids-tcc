"""The sealed feature 010 and feature 011 records feature 018 is conditioned on (plan R-03).

- Feature 010: checked by the feature 011 `require_reference`, with the feature 011 pins (the
  approved gate decision, the C&C-only view record and the grid summary).
- Feature 011: `require_reference_011` reads `results/ctu011/` and checks, before any training,
  freeze, comparison or summary:
  - `summary.json` is the pinned file (`SUMMARY_011_SHA256`), its seal is intact, it is the pinned
    record (`SUMMARY_011_RECORD_HASH`) and it cites the pinned feature 010 summary;
  - every `stab011-<recipe>-L<L>` experiment the summary lists has an intact seal, the RNN alone,
    the recipe's learning rate, seeds 42-44 and the pinned C&C-only view as `targets_hash`.

  It returns, per recipe, the RNN L* and, per L and seed, whether the RNN learns and its Test
  PR-AUC, which is what the outcome rule reads from feature 011.

The feature 011 Test is never opened again: the numbers come from its sealed summary.
"""

from pathlib import Path

from ids_ctu13_mc_recipe_experiment import config as _config
from ids_ctu13_stability_experiment import config as _config_011
from ids_ctu13_stability_experiment.config import ReferenceMismatch
from ids_ctu13_stability_experiment.reference import (
    require_admitted_view,
    require_reference,
    require_view,
)
from ids_experiment.experiments.records import RecordError, _read_sealed, file_hash

__all__ = [
    "ReferenceMismatch",
    "require_admitted_view",
    "require_reference_010",
    "require_reference_011",
    "require_view",
]

SUMMARY = "summary.json"
SEEDS = [42, 43, 44]


def require_reference_010(results_010, *, final=True):
    return require_reference(results_010, final=final)


def _experiment_011(root, recipe, length):
    path = root / f"stab011-{recipe}-L{length}" / "experiment.json"
    if not path.is_file():
        raise ReferenceMismatch(f"No feature 011 experiment stab011-{recipe}-L{length}")
    try:
        experiment = _read_sealed(path, "record_hash")
    except RecordError:
        raise ReferenceMismatch(f"stab011-{recipe}-L{length} failed its seal") from None
    if (
        experiment["models"] != ["rnn"]
        or experiment["seeds"] != SEEDS
        or experiment["configuration"]["training"]["learning_rate"] != _config.RECIPES[recipe]
        or experiment["admission_identity"].get("targets_hash") != _config_011.VIEW_HASH
    ):
        raise ReferenceMismatch(f"stab011-{recipe}-L{length} is not the pinned feature 011 run")
    return experiment


def require_reference_011(results_011, *, final=True):
    root = Path(results_011)
    path = root / SUMMARY
    if not path.is_file() or file_hash(path) != _config.SUMMARY_011_SHA256:
        raise ReferenceMismatch("The feature 011 summary is not the pinned file")
    try:
        summary = _read_sealed(path, "record_hash")
    except RecordError:
        raise ReferenceMismatch("The feature 011 summary failed its seal") from None
    if summary["record_hash"] != _config.SUMMARY_011_RECORD_HASH:
        raise ReferenceMismatch("The feature 011 summary is not the pinned record")
    cited = summary["reference_010"]["summary_record_hash"]
    if cited != _config_011.SUMMARY_010_RECORD_HASH:
        raise ReferenceMismatch("The feature 011 summary cites another feature 010 summary")
    if final and summary["experiment_kind"] != "final":
        raise ReferenceMismatch("A final feature 018 step needs the final feature 011 summary")
    recipes = {}
    for recipe in _config.RECIPES:
        entry = summary["recipes"][recipe]
        lengths = sorted(int(length) for length in entry["runs"])
        for length in lengths:
            _experiment_011(root, recipe, length)
        recipes[recipe] = {
            "l_star": entry["l_star"],
            "runs": {
                length: {
                    int(seed): {"gate_pr_auc": run["gate_pr_auc"], "learns": run["learns"]}
                    for seed, run in entry["runs"][length].items()
                }
                for length in entry["runs"]
            },
            "test": {
                length: {
                    int(seed): row["test_pr_auc"] if row["status"] == "evaluated" else None
                    for seed, row in entry["test"].get(length, {}).items()
                }
                for length in entry["runs"]
            },
        }
    return {
        "summary_sha256": _config.SUMMARY_011_SHA256,
        "summary_record_hash": summary["record_hash"],
        "recipes": recipes,
    }
