"""Comparison of the four models of one probe experiment (research.md R-09).

Rows per run (selected or failed), differences paired by seed (MC minus base for both cells,
and GRU minus RNN), and aggregates (mean and sample deviation). No significance test.
"""

import csv
import hashlib
import io
import statistics
from datetime import UTC, datetime
from pathlib import Path

from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    hash_json,
    read_json,
    read_run,
    write_bytes,
    write_json,
)
from ids_probe_experiment.config import MODELS
from ids_probe_experiment.experiments.protocol import read_protocol

PAIRS = {
    "gru_mc_minus_gru": ("gru_mc", "gru"),
    "rnn_mc_minus_rnn": ("rnn_mc", "rnn"),
    "gru_minus_rnn": ("gru", "rnn"),
}
METRICS = (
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


def _mean_and_dispersion(values):
    present = [value for value in values if value is not None]
    if len(present) != len(values) or not present:
        return {"mean": None, "stdev": None, "n": len(present), "reason": "missing_values"}
    return {
        "mean": statistics.fmean(present),
        "stdev": statistics.stdev(present) if len(present) > 1 else None,
        "n": len(present),
        "reason": None,
    }


def _throughput(report):
    values = [
        entry["throughput_sequences_per_second"]
        for entry in report["benchmark"].get("passes") or []
        if entry.get("throughput_sequences_per_second") is not None
    ]
    return sum(values) / len(values) if values else None


def _row(root, entry, protocol):
    record = read_run(Path(root) / entry["run_id"])
    pointer = read_json(Path(root) / entry["run_id"] / "metrics.json")
    report = _read_sealed(Path(root) / entry["run_id"] / pointer["reference"], "record_hash")
    if report["protocol_hash"] != protocol["protocol_hash"]:
        raise RecordError("Evaluation is not bound to the frozen protocol")
    at_validation = report["metrics_at_validation_threshold"]
    return {
        "run_id": record["run_id"],
        "model": record["model"],
        "seed": record["seed"],
        "status": "evaluated",
        "learned_epoch": entry["learned_epoch"],
        "best_epoch": entry["best_epoch"],
        "validation_threshold": report["validation_threshold"],
        "metrics": report["metrics"],
        "extended": {
            "pr_auc": report["ranking"]["pr_auc"],
            "roc_auc": report["ranking"]["roc_auc"],
            "recall_at_validation_threshold": at_validation["recall"],
            "fpr_at_validation_threshold": at_validation["fpr"],
            "precision_at_validation_threshold": at_validation["precision"],
            "f1_at_validation_threshold": at_validation["f1"],
        },
        "confusion_at_validation_threshold": {
            name: at_validation[name] for name in ("tp", "fp", "tn", "fn")
        },
        "throughput": _throughput(report),
        "environment_device": report["environment"]["device"],
        "segment_size": record["effective_configuration"]["model"]["segment_size"],
        "scientifically_valid": report["scientifically_valid"],
    }


def _csv(rows, length):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for row in rows:
        if row["status"] != "evaluated":
            continue
        metrics, extended = row["metrics"], row["extended"]

        def number(value):
            return "" if value is None else repr(value)

        writer.writerow(
            [
                row["model"],
                row["seed"],
                length,
                "" if row["segment_size"] is None else row["segment_size"],
                number(metrics["precision"]),
                number(metrics["recall"]),
                number(metrics["f1"]),
                number(metrics["fpr"]),
                number(row["throughput"]),
                number(extended["pr_auc"]),
                number(extended["roc_auc"]),
                number(row["validation_threshold"]),
                number(extended["recall_at_validation_threshold"]),
                number(extended["fpr_at_validation_threshold"]),
            ]
        )
    return buffer.getvalue().encode("utf-8")


def compare_experiment(root):
    root = Path(root)
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    if experiment["state"] != "evaluated":
        raise RecordError("Compare runs only after the probe Test evaluation")
    protocol = read_protocol(root)
    rows = [_row(root, entry, protocol) for _, entry in sorted(protocol["checkpoints"].items())]
    for _, failure in sorted(protocol["failed"].items()):
        rows.append(
            {
                "run_id": failure["run_id"],
                "model": failure["model"],
                "seed": failure["seed"],
                "status": "failed",
                "reason": failure["reason"],
                "in_progress_epoch": failure["in_progress_epoch"],
                "learned_epoch": None,
            }
        )
    rows.sort(key=lambda row: (MODELS.index(row["model"]), row["seed"]))
    by_key = {(row["model"], row["seed"]): row for row in rows}
    seeds = sorted({row["seed"] for row in rows})
    paired = {}
    for name, (first, second) in PAIRS.items():
        paired[name] = {}
        for seed in seeds:
            a, b = by_key.get((first, seed)), by_key.get((second, seed))
            if a is None or b is None or a["status"] != "evaluated" or b["status"] != "evaluated":
                paired[name][str(seed)] = None
                continue
            paired[name][str(seed)] = {
                metric: a["extended"][metric] - b["extended"][metric] for metric in METRICS
            }
    aggregates = {
        model: {
            metric: _mean_and_dispersion(
                [
                    row["extended"][metric] if row["status"] == "evaluated" else None
                    for row in rows
                    if row["model"] == model
                ]
            )
            for metric in METRICS
        }
        for model in MODELS
    }
    aggregates["paired"] = {
        name: {
            metric: _mean_and_dispersion(
                [None if value is None else value[metric] for value in by_seed.values()]
            )
            for metric in METRICS
        }
        for name, by_seed in paired.items()
    }
    devices = {row["environment_device"] for row in rows if row["status"] == "evaluated"}
    csv_rows = _csv(rows, protocol["length"])
    content = {
        "schema_version": 1,
        "experiment_id": experiment["experiment_id"],
        "experiment_kind": experiment["experiment_kind"],
        "test_kind": protocol["test_kind"],
        "length": protocol["length"],
        "protocol_id": protocol["protocol_id"],
        "protocol_hash": protocol["protocol_hash"],
        "evaluation_id": experiment["evaluation_id"],
        "models": list(MODELS),
        "seeds": seeds,
        "per_run": rows,
        "paired_differences": paired,
        "aggregates": aggregates,
        "cost": {
            "comparable": len(devices) == 1,
            "reason": None if len(devices) == 1 else "runs_on_different_devices",
        },
        "significance": None,
        "significance_reason": "no_prior_statistical_protocol; mean and dispersion alone prove nothing",
        "csv_sha256": hashlib.sha256(csv_rows).hexdigest(),
    }
    comparison_id = "comparison-" + hash_json(content)[:32]
    snapshot = root / "comparisons" / comparison_id
    if (snapshot / "comparison.json").is_file():
        return _read_sealed(snapshot / "comparison.json", "record_hash")
    created = datetime.now(UTC)
    record = _sealed(
        {
            **content,
            "comparison_id": comparison_id,
            "created_at": created.isoformat(),
            "timestamp_ms": int(created.timestamp() * 1000),
        },
        "record_hash",
    )
    write_bytes(snapshot / "comparison.csv", csv_rows)
    write_json(snapshot / "comparison.json", record)
    write_json(
        root / "comparison.json",
        {
            "schema_version": 1,
            "comparison_id": comparison_id,
            "protocol_id": protocol["protocol_id"],
            "reference": f"comparisons/{comparison_id}/comparison.json",
            "record_hash": record["record_hash"],
        },
        overwrite=(root / "comparison.json").exists(),
    )
    return record
