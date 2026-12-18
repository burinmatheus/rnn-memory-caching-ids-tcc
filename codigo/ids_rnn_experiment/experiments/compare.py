# Copied from src/ids_experiment/experiments/compare.py at bcce942 (feature 006, option B).
# Source sha256: 3f7c916822668be3d5770ee30154c0698aa4817d45f4db1e3d71de4e2f24bf08
# Changes: listed in src/ids_rnn_experiment/COPIES.json; nothing else differs.
"""Paired comparison over one complete, valid evaluation invocation of a frozen protocol.

Comparison never re-reads Test, never retrains, and never fills a missing pair from another
attempt: it selects the latest evaluation_id that covers *every* planned (model, seed) with a
scientifically valid result, and refuses otherwise. Identity is content-derived, so replaying
`compare` on unchanged records reproduces the same comparison_id and reuses its immutable
snapshot instead of rewriting it. Missing or undefined values stay visible as null with a
reason; no statistical significance is ever claimed from mean and dispersion alone.
"""

import csv
import hashlib
import io
import math
from datetime import UTC, datetime
from pathlib import Path

from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.environment import collect_environment
from ids_experiment.experiments.protocol import read_frozen_protocol
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    hash_json,
    read_json,
    read_jsonl,
    read_run,
    write_bytes,
    write_json,
)

METRICS = ("accuracy", "precision", "recall", "f1", "fpr")
RANKING = ("pr_auc", "roc_auc")
# Threshold-free scores and the Validation-chosen operating point (feature 003) are reported
# beside the fixed reference threshold; a record without them (older evaluations) keeps
# null values with a reason instead of being refused.
EXTENDED = (
    "pr_auc",
    "roc_auc",
    "recall_at_validation_threshold",
    "fpr_at_validation_threshold",
    "precision_at_validation_threshold",
    "f1_at_validation_threshold",
)
CSV_COLUMNS = (
    "model",
    "seed",
    "sequence_length",
    "segment_size",
    "precision",
    "recall",
    "f1",
    "fpr",
    "throughput_sequences_per_second",
    "pr_auc",
    "roc_auc",
    "validation_threshold",
    "recall_at_validation_threshold",
    "fpr_at_validation_threshold",
)

# Excluded from the shared fingerprint on purpose; every exclusion is declared in the record.
DECLARED_DIFFERENCES = {
    "model_name": "the compared architecture itself",
    "seed": "aggregated across the planned seeds; pairing still requires an identical seed",
    "segment_size": "Memory Caching only; not applicable to the baseline",
    "gate_size": "Memory Caching only; not applicable to the baseline",
    "mc_architecture_version": "Memory Caching only; not applicable to the baseline",
    "runtime": "local paths and device selection, not a scientific control",
    "tracking": "delivery transport, never a scientific control",
    "source.root/inventory/temporal_evidence": "local paths to identical, hashed bytes",
}


class ComparisonError(ExperimentError):
    def __init__(self, message, exit_code=ExitCode.ARTIFACT):
        super().__init__("INCOMPLETE_COMPARISON", message, exit_code)


def _mean_and_dispersion(values):
    """Sample mean and ddof=1 standard deviation; both null (with reason) when undefined."""
    present = [value for value in values if value is not None]
    if not present:
        return {"mean": None, "stdev": None, "n": 0, "reason": "no_defined_values"}
    mean = sum(present) / len(present)
    if len(present) < 2:
        return {
            "mean": mean,
            "stdev": None,
            "n": len(present),
            "reason": "sample_dispersion_requires_at_least_two_values",
        }
    variance = sum((value - mean) ** 2 for value in present) / (len(present) - 1)
    return {"mean": mean, "stdev": math.sqrt(variance), "n": len(present), "reason": None}


def _evaluations_by_invocation(root, protocol):
    """Map evaluation_id -> {(model, seed): evaluation}, reading only persisted records."""
    invocations = {}
    for entry in protocol["checkpoints"].values():
        run_root = root / entry["run_id"]
        for path in sorted((run_root / "evaluations").glob("*/metrics.json")):
            evaluation = _read_sealed(path, "record_hash")
            if (
                evaluation["protocol_id"] != protocol["protocol_id"]
                or evaluation["protocol_hash"] != protocol["protocol_hash"]
                or evaluation["run_id"] != entry["run_id"]
            ):
                continue
            invocations.setdefault(evaluation["evaluation_id"], {})[
                (entry["model"], entry["seed"])
            ] = evaluation
    return invocations


