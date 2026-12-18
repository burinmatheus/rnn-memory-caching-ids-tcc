"""K*, the pre-registered outcome and the gate reading of feature 015 (plan R-07).

Reads records only. A run's history is that of its whole lineage: an attempt resumed from a
checkpoint (`-r1`, `parent_run_id`) continues its parent's history, so the attempts are merged by
their recorded `epoch` (a later attempt overrides an epoch it retrained), and an epoch none of them
recorded is reported as missing. A run's learning epoch is the first recorded epoch whose
Validation PR-AUC exceeds the profile's threshold (0.9); a failed run does not learn (its history
count is kept beside it). A model learns at K when at least `seeds_required` (4 of 6) seeds learn within the
60 epochs, and its K* is the largest K at which it learns, or None. Then:
- `inconclusive`: neither model learns at K = 1;
- `H-S` (the cache helps to select): K*_GRU+MC > K*_GRU, None counting as 0;
- `H-T` (tie): the two K* are equal;
- `H-N` (the cache hinders): K*_GRU+MC < K*_GRU.
Reported alongside, never deciding: the seeds learning by epoch 30 and 60, the median learning
epoch, the stable seeds, the H-G reading of every GRU + MC run and the feature 007 positive-evidence
rule on the interleaved probe Test.
"""

import re
import statistics
from datetime import UTC, datetime
from pathlib import Path

from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    read_json,
    read_jsonl,
    read_run,
    write_json,
)
from ids_probe_experiment.experiments.protocol import latest_attempts
from ids_probe_experiment.experiments.summary import _test_pr_auc
from ids_probe_interleave_experiment import config as _config
from ids_probe_interleave_experiment.stages import require_reference

EXPERIMENT = re.compile(r"probe015-K(?P<k>\d+)")
FIRST = 30


def _experiments(root):
    found = {}
    for path in sorted(Path(root).iterdir()):
        match = EXPERIMENT.fullmatch(path.name)
        if match and (path / "experiment.json").is_file():
            found[int(match["k"])] = (path, _read_sealed(path / "experiment.json", "record_hash"))
    return dict(sorted(found.items()))


def lineage_history(root, record):
    """`{epoch: Validation PR-AUC}` over the attempt and every parent it resumed from."""
    chain, current = [], record
    while current is not None:
        chain.append(current)
        parent = current.get("parent_run_id")
        current = read_run(Path(root) / parent) if parent else None
    history = {}
    for attempt in reversed(chain):
        path = Path(root) / attempt["run_id"] / "history.jsonl"
        for entry in read_jsonl(path) if path.is_file() else []:
            history[int(entry["epoch"])] = entry["validation"].get("pr_auc")
    return dict(sorted(history.items())), [attempt["run_id"] for attempt in reversed(chain)]


def learning_epoch(history, threshold):
    return next(
        (epoch for epoch, value in history.items() if value is not None and value > threshold),
        None,
    )


def outcome(learns, k_star):
    if not (learns["gru"].get(1) or learns["gru_mc"].get(1)):
        return "inconclusive"
    base, cached = k_star["gru"] or 0, k_star["gru_mc"] or 0
    if cached > base:
        return "H-S"
    if cached == base:
        return "H-T"
    return "H-N"


def _gate(root, run_id):
    path = root / "inspection" / run_id / "inspection.json"
    if not path.is_file():
        return None
    inspection = read_json(path)
    positive = inspection["positive"]
    return {
        "reading": inspection["reading"],
        "target_segment_mean": positive.get("target_segment_mean_weight"),
        "distractor_trigger_segment_mean": positive.get("distractor_trigger_segment_mean_weight"),
        "last_segment_mean": positive.get("last_segment_mean_weight"),
        "uniform": positive.get("uniform_weight"),
        "coincide_share": positive.get("target_and_distractor_coincide_share"),
    }


def summarize(results_root, results_007, output):
    reference = require_reference(results_007)
    found = _experiments(results_root)
    if not found:
        raise RecordError("No feature 015 experiment under the results root")
    configuration = next(iter(found.values()))[1]["configuration"]
    threshold = configuration["learning_criterion"]["threshold"]
    required = configuration["learning_criterion"]["seeds_required"]
    final = {experiment["experiment_kind"] for _, experiment in found.values()} == {"final"}
    if final and sorted(found) != list(_config.KS):
        raise RecordError(f"The final grid is missing K: {sorted(found)}")
    runs = {model: {} for model in _config.MODELS}
    learned, learns, tests = {}, {}, {}
    for k, (root, experiment) in found.items():
        tests[k] = _test_pr_auc(root)
        for record in latest_attempts(root, experiment).values():
            history, attempts = lineage_history(root, record)
            history_epoch = learning_epoch(history, threshold)
            epoch = None if record["state"] == "failed" else history_epoch
            values = [value for value in history.values() if value is not None]
            last = history[max(history)] if history else None
            final = max(history) if history else 0
            runs[record["model"]].setdefault(str(k), {})[str(record["seed"])] = {
                "state": record["state"],
                "attempts": attempts,
                "learned_epoch": epoch,
                "history_learned_epoch": history_epoch,
                "stable": (last is not None and last > threshold) if epoch is not None else None,
                "epochs": final,
                "missing_epochs": [e for e in range(1, final + 1) if e not in history],
                "best_validation_pr_auc": max(values, default=None),
                "gate": _gate(root, record["run_id"]) if record["model"] == "gru_mc" else None,
            }
    for model in _config.MODELS:
        learned[model], learns[model] = {}, {}
        for k in found:
            entries = list(runs[model].get(str(k), {}).values())
            hits = [run["learned_epoch"] for run in entries if run["learned_epoch"] is not None]
            learned[model][str(k)] = {
                "seeds": len(entries),
                "by_epoch_30": sum(epoch <= FIRST for epoch in hits),
                "by_epoch_60": len(hits),
                "median_epoch": statistics.median(hits) if hits else None,
                "stable": sum(run["stable"] is True for run in entries),
            }
            learns[model][k] = len(hits) >= required
    k_star = {
        model: max((k for k in found if learns[model][k]), default=None) for model in _config.MODELS
    }
    gate_reading = {
        str(k): {
            seed: (run["gate"] or {}).get("reading") if run["learned_epoch"] is not None else None
            for seed, run in runs["gru_mc"].get(str(k), {}).items()
        }
        for k in found
    }
    positive = {}
    for k in found:
        seeds = sorted(int(seed) for seed in runs["gru_mc"].get(str(k), {}))
        test = tests[k]
        higher = bool(seeds) and all(
            ("gru_mc", seed) in test
            and ("gru", seed) in test
            and test[("gru_mc", seed)] > test[("gru", seed)]
            for seed in seeds
        )
        base_fails = (
            sum(run["learned_epoch"] is None for run in runs["gru"].get(str(k), {}).values())
            >= required
        )
        positive[str(k)] = {
            "mc_learns": learns["gru_mc"][k],
            "base_fails": base_fails,
            "test_higher_all_seeds": higher,
            "holds": learns["gru_mc"][k] and base_fails and higher,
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
            "k_star": k_star,
            "outcome": outcome(learns, k_star),
            "gate_reading": gate_reading,
            "positive_evidence": positive,
            "reference_007": reference,
            "created_at": datetime.now(UTC).isoformat(),
        },
        "record_hash",
    )
    output = Path(output)
    write_json(output, summary, overwrite=output.exists())
    return summary
