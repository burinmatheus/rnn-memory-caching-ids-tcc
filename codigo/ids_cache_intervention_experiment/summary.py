"""Paired bootstrap, the Δ of each intervention, the classes and the outcome by L (R-07).

Reads the sealed feature 016 records and their logits only. For every run, Δ is
PR-AUC(original) − PR-AUC(intervention) on the Validation, with the PR-AUC computed as the
project's ranking metrics (float64 sigmoid, `average_precision_score`). The bootstrap resamples
matched pairs with replacement (both windows of each drawn pair), 2000 times, from one generator
seeded 16016, so every run and both interventions share the same resamples. An intervention
changes the performance when Δ ≥ 0.01 and the lower 2.5% bound is above zero. The class of a run
comes from (swap_final changes, swap_cache changes); the outcome of an L is the class of at least
4 of its 6 seeds, else `misto`. A run whose original condition did not reproduce its recorded
PR-AUC has no Δ and no class.
"""

from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score

from ids_cache_intervention_experiment import config as _config
from ids_cache_intervention_experiment.config import RecordMismatch
from ids_cache_intervention_experiment.scoring import require_reference
from ids_experiment.evaluation.metrics import _sigmoid
from ids_experiment.experiments.records import _read_sealed, _sealed, file_hash, write_json


def resamples(pairs, *, count=_config.RESAMPLES, seed=_config.BOOTSTRAP_SEED):
    """Window indices `[count, 2 * pairs]` of `count` resamples of whole matched pairs."""
    drawn = np.random.default_rng(seed).integers(0, pairs, size=(count, pairs))
    return np.stack([2 * drawn, 2 * drawn + 1], axis=2).reshape(count, 2 * pairs)


def pr_auc(probabilities, targets):
    return float(average_precision_score(targets, probabilities))


def delta(original, intervened, targets, indices):
    """Δ PR-AUC with its percentile interval over the given resamples."""
    value = pr_auc(original, targets) - pr_auc(intervened, targets)
    draws = np.array(
        [pr_auc(original[i], targets[i]) - pr_auc(intervened[i], targets[i]) for i in indices]
    )
    low, high = np.quantile(draws, _config.INTERVAL)
    changes = bool(value >= _config.THRESHOLD and low > 0)
    return {"value": float(value), "low": float(low), "high": float(high), "changes": changes}


def classify(deltas):
    return _config.CLASSES[(deltas["swap_final"]["changes"], deltas["swap_cache"]["changes"])]


def outcome(classes):
    counted = Counter(value for value in classes if value is not None)
    winners = [name for name, count in counted.items() if count >= _config.SEEDS_REQUIRED]
    return winners[0] if winners else "misto"


def _records(results_root, length):
    root = Path(results_root) / _config.experiment_id(length)
    found = {}
    for path in sorted(root.glob("*/intervention.json")):
        record = _read_sealed(path, "record_hash")
        if file_hash(path.parent / "logits.npy") != record["logits_sha256"]:
            raise RecordMismatch(f"{path.parent.name}/logits.npy differs from its sealed record")
        found[record["seed"]] = (record, np.load(path.parent / "logits.npy", allow_pickle=False))
    return found


def summarize(results_root, results_007, results_013, output):
    reference = require_reference(results_007, results_013)
    runs, outcomes, counts, secondary = {}, {}, {}, {}
    indices = None
    for length in _config.LENGTHS:
        found = _records(results_root, length)
        if not found:
            continue
        runs[str(length)], secondary[str(length)] = {}, {}
        for seed, (record, logits) in sorted(found.items()):
            targets = (np.arange(len(logits)) % 2).astype(np.int8)
            if indices is None or indices.shape[1] != len(logits):
                indices = resamples(len(logits) // 2)
            probabilities = _sigmoid(logits)
            entry = {
                "status": record["reproduction"]["status"],
                "pr_auc": {c: record["metrics"][c]["pr_auc"] for c in _config.CONDITIONS},
                "delta": None,
                "class": None,
            }
            if entry["status"] == "reproduced":
                entry["delta"] = {
                    name: delta(
                        probabilities[:, 0],
                        probabilities[:, _config.CONDITIONS.index(name)],
                        targets,
                        indices,
                    )
                    for name in _config.INTERVENTIONS
                }
                entry["class"] = classify(entry["delta"])
            runs[str(length)][str(seed)] = entry
            secondary[str(length)][str(seed)] = {
                c: {
                    key: record["metrics"][c][key]
                    for key in ("paired_accuracy", "mean_logit", "gate", "roc_auc")
                }
                for c in _config.CONDITIONS
            }
        classes = [entry["class"] for entry in runs[str(length)].values()]
        outcomes[str(length)] = outcome(classes)
        counts[str(length)] = dict(Counter(value or "not_reproduced" for value in classes))
    if not runs:
        raise RecordMismatch("No feature 016 record under the results root")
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
            "outcome": outcomes,
            "counts": counts,
            "secondary": secondary,
            "reference_007": reference["reference_007"],
            "reference_013": {"summary_sha256": reference["summary_013_sha256"]},
            "created_at": datetime.now(UTC).isoformat(),
        },
        "record_hash",
    )
    output = Path(output)
    write_json(output, summary, overwrite=output.exists())
    return summary