def _select_complete_invocation(invocations, expected_pairs):
    """Latest invocation covering every planned pair with a scientifically valid result."""
    complete = {
        evaluation_id: found
        for evaluation_id, found in invocations.items()
        if set(found) == expected_pairs
        and all(evaluation["scientifically_valid"] for evaluation in found.values())
    }
    if not complete:
        missing = {
            evaluation_id: sorted(f"{model}:{seed}" for model, seed in expected_pairs - set(found))
            for evaluation_id, found in invocations.items()
        }
        raise ComparisonError(
            "No evaluation invocation covers every planned model/seed with a valid result; "
            f"incomplete attempts: {missing or 'none found'}"
        )
    evaluation_id = max(
        complete,
        key=lambda identity: max(
            evaluation["timestamp_ms"] for evaluation in complete[identity].values()
        ),
    )
    return evaluation_id, complete[evaluation_id]


def _check_compatibility(root, protocol, selected):
    """Field-by-field controls across the pair; any divergence refuses the comparison."""
    records = {pair: read_run(root / evaluation["run_id"]) for pair, evaluation in selected.items()}
    for name, values in (
        ("comparison_fingerprint", {r["comparison_fingerprint"] for r in records.values()}),
        ("preparation_hash", {r["preparation_hash"] for r in records.values()}),
        ("feature_names", {tuple(r["feature_names"]) for r in records.values()}),
        ("experiment_kind", {r["experiment_kind"] for r in records.values()}),
        ("configuration_hash", {r["configuration_hash"] for r in records.values()}),
        (
            "sequence_hashes",
            {
                (r["sequence_hashes"]["train"], r["sequence_hashes"]["validation"])
                for r in records.values()
            },
        ),
        ("threshold", {evaluation["threshold"] for evaluation in selected.values()}),
        (
            "sequence_length",
            {r["effective_configuration"]["sequence"]["length"] for r in records.values()},
        ),
        ("loss", {r["effective_configuration"]["training"]["loss"] for r in records.values()}),
    ):
        if len(values) != 1:
            raise ComparisonError(f"Runs disagree on the shared control {name!r}: {sorted(values)}")
    # Distinct lineages: a resumed or re-evaluated run must never count as an extra seed.
    lineages = [record["logical_run_id"] for record in records.values()]
    if len(set(lineages)) != len(lineages):
        raise ComparisonError("Two compared rows share one logical run; seeds cannot be duplicated")
    for pair, evaluation in selected.items():
        pinned = protocol["checkpoints"][f"{pair[0]}:{pair[1]}"]
        if evaluation["checkpoint_hash"] != pinned["checkpoint_sha256"]:
            raise ComparisonError(f"Evaluation for {pair} did not use the frozen checkpoint")
    return records


def _cost_comparability(selected):
    benchmarks = [evaluation["benchmark"] for evaluation in selected.values()]
    if not all(benchmark.get("available") for benchmark in benchmarks):
        return False, "benchmark_unavailable_for_at_least_one_run"
    contexts = {
        (
            benchmark["tracking_context"]["mode"],
            benchmark["tracking_context"]["service_state_before"],
            benchmark["tracking_context"]["service_state_after"],
        )
        for benchmark in benchmarks
    }
    if len(contexts) != 1:
        return False, "divergent_tracking_context_across_the_pair"
    devices = {evaluation["environment"]["device"] for evaluation in selected.values()}
    if len(devices) != 1:
        return False, "cost_requires_one_device_for_the_whole_pair"
    return True, None


def _throughput(evaluation, comparable):
    if not comparable:
        return None
    passes = evaluation["benchmark"].get("passes") or []
    values = [
        entry["throughput_sequences_per_second"]
        for entry in passes
        if entry.get("throughput_sequences_per_second") is not None
    ]
    return sum(values) / len(values) if values else None


