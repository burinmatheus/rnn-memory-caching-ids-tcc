"""Paired bootstrap of GRU − GRU + MC by seed, and the outcome by L (R-07).

Reads the sealed feature 017 records and their Validation scores only. For every L and seed, Δ is
PR-AUC(final-state probe, GRU) − PR-AUC(final-state probe, GRU + MC), with the PR-AUC of
`average_precision_score`. The bootstrap resamples matched pairs with replacement (both windows of
each drawn pair), 2000 times, from one generator seeded 17017, the same resamples for both models,
every seed and every L. H-SUB holds in an L when Δ ≥ 0.01 with the lower 2.5% bound above zero in at
least 4 of its 6 seeds; H-INV when Δ ≤ −0.01 with the upper bound below zero in at least 4; else
H-EQ. A seed with a run that did not reproduce its recorded PR-AUC counts for neither side. The
same Δ for the segment-0 probe is reported without a rule.
"""

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score

from ids_cache_intervention_experiment.summary import resamples
from ids_experiment.experiments.records import _read_sealed, _sealed, file_hash, write_json
from ids_state_probe_experiment import config as _config
from ids_state_probe_experiment.config import RecordMismatch
from ids_state_probe_experiment.scoring import require_reference


def pr_auc(scores, targets):
    return float(average_precision_score(targets, scores))


def delta(gru, gru_mc, targets, indices):
    value = pr_auc(gru, targets) - pr_auc(gru_mc, targets)
    draws = np.array([pr_auc(gru[i], targets[i]) - pr_auc(gru_mc[i], targets[i]) for i in indices])
    low, high = np.quantile(draws, _config.INTERVAL)
    return {
        "value": float(value),
        "low": float(low),
        "high": float(high),
        "sub": bool(value >= _config.THRESHOLD and low > 0),
        "inv": bool(value <= -_config.THRESHOLD and high < 0),
    }


def outcome(deltas):
    counted = [d for d in deltas if d is not None]
    if sum(d["sub"] for d in counted) >= _config.SEEDS_REQUIRED:
        return "H-SUB"
    if sum(d["inv"] for d in counted) >= _config.SEEDS_REQUIRED:
        return "H-INV"
    return "H-EQ"


def _records(results_root, length):
    root = Path(results_root) / _config.experiment_id(length)
    found = {}
    for path in sorted(root.glob("*/probe.json")):
        record = _read_sealed(path, "record_hash")
        if file_hash(path.parent / "scores.npy") != record["scores_sha256"]:
            raise RecordMismatch(f"{path.parent.name}/scores.npy differs from its sealed record")
        scores = np.load(path.parent / "scores.npy", allow_pickle=False)
        found[(record["model"], record["seed"])] = (record, scores)
    return found


def summarize(results_root, results_007, results_013, output):
    reference = require_reference(results_007, results_013)
    runs, deltas, outcomes, counts = {}, {}, {}, {}
    indices = None
    for length in _config.LENGTHS:
        found = _records(results_root, length)
        if not found:
            continue
        runs[str(length)], deltas[str(length)] = {}, {}
        for seed in _config.SEEDS:
            pair = {model: found.get((model, seed)) for model in _config.MODELS}
            runs[str(length)][str(seed)] = {
                model: None
                if entry is None
                else {
                    "status": entry[0]["reproduction"]["status"],
                    "run_state_013": entry[0]["run_state_013"],
                    "model_pr_auc": entry[0]["reproduction"]["model_pr_auc"],
                    "probe_final": entry[0]["probes"]["final"]["pr_auc"],
                    "probe_segment_0": entry[0]["probes"]["segment_0"]["pr_auc"],
                    "converged": {
                        name: entry[0]["probes"][name]["converged"] for name in _config.POSITIONS
                    },
                }
                for model, entry in pair.items()
            }
            usable = all(
                entry is not None and entry[0]["reproduction"]["status"] == "reproduced"
                for entry in pair.values()
            )
            if not usable:
                deltas[str(length)][str(seed)] = None
                continue
            gru, gru_mc = pair["gru"][1], pair["gru_mc"][1]
            targets = (np.arange(len(gru)) % 2).astype(np.int8)
            if indices is None or indices.shape[1] != len(gru):
                indices = resamples(
                    len(gru) // 2, count=_config.RESAMPLES, seed=_config.BOOTSTRAP_SEED
                )
            final = delta(gru[:, 0], gru_mc[:, 0], targets, indices)
            first = delta(gru[:, 1], gru_mc[:, 1], targets, indices)
            deltas[str(length)][str(seed)] = {
                "final": final,
                "segment_0": {key: first[key] for key in ("value", "low", "high")},
            }
        finals = [None if d is None else d["final"] for d in deltas[str(length)].values()]
        outcomes[str(length)] = outcome(finals)
        counted = [d for d in finals if d is not None]
        counts[str(length)] = {
            "sub": sum(d["sub"] for d in counted),
            "inv": sum(d["inv"] for d in counted),
            "neither": sum(not (d["sub"] or d["inv"]) for d in counted),
            "not_counted": len(finals) - len(counted),
        }
    if not runs:
        raise RecordMismatch("No feature 017 record under the results root")
    summary = _sealed(
        {
            "schema_version": 1,
            "threshold": _config.THRESHOLD,
            "bootstrap": {
                "resamples": _config.RESAMPLES,
                "seed": _config.BOOTSTRAP_SEED,
                "unit": "pair",
                "interval": list(_config.INTERVAL),
            },
            "runs": runs,
            "delta": deltas,
            "outcome": outcomes,
            "counts": counts,
            "reference_007": reference["reference_007"],
            "reference_013": {"summary_sha256": reference["summary_013_sha256"]},
            "created_at": datetime.now(UTC).isoformat(),
        },
        "record_hash",
    )
    output = Path(output)
    write_json(output, summary, overwrite=output.exists())
    return summary
