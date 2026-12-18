"""L*, learning by epoch 30 and 60, and the pre-registered outcome of feature 013 (plan R-04, R-05).

Reads records only. A run's learning epoch is the first epoch of `history.jsonl` whose Validation
PR-AUC exceeds the profile's threshold (0.9, the feature 007 rule); a model learns at L when at least
`seeds_required` (4 of 6) seeds learn within the 60 epochs. With both models learning or not at
L = 1024 and 4096:
- `inconclusive`: the GRU + MC does not learn at both L;
- `H-O` (budget or seed explains the feature 007 H-B): the GRU learns at L = 4096;
- `H-O partial`: the GRU learns at L = 1024 but not at 4096;
- `H-M` (the cache explains it): the GRU learns at neither.
Reported alongside, never deciding: the seeds learning by epoch 30 and 60, the median learning
epoch, the feature 007 positive-evidence rule on the probe Test, and whether epochs 1-30 of seeds
42-44 repeat the feature 007 Validation history.
"""

import re
import statistics
from datetime import UTC, datetime
from pathlib import Path

from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    read_jsonl,
    write_json,
)
from ids_probe_budget_experiment import config as _config
from ids_probe_budget_experiment.stages import require_reference
from ids_probe_experiment.experiments.protocol import latest_attempts
from ids_probe_experiment.experiments.summary import _test_pr_auc

EXPERIMENT = re.compile(r"probe013-L(?P<length>\d+)")
REPRODUCIBLE = 1e-6
FIRST = 30


def _experiments(root):
    found = {}
    for path in sorted(Path(root).iterdir()):
        match = EXPERIMENT.fullmatch(path.name)
        if match and (path / "experiment.json").is_file():
            found[int(match["length"])] = (
                path,
                _read_sealed(path / "experiment.json", "record_hash"),
            )
    return dict(sorted(found.items()))


def _curve(run_root):
    path = run_root / "history.jsonl"
    return (
        [entry["validation"].get("pr_auc") for entry in read_jsonl(path)] if path.is_file() else []
    )


def learning_epoch(curve, threshold):
    for epoch, value in enumerate(curve, start=1):
        if value is not None and value > threshold:
            return epoch
    return None


def outcome(learns):
    if not (learns["gru_mc"].get(1024) and learns["gru_mc"].get(4096)):
        return "inconclusive"
    if learns["gru"].get(4096):
        return "H-O"
    if learns["gru"].get(1024):
        return "H-O partial"
    return "H-M"


def _reproducibility(curve, results_007, model, length, seed):
    run = Path(results_007) / f"probe007-L{length}" / f"probe007-L{length}-{model}-{seed}"
    reference = _curve(run)
    if len(reference) < FIRST or len(curve) < FIRST:
        return None
    pairs = list(zip(curve[:FIRST], reference[:FIRST], strict=True))
    if any(a is None or b is None for a, b in pairs):
        return None
    difference = max(abs(a - b) for a, b in pairs)
    return {"max_abs_difference": difference, "identical": difference <= REPRODUCIBLE}


def summarize(results_root, results_007, output):
    reference = require_reference(results_007)
    found = _experiments(results_root)
    if not found:
        raise RecordError("No feature 013 experiment under the results root")
    configuration = next(iter(found.values()))[1]["configuration"]
    threshold = configuration["learning_criterion"]["threshold"]
    required = configuration["learning_criterion"]["seeds_required"]
    final = {experiment["experiment_kind"] for _, experiment in found.values()} == {"final"}
    if final and sorted(found) != list(_config.LENGTHS):
        raise RecordError(f"The final grid is missing lengths: {sorted(found)}")
    runs = {model: {} for model in _config.MODELS}
    learned, learns, reproducibility, tests = {}, {}, {}, {}
    for length, (root, experiment) in found.items():
        tests[length] = _test_pr_auc(root)
        for record in latest_attempts(root, experiment).values():
            curve = _curve(root / record["run_id"])
            epoch = learning_epoch(curve, threshold)
            if record["state"] == "failed":
                epoch = None
            runs[record["model"]].setdefault(str(length), {})[str(record["seed"])] = {
                "state": record["state"],
                "learned_epoch": epoch,
                "epochs": len(curve),
                "best_validation_pr_auc": max((v for v in curve if v is not None), default=None),
            }
            if record["seed"] in (42, 43, 44):
                reproducibility.setdefault(record["model"], {}).setdefault(str(length), {})[
                    str(record["seed"])
                ] = _reproducibility(curve, results_007, record["model"], length, record["seed"])
    for model in _config.MODELS:
        learned[model], learns[model] = {}, {}
        for length in found:
            epochs = [run["learned_epoch"] for run in runs[model].get(str(length), {}).values()]
            hits = [epoch for epoch in epochs if epoch is not None]
            learned[model][str(length)] = {
                "seeds": len(epochs),
                "by_epoch_30": sum(epoch <= FIRST for epoch in hits),
                "by_epoch_60": len(hits),
                "median_epoch": statistics.median(hits) if hits else None,
            }
            learns[model][length] = len(hits) >= required
    l_star = {
        model: max((length for length in found if learns[model][length]), default=None)
        for model in _config.MODELS
    }
    positive = {}
    for length in found:
        seeds = sorted(int(seed) for seed in runs["gru_mc"].get(str(length), {}))
        test = tests[length]
        higher = all(
            ("gru_mc", seed) in test
            and ("gru", seed) in test
            and test[("gru_mc", seed)] > test[("gru", seed)]
            for seed in seeds
        )
        base_fails = (
            sum(run["learned_epoch"] is None for run in runs["gru"].get(str(length), {}).values())
            >= required
        )
        positive[str(length)] = {
            "mc_learns": learns["gru_mc"][length],
            "base_fails": base_fails,
            "test_higher_all_seeds": higher,
            "holds": learns["gru_mc"][length] and base_fails and higher,
        }
    summary = _sealed(
        {
            "schema_version": 1,
            "experiment_kind": "final" if final else "development",
            "learning_threshold": threshold,
            "seeds_required": required,
            "runs": runs,
            "learned": learned,
            "learns": {m: {str(k): v for k, v in by.items()} for m, by in learns.items()},
            "l_star": l_star,
            "l_star_007": _config.L_STAR_007,
            "outcome": outcome(learns),
            "positive_evidence": positive,
            "reproducibility_007": reproducibility,
            "reference_007": reference,
            "created_at": datetime.now(UTC).isoformat(),
        },
        "record_hash",
    )
    output = Path(output)
    write_json(output, summary, overwrite=output.exists())
    return summary