def _extended(evaluation):
    """Per-run threshold-free scores and Validation-threshold metrics, null when absent."""
    ranking = evaluation.get("ranking") or {}
    at_validation = evaluation.get("metrics_at_validation_threshold") or {}
    values = {
        "pr_auc": ranking.get("pr_auc"),
        "roc_auc": ranking.get("roc_auc"),
        "recall_at_validation_threshold": at_validation.get("recall"),
        "fpr_at_validation_threshold": at_validation.get("fpr"),
        "precision_at_validation_threshold": at_validation.get("precision"),
        "f1_at_validation_threshold": at_validation.get("f1"),
    }
    reasons = {
        name: (
            "not_recorded_by_this_evaluation"
            if not (ranking if name in RANKING else at_validation)
            else (ranking if name in RANKING else at_validation)
            .get("unavailable_reasons", {})
            .get(name.replace("_at_validation_threshold", ""), "undefined")
        )
        for name, value in values.items()
        if value is None
    }
    return values, reasons, evaluation.get("validation_threshold")


def _family_recall(evaluation):
    diagnostics = evaluation.get("diagnostics") or {}
    if not diagnostics.get("available"):
        return None
    chosen = diagnostics["by_threshold"].get("validation") or diagnostics["by_threshold"].get(
        "reference"
    )
    if chosen is None:
        return None
    return {
        family: entry["recall"]
        for family, entry in chosen["recall_by_family"].items()
        if entry["recall"] is not None
    }


def _family_group_recall(evaluation):
    """Recall per pre-registered family group (feature 004), from the same diagnostics."""
    diagnostics = evaluation.get("diagnostics") or {}
    if not diagnostics.get("available"):
        return None
    chosen = diagnostics["by_threshold"].get("validation") or diagnostics["by_threshold"].get(
        "reference"
    )
    if chosen is None or "recall_by_family_group" not in chosen:
        return None
    return {
        group: entry["recall"]
        for group, entry in chosen["recall_by_family_group"].items()
        if entry["recall"] is not None
    }


def _attempted_diagnostics(evaluation):
    """Recall excluding `Attempted` and the `Attempted` fraction, per family (feature 005).

    `None` with a reason when the schema of this preparation never wrote `attempted.npy`
    (feature 004/2017 evaluations); the two are always present or absent together.
    """
    diagnostics = evaluation.get("diagnostics") or {}
    if not diagnostics.get("available"):
        return None, None, "diagnostics_not_available_for_this_evaluation"
    chosen = diagnostics["by_threshold"].get("validation") or diagnostics["by_threshold"].get(
        "reference"
    )
    if chosen is None:
        return None, None, "diagnostics_not_available_for_this_evaluation"
    if not diagnostics.get("attempted_available"):
        return None, None, "attempted_not_available_for_this_schema"
    excluding_attempted = {
        family: entry["recall"]
        for family, entry in chosen["recall_by_family_excluding_attempted"].items()
        if entry["recall"] is not None
    }
    attempted_fraction = dict(chosen["attempted_fraction_by_family"])
    return excluding_attempted, attempted_fraction, None


def _number(value):
    return "" if value is None else repr(value)


