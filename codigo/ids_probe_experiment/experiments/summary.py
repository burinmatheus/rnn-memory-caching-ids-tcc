"""Learned distance per model and the inputs of hypotheses H-A to H-D (spec, Hypothesis handling).

Reads records only and never opens a Test: training records give the learning epochs, the
comparisons give the probe-Test PR-AUC for the positive-evidence criterion, and the gate
inspections give the trigger-segment weight for H-D.
"""

from datetime import UTC, datetime
from pathlib import Path

from ids_experiment.experiments.records import _read_sealed, _sealed, read_json, write_json
from ids_probe_experiment.config import MC_MODELS, MODELS
from ids_probe_experiment.experiments.protocol import latest_attempts


def _experiments(root, names=None):
    root = Path(root)
    if names is None:
        names = sorted(path.name for path in root.iterdir() if (path / "experiment.json").is_file())
    result = {}
    for name in names:
        experiment = _read_sealed(root / name / "experiment.json", "record_hash")
        result[experiment["length"]] = (root / name, experiment)
    return dict(sorted(result.items()))


def _test_pr_auc(experiment_root):
    pointer = experiment_root / "comparison.json"
    if not pointer.is_file():
        return {}
    comparison = _read_sealed(experiment_root / read_json(pointer)["reference"], "record_hash")
    return {
        (row["model"], row["seed"]): row["extended"]["pr_auc"]
        for row in comparison["per_run"]
        if row["status"] == "evaluated"
    }


def _gate(experiment_root, run_id):
    path = experiment_root / "inspection" / run_id / "inspection.json"
    if not path.is_file():
        return None
    inspection = read_json(path)
    return {
        "positive_trigger_segment_mean": inspection["positive"]["trigger_segment_mean_weight"],
        "negative_trigger_segment_mean": inspection["negative"]["trigger_segment_mean_weight"],
        "uniform": inspection["positive"]["uniform_weight"],
        "selective": inspection["positive"]["trigger_segment_mean_weight"] >= 0.5,
    }


def _l(value):
    """L* of a model that never learns counts as 0 in the orderings."""
    return value or 0


def _fewer_epochs(runs, cached, base, l_star):
    """H-B tie rule: at the largest common L*, the MC learns in fewer epochs in every seed."""
    length = l_star[cached]
    if length is None or length != l_star[base]:
        return None
    mc, gru = runs[cached].get(str(length), {}), runs[base].get(str(length), {})
    seeds = sorted(set(mc) | set(gru))
    if not seeds or set(mc) != set(gru):
        return False
    return all(
        mc[seed]["learned_epoch"] is not None
        and (
            gru[seed]["learned_epoch"] is None
            or mc[seed]["learned_epoch"] < gru[seed]["learned_epoch"]
        )
        for seed in seeds
    )


def evaluate_hypotheses(l_star, runs):
    """H-A to H-C from the learned distance (spec, Hypothesis handling); None when undecidable.

    A hypothesis whose models never learn at any L is undecidable rather than false.
    """
    gru, gru_mc, rnn, rnn_mc = (l_star[m] for m in ("gru", "gru_mc", "rnn", "rnn_mc"))
    h_a = None if gru is None and rnn is None else _l(rnn) < _l(gru)
    tie = _fewer_epochs(runs, "gru_mc", "gru", l_star)
    if gru is None and gru_mc is None:
        h_b = None
    else:
        h_b = _l(gru_mc) > _l(gru) or bool(tie)
    h_c = None if rnn is None and rnn_mc is None else _l(rnn_mc) > _l(rnn)
    replaces = None if h_c is None else bool(h_c) and _l(rnn_mc) >= _l(gru)
    return {
        "H-A_rnn_forgets_before_gru": h_a,
        "H-B_cache_extends_gru": h_b,
        "H-B_tie_rule_fewer_epochs": tie,
        "H-C_cache_extends_rnn": h_c,
        "H-C_cache_replaces_gates": replaces,
    }


def summarize(results_root, output=None, *, experiments=None):
    found = _experiments(results_root, experiments)
    if not found:
        raise ValueError("No probe experiment under the results root")
    lengths = list(found)
    criterion = next(iter(found.values()))[1]["configuration"]["learning_criterion"]
    required = criterion["seeds_required"]
    runs = {model: {} for model in MODELS}
    test_pr_auc, gates = {}, {model: {} for model in MC_MODELS}
    for length, (experiment_root, experiment) in found.items():
        test_pr_auc[length] = _test_pr_auc(experiment_root)
        for record in latest_attempts(experiment_root, experiment).values():
            summary = record.get("selection_summary") or {}
            entry = {
                "run_id": record["run_id"],
                "state": record["state"],
                "learned_epoch": summary.get("learned_epoch"),
                "best_validation_pr_auc": summary.get("best_value"),
            }
            entry["learned"] = entry["learned_epoch"] is not None
            runs[record["model"]].setdefault(str(length), {})[str(record["seed"])] = entry
            if record["model"] in MC_MODELS:
                gate = _gate(experiment_root, record["run_id"])
                if gate is not None:
                    gates[record["model"]].setdefault(str(length), {})[str(record["seed"])] = gate

    def learned_count(model, length):
        return sum(entry["learned"] for entry in runs[model].get(str(length), {}).values())

    l_star = {
        model: max(
            (length for length in lengths if learned_count(model, length) >= required),
            default=None,
        )
        for model in MODELS
    }

    positive = {}
    for cached, base in MC_MODELS.items():
        positive[cached] = {}
        for length in lengths:
            seeds = sorted(runs[cached].get(str(length), {}))
            mc_learned = learned_count(cached, length) >= required
            base_failed = (
                sum(not e["learned"] for e in runs[base].get(str(length), {}).values()) >= required
            )
            scores = test_pr_auc.get(length, {})
            better = [
                scores.get((cached, int(seed))) is not None
                and scores.get((base, int(seed))) is not None
                and scores[(cached, int(seed))] > scores[(base, int(seed))]
                for seed in seeds
            ]
            positive[cached][str(length)] = {
                "mc_learned": mc_learned,
                "base_failed": base_failed,
                "mc_test_pr_auc_higher_in_every_seed": bool(seeds) and all(better),
                "met": mc_learned and base_failed and bool(seeds) and all(better),
            }
    for cached, by_length in gates.items():
        for length, by_seed in by_length.items():
            for seed, gate in by_seed.items():
                gate["learned"] = runs[cached][length][seed]["learned"]
    hypotheses = {**evaluate_hypotheses(l_star, runs), "H-D_gate": gates}
    created = datetime.now(UTC)
    result = _sealed(
        {
            "schema_version": 1,
            "kind": "probe_summary",
            "lengths": lengths,
            "learning_criterion": criterion,
            "runs": runs,
            "l_star": l_star,
            "hypotheses": hypotheses,
            "positive_evidence": positive,
            "test_pr_auc": {
                str(length): {f"{model}:{seed}": value for (model, seed), value in scores.items()}
                for length, scores in test_pr_auc.items()
            },
            "created_at": created.isoformat(),
        },
        "record_hash",
    )
    if output is not None:
        write_json(Path(output), result, overwrite=Path(output).exists())
    return result
