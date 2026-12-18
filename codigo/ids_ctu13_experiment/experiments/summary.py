"""L* per model and the stage-2 hypothesis H-B′ (spec, Clarifications 2026-10-08, T937–T938).

Reads records only. A model *learns* at L when its Validation gate-set PR-AUC (the
`gate-metrics.json` of each run) is at least `LEARNS_PR_AUC` in at least 2 of 3 seeds; L* is
the largest grid L at which it learns. A run's *learning epoch* is the first epoch whose
Validation PR-AUC (selection sample, `history.jsonl`) reaches the same value.

- **H-B′**: L*_cached > L*_base; or, with the same L*, the cached model learns in fewer epochs
  in every seed at that L.
- **Positive evidence** (the feature 007 rule, gateless pair): at some L the cached model learns
  in ≥ 2 of 3 seeds, the base model learns in ≤ 1 of 3, and the cached Test PR-AUC is higher in
  all three seeds.
The GRU ceiling L* is reported alongside, for reference.
"""

import re
from datetime import UTC, datetime
from pathlib import Path

from ids_ctu13_experiment.config import LEARNS_PR_AUC
from ids_ctu13_experiment.evaluation.gate import GATE_METRICS
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    read_json,
    read_jsonl,
    write_json,
)
from ids_probe_experiment.experiments.protocol import latest_attempts

GRID = re.compile(r"grid009-L(?P<length>\d+)")
CEILING = re.compile(r"ceiling009-L(?P<length>\d+)")


def _experiments(root, pattern):
    result = {}
    for path in sorted(Path(root).iterdir()):
        match = pattern.fullmatch(path.name)
        if match and (path / "experiment.json").is_file():
            result[int(match["length"])] = (
                path,
                _read_sealed(path / "experiment.json", "record_hash"),
            )
    return dict(sorted(result.items()))


def _learning_epoch(run_root):
    for entry in read_jsonl(run_root / "history.jsonl"):
        value = entry["validation"].get("pr_auc")
        if value is not None and value >= LEARNS_PR_AUC:
            return entry["epoch"]
    return None


def _table(root, pattern):
    table = {}
    for length, (path, experiment) in _experiments(root, pattern).items():
        for record in latest_attempts(path, experiment).values():
            metrics_path = path / record["run_id"] / GATE_METRICS
            gate = (
                _read_sealed(metrics_path, "record_hash")["pr_auc"]
                if metrics_path.is_file()
                else None
            )
            table.setdefault(record["model"], {}).setdefault(length, {})[record["seed"]] = {
                "gate_pr_auc": gate,
                "learns": gate is not None and gate >= LEARNS_PR_AUC,
                "learning_epoch": _learning_epoch(path / record["run_id"])
                if record["state"] in ("selected", "evaluating", "completed")
                else None,
            }
    return table


def _l_star(runs):
    learned = [
        length for length, seeds in runs.items() if sum(v["learns"] for v in seeds.values()) >= 2
    ]
    return max(learned) if learned else None


def _test_pr_auc(path):
    pointer = path / "comparison.json"
    if not pointer.is_file():
        return {}
    comparison = _read_sealed(path / read_json(pointer)["reference"], "record_hash")
    return {
        (row["model"], row["seed"]): row["pr_auc"]
        for row in comparison["per_run"]
        if row["status"] == "evaluated"
    }


def _keys(table):
    """String keys for the sealed record: model -> L -> seed -> values."""
    return {
        model: {
            str(length): {str(seed): value for seed, value in seeds.items()}
            for length, seeds in runs.items()
        }
        for model, runs in table.items()
    }


def summarize_grid(results_root, output):
    results_root, output = Path(results_root), Path(output)
    grid = _table(results_root, GRID)
    ceiling = _table(results_root, CEILING)
    l_star = {model: _l_star(runs) for model, runs in grid.items()}
    base, cached = "rnn", "rnn_mc"
    hypothesis = {"rule": "L*_rnn_mc > L*_rnn, or the same L* and fewer epochs in every seed"}
    if l_star.get(cached) is not None and (l_star.get(base) or 0) < l_star[cached]:
        hypothesis["holds"], hypothesis["by"] = True, "larger L*"
    elif l_star.get(cached) is not None and l_star.get(cached) == l_star.get(base):
        length = l_star[cached]
        seeds = grid[cached][length]
        fewer = all(
            seeds[s]["learning_epoch"] is not None
            and grid[base][length][s]["learning_epoch"] is not None
            and seeds[s]["learning_epoch"] < grid[base][length][s]["learning_epoch"]
            for s in seeds
        )
        hypothesis["holds"], hypothesis["by"] = fewer, "fewer epochs at the common L*"
    else:
        hypothesis["holds"], hypothesis["by"] = False, "L*_rnn_mc not above L*_rnn"
    positive = {}
    experiments = _experiments(results_root, GRID)
    for length, (path, _) in experiments.items():
        cached_runs, base_runs = (
            grid.get(cached, {}).get(length, {}),
            grid.get(base, {}).get(length, {}),
        )
        test = _test_pr_auc(path)
        higher = bool(test) and all(
            test.get((cached, s)) is not None
            and test.get((base, s)) is not None
            and test[(cached, s)] > test[(base, s)]
            for s in cached_runs
        )
        positive[str(length)] = {
            "cached_learns": sum(v["learns"] for v in cached_runs.values()),
            "base_learns": sum(v["learns"] for v in base_runs.values()),
            "test_pr_auc_higher_all_seeds": higher if test else None,
        }
        positive[str(length)]["holds"] = (
            positive[str(length)]["cached_learns"] >= 2
            and positive[str(length)]["base_learns"] <= 1
            and positive[str(length)]["test_pr_auc_higher_all_seeds"] is True
        )
    summary = _sealed(
        {
            "schema_version": 1,
            "learns_pr_auc": LEARNS_PR_AUC,
            "grid": _keys(grid),
            "ceiling_gru": _keys(ceiling),
            "l_star": l_star,
            "l_star_ceiling_gru": _l_star(ceiling.get("gru", {})),
            "h_b_prime": hypothesis,
            "positive_evidence": positive,
            "positive_evidence_any": any(item["holds"] for item in positive.values()),
            "created_at": datetime.now(UTC).isoformat(),
        },
        "record_hash",
    )
    write_json(output, summary, overwrite=output.exists())
    return summary