def _csv_bytes(rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for row in rows:
        writer.writerow(
            [
                row["model"],
                row["seed"],
                row["sequence_length"],
                "" if row["segment_size"] is None else row["segment_size"],
                *[_number(row["metrics"][name]) for name in ("precision", "recall", "f1", "fpr")],
                _number(row["throughput"]),
                _number(row["extended"]["pr_auc"]),
                _number(row["extended"]["roc_auc"]),
                _number(row["validation_threshold"]),
                _number(row["extended"]["recall_at_validation_threshold"]),
                _number(row["extended"]["fpr_at_validation_threshold"]),
            ]
        )
    return buffer.getvalue().encode("utf-8")


def compare_experiment(root):
    root = Path(root)
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    protocol = read_frozen_protocol(root)
    if protocol["experiment_id"] != experiment["experiment_id"]:
        raise ComparisonError("Frozen protocol does not belong to this experiment")
    expected_pairs = {(entry["model"], entry["seed"]) for entry in protocol["checkpoints"].values()}
    invocations = _evaluations_by_invocation(root, protocol)
    evaluation_id, selected = _select_complete_invocation(invocations, expected_pairs)
    records = _check_compatibility(root, protocol, selected)
    cost_comparable, cost_reason = _cost_comparability(selected)

    rows = []
    for (model, seed), evaluation in sorted(selected.items(), key=lambda item: item[0]):
        configuration = records[(model, seed)]["effective_configuration"]
        extended, extended_reasons, validation_threshold = _extended(evaluation)
        excluding_attempted, attempted_fraction, attempted_reason = _attempted_diagnostics(
            evaluation
        )
        rows.append(
            {
                "model": model,
                "seed": seed,
                "run_id": evaluation["run_id"],
                "logical_run_id": records[(model, seed)]["logical_run_id"],
                "checkpoint_hash": evaluation["checkpoint_hash"],
                "sequence_length": configuration["sequence"]["length"],
                "segment_size": configuration["model"]["segment_size"],
                "metrics": {name: evaluation["metrics"][name] for name in METRICS},
                "metric_unavailable_reasons": evaluation["metrics"]["unavailable_reasons"],
                "validation_threshold": validation_threshold,
                "extended": extended,
                "extended_unavailable_reasons": extended_reasons,
                "recall_by_family": _family_recall(evaluation),
                "recall_by_family_group": _family_group_recall(evaluation),
                "recall_by_family_excluding_attempted": excluding_attempted,
                "attempted_fraction_by_family": attempted_fraction,
                "attempted_unavailable_reason": attempted_reason,
                "sequence_key": (evaluation.get("sequence") or {}).get("key", "global"),
                "sequence_history": (evaluation.get("sequence") or {}).get("history", "block"),
                "coverage": evaluation.get("coverage"),
                "support_attack": evaluation["metrics"]["support_attack"],
                "support_normal": evaluation["metrics"]["support_normal"],
                "num_sequences": evaluation["metrics"]["num_sequences"],
                "throughput": _throughput(evaluation, cost_comparable),
                "environment_device": evaluation["environment"]["device"],
            }
        )

    seeds = sorted({row["seed"] for row in rows})
    paired = {}

    def _difference(adapted, baseline):
        return None if baseline is None or adapted is None else adapted - baseline

    for seed in seeds:
        baseline = next(r for r in rows if r["model"] == "rnn" and r["seed"] == seed)
        adapted = next(r for r in rows if r["model"] == "rnn_mc" and r["seed"] == seed)
        paired[str(seed)] = {
            name: _difference(adapted["metrics"][name], baseline["metrics"][name])
            for name in METRICS
        }
        paired[str(seed)].update(
            {
                name: _difference(adapted["extended"][name], baseline["extended"][name])
                for name in EXTENDED
            }
        )
        paired[str(seed)]["throughput_sequences_per_second"] = _difference(
            adapted["throughput"], baseline["throughput"]
        )
    aggregates = {
        model: {
            **{
                name: _mean_and_dispersion(
                    [row["metrics"][name] for row in rows if row["model"] == model]
                )
                for name in METRICS
            },
            **{
                name: _mean_and_dispersion(
                    [row["extended"][name] for row in rows if row["model"] == model]
                )
                for name in EXTENDED
            },
        }
        for model in ("rnn", "rnn_mc")
    }
    aggregates["difference_mc_minus_rnn"] = {
        name: _mean_and_dispersion([paired[str(seed)][name] for seed in seeds])
        for name in METRICS + EXTENDED
    }
    families = sorted({family for row in rows for family in (row["recall_by_family"] or {})})
    aggregates["recall_by_family"] = {
        model: {
            family: _mean_and_dispersion(
                [
                    (row["recall_by_family"] or {}).get(family)
                    for row in rows
                    if row["model"] == model
                ]
            )
            for family in families
        }
        for model in ("rnn", "rnn_mc")
    }

    groups = sorted({group for row in rows for group in (row["recall_by_family_group"] or {})})
    aggregates["recall_by_family_group"] = {
        model: {
            group: _mean_and_dispersion(
                [
                    (row["recall_by_family_group"] or {}).get(group)
                    for row in rows
                    if row["model"] == model
                ]
            )
            for group in groups
        }
        for model in ("rnn", "rnn_mc")
    }
    families_excluding_attempted = sorted(
        {family for row in rows for family in (row["recall_by_family_excluding_attempted"] or {})}
    )
    aggregates["recall_by_family_excluding_attempted"] = {
        model: {
            family: _mean_and_dispersion(
                [
                    (row["recall_by_family_excluding_attempted"] or {}).get(family)
                    for row in rows
                    if row["model"] == model
                ]
            )
            for family in families_excluding_attempted
        }
        for model in ("rnn", "rnn_mc")
    }
    attempted_fraction_families = sorted(
        {family for row in rows for family in (row["attempted_fraction_by_family"] or {})}
    )
    aggregates["attempted_fraction_by_family"] = {
        model: {
            family: _mean_and_dispersion(
                [
                    (row["attempted_fraction_by_family"] or {}).get(family)
                    for row in rows
                    if row["model"] == model
                ]
            )
            for family in attempted_fraction_families
        }
        for model in ("rnn", "rnn_mc")
    }
    aggregates["coverage"] = {
        model: next(
            (row["coverage"] for row in rows if row["model"] == model and row["coverage"]), None
        )
        for model in ("rnn", "rnn_mc")
    }

    csv_rows = _csv_bytes(rows)
    content = {
        "schema_version": 1,
        "experiment_id": experiment["experiment_id"],
        "experiment_kind": experiment["experiment_kind"],
        "evaluation_id": evaluation_id,
        "protocol_id": protocol["protocol_id"],
        "protocol_hash": protocol["protocol_hash"],
        "preparation_hash": protocol["preparation_hash"],
        "threshold": protocol["threshold"],
        "models": sorted({row["model"] for row in rows}),
        "seeds": seeds,
        "n_seeds": len(seeds),
        "run_ids": sorted(row["run_id"] for row in rows),
        "declared_differences": DECLARED_DIFFERENCES,
        "per_run": rows,
        "paired_differences_mc_minus_rnn": paired,
        "aggregates": aggregates,
        "cost": {"comparable": cost_comparable, "reason": cost_reason},
        "significance": None,
        "significance_reason": "no_prior_statistical_protocol; mean and dispersion alone prove nothing",
        "csv_sha256": hashlib.sha256(csv_rows).hexdigest(),
    }
    comparison_id = "comparison-" + hash_json(content)[:32]
    snapshot = root / "comparisons" / comparison_id
    if (snapshot / "comparison.json").is_file():
        # Replay of unchanged records: identity and immutable snapshot are both preserved.
        existing = _read_sealed(snapshot / "comparison.json", "record_hash")
        _publish_summary(root, existing, (snapshot / "comparison.csv").read_bytes())
        return existing
    created_at = datetime.now(UTC)
    record = _sealed(
        {
            **content,
            "comparison_id": comparison_id,
            "environment": collect_environment(
                device=rows[0]["environment_device"], tracking_mode="disabled"
            ),
            "created_at": created_at.isoformat(),
            "timestamp_ms": int(created_at.timestamp() * 1000),
        },
        "record_hash",
    )
    write_bytes(snapshot / "comparison.csv", csv_rows)
    write_json(snapshot / "comparison.json", record)
    _publish_summary(root, record, csv_rows)
    return record


def _publish_summary(root, record, csv_rows):
    """The root pair is a pointer to the latest valid comparison; snapshots stay immutable."""
    root = Path(root)
    write_bytes(root / "comparison.csv", csv_rows, overwrite=(root / "comparison.csv").exists())
    write_json(
        root / "comparison.json",
        {
            "schema_version": 1,
            "comparison_id": record["comparison_id"],
            "evaluation_id": record["evaluation_id"],
            "protocol_id": record["protocol_id"],
            "reference": f"comparisons/{record['comparison_id']}/comparison.json",
            "record_hash": record["record_hash"],
        },
        overwrite=(root / "comparison.json").exists(),
    )


def read_comparison(root, comparison_id):
    return _read_sealed(
        Path(root) / "comparisons" / comparison_id / "comparison.json", "record_hash"
    )


def latest_comparison(root):
    summary = read_json(Path(root) / "comparison.json")
    return read_comparison(root, summary["comparison_id"])


# --- Validation-only comparison (feature 004, US-024) --------------------------------------

VALIDATION_METRICS = ("precision", "recall", "f1", "fpr", "pr_auc", "roc_auc")


def _lineage_history(root, record):
    """Epoch -> history entry across a resumed lineage (a resumed attempt starts mid-way)."""
    entries, current = {}, record
    while current is not None:
        path = Path(root) / current["run_id"] / "history.jsonl"
        for entry in read_jsonl(path) if path.exists() else []:
            entries.setdefault(entry["epoch"], entry)
        parent = current.get("parent_run_id")
        current = read_run(Path(root) / parent) if parent else None
    return entries


def compare_validation(root):
    """Aggregate the best-epoch Validation metrics of the selected pair, without Test.

    Reads only `run.json#selection_summary` and the matching `history.jsonl` entry of each
    selected run: no frozen protocol, no checkpoint, no Test byte. This is the *only*
    comparison available to the identity-shortcut ablation (`sequence.key = source_host`),
    whose record is labelled as such and never enters the pre-registered differences.
    """
    from ids_experiment.experiments.protocol import _selected_runs
    from ids_rnn_experiment.config import sequence_options

    root = Path(root)
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    # A run keeps its selection summary after evaluation; Validation metrics are readable
    # before and after Test is opened, so `completed` runs qualify as well.
    selected = _selected_runs(experiment, root, states=("selected", "completed"))
    keys = {
        sequence_options(r["effective_configuration"]["sequence"])["key"] for r in selected.values()
    }
    histories = {
        sequence_options(r["effective_configuration"]["sequence"])["history"]
        for r in selected.values()
    }
    if len(keys) != 1 or len(histories) != 1:
        raise ComparisonError("Selected runs disagree on the sequence construction")
    key = keys.pop()
    rows = []
    for (model, seed), record in sorted(selected.items()):
        summary = record["selection_summary"]
        history = _lineage_history(root, record)
        if summary["best_epoch"] not in history:
            raise ComparisonError(
                f"{record['run_id']}: best epoch {summary['best_epoch']} is missing from the "
                "Validation history of its lineage"
            )
        best = history[summary["best_epoch"]]
        validation = best["validation"]
        rows.append(
            {
                "model": model,
                "seed": seed,
                "run_id": record["run_id"],
                "logical_run_id": record["logical_run_id"],
                "best_epoch": summary["best_epoch"],
                "selection_metric": summary["metric"],
                "validation_threshold": summary["validation_threshold"],
                "threshold_of_counts": 0.5,
                **{name: validation.get(name) for name in VALIDATION_METRICS},
                "f1_at_validation_threshold": validation.get("f1_at_optimal_threshold"),
                "class_weight": best.get("class_weight"),
                "num_sequences": validation.get("num_sequences"),
            }
        )
    seeds = sorted({row["seed"] for row in rows})
    paired = {}
    for seed in seeds:
        baseline = next(r for r in rows if r["model"] == "rnn" and r["seed"] == seed)
        adapted = next(r for r in rows if r["model"] == "rnn_mc" and r["seed"] == seed)
        paired[str(seed)] = {
            name: (
                None
                if baseline[name] is None or adapted[name] is None
                else adapted[name] - baseline[name]
            )
            for name in VALIDATION_METRICS
        }
    aggregates = {
        model: {
            name: _mean_and_dispersion([row[name] for row in rows if row["model"] == model])
            for name in VALIDATION_METRICS
        }
        for model in ("rnn", "rnn_mc")
    }
    aggregates["difference_mc_minus_rnn"] = {
        name: _mean_and_dispersion([paired[str(seed)][name] for seed in seeds])
        for name in VALIDATION_METRICS
    }
    ablation = key == "source_host"
    record = {
        "schema_version": 1,
        "experiment_id": experiment["experiment_id"],
        "experiment_kind": experiment["experiment_kind"],
        "partition": "validation",
        "ablation": ablation,
        "label": "identity_shortcut_ablation" if ablation else "validation_only",
        "key": key,
        "history": histories.pop(),
        "seeds": seeds,
        "n_seeds": len(seeds),
        "per_run": rows,
        "paired_differences_mc_minus_rnn": paired,
        "aggregates": aggregates,
        "significance": None,
        "significance_reason": "no_prior_statistical_protocol; mean and dispersion alone prove nothing",
        "reads": ["run.json#selection_summary", "history.jsonl[best_epoch].validation"],
        "never_reads": ["frozen-protocol.json", "test/*", "checkpoints"],
    }
    sealed = _sealed(record, "record_hash")
    path = root / "validation-comparison.json"
    write_json(path, sealed, overwrite=path.exists())
    return sealed
