"""The paired comparison of one evaluated stage-2 experiment (FR-912, FR-913).

Reads only the sealed Test reports of the experiment. Per (model, seed): the Test metrics and
slices; per seed: the paired differences cached minus base (`rnn_mc` − `rnn`) of the Test
PR-AUC, the gate-set PR-AUC and the Recall at the threshold. Nothing is re-scored.
"""

from datetime import UTC, datetime
from pathlib import Path

from ids_ctu13_experiment.experiments.protocol import read_protocol
from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    read_json,
    write_json,
)


def _report(run_root):
    pointer = read_json(run_root / "metrics.json")
    report = _read_sealed(run_root / pointer["reference"], "record_hash")
    if report["record_hash"] != pointer["record_hash"]:
        raise RecordError(f"{run_root.name}: the metrics pointer does not match its report")
    return report


def _throughput(benchmark):
    """Mean windows per second over the benchmark passes (None when unavailable)."""
    if not benchmark or not benchmark.get("available"):
        return None
    values = [p["throughput_sequences_per_second"] for p in benchmark["passes"]]
    values = [value for value in values if value is not None]
    return sum(values) / len(values) if values else None


def compare_experiment(root):
    root = Path(root)
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    if experiment["state"] != "evaluated":
        raise RecordError("Only an evaluated experiment is compared")
    protocol = read_protocol(root)
    base, cached = protocol["models"]
    rows = []
    for key in sorted(set(protocol["checkpoints"]) | set(protocol["failed"])):
        if key in protocol["failed"]:
            entry = protocol["failed"][key]
            rows.append({**{k: entry[k] for k in ("run_id", "model", "seed")}, "status": "failed"})
            continue
        entry = protocol["checkpoints"][key]
        report = _report(root / entry["run_id"])
        gate = report["slices"]["gate_set"] or {}
        rows.append(
            {
                "run_id": entry["run_id"],
                "model": entry["model"],
                "seed": entry["seed"],
                "status": "evaluated",
                "best_epoch": entry["best_epoch"],
                "pr_auc": report["ranking"]["pr_auc"],
                "roc_auc": report["ranking"]["roc_auc"],
                "gate_pr_auc": gate.get("pr_auc"),
                "recall": report["metrics"].get("recall"),
                "fpr": report["metrics"].get("fpr"),
                "f1": report["metrics"].get("f1"),
                "recall_cc": report["slices"]["recall_cc"],
                "recall_botnet_non_cc": report["slices"]["recall_botnet_non_cc"],
                "by_scenario_pr_auc": {
                    name: None if value is None else value["pr_auc"]
                    for name, value in report["slices"]["by_scenario"].items()
                },
                "throughput": _throughput(report["benchmark"]),
                "predictions_sha256": report["predictions_ref"]["sha256"],
                "report_hash": report["record_hash"],
            }
        )
    by_key = {(row["model"], row["seed"]): row for row in rows}
    paired = {}
    for seed in experiment["seeds"]:
        a, b = by_key.get((cached, seed)), by_key.get((base, seed))
        if (
            not a
            or not b
            or "evaluated" not in (a["status"], b["status"])
            or a["status"] != b["status"]
        ):
            paired[str(seed)] = None
            continue
        paired[str(seed)] = {
            name: None if a[name] is None or b[name] is None else a[name] - b[name]
            for name in ("pr_auc", "gate_pr_auc", "recall")
        }
    comparison = _sealed(
        {
            "schema_version": 1,
            "experiment_id": experiment["experiment_id"],
            "length": experiment["length"],
            "protocol_hash": protocol["protocol_hash"],
            "models": {"base": base, "cached": cached},
            "per_run": rows,
            "paired_cached_minus_base": paired,
            "created_at": datetime.now(UTC).isoformat(),
        },
        "record_hash",
    )
    write_json(
        root / "comparison" / "comparison.json",
        comparison,
        overwrite=(root / "comparison" / "comparison.json").exists(),
    )
    write_json(
        root / "comparison.json",
        {
            "schema_version": 1,
            "reference": "comparison/comparison.json",
            "record_hash": comparison["record_hash"],
        },
        overwrite=(root / "comparison.json").exists(),
    )
    return comparison
