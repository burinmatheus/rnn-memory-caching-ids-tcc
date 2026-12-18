"""Comparison between two sequence constructions over the common set of Test targets.

Feature 004 (FR-307, MR-306, MR-307). Two experiments on the *same* preparation with
different `sequence.key` cover different Test targets (a destination with fewer than L
previous flows yields no window). The primary difference is computed on the intersection
of their targets by `flow_id`, from the logits each evaluation persisted
(`predictions.npy`), so Test is never re-evaluated. Reading Test labels again is a logged
access (`require_test_opened`) in *each* experiment, and the Train sets of the two
constructions are reported beside the differences as a declared confound.
"""

import csv
import hashlib
import io
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from ids_experiment.config import sequence_options
from ids_experiment.data.sequences import TestInputs, TrainingInputs
from ids_experiment.evaluation.metrics import from_logits, ranking_metrics
from ids_experiment.experiments.compare import (
    ComparisonError,
    _mean_and_dispersion,
    latest_comparison,
)
from ids_experiment.experiments.environment import collect_environment
from ids_experiment.experiments.protocol import (
    TestAccessError,
    read_frozen_protocol,
    require_test_opened,
)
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

THRESHOLD_METRICS = ("precision", "recall", "f1", "fpr")
RANKING = ("pr_auc", "roc_auc")
DIFFERENCE_METRICS = (
    *RANKING,
    *THRESHOLD_METRICS,
    *[f"{name}_at_validation_threshold" for name in THRESHOLD_METRICS],
)
CSV_COLUMNS = (
    "model",
    "seed",
    "key_a",
    "key_b",
    "common_targets",
    "pr_auc_a",
    "pr_auc_b",
    "pr_auc_b_minus_a",
    "recall_at_validation_threshold_a",
    "recall_at_validation_threshold_b",
    "recall_at_validation_threshold_b_minus_a",
    "fpr_at_validation_threshold_a",
    "fpr_at_validation_threshold_b",
    "fpr_at_validation_threshold_b_minus_a",
)


def _construction(protocol):
    sequence = protocol.get("sequence") or {}
    return {
        **sequence_options(sequence),
        "length": sequence.get("length"),
        "stride": sequence.get("stride"),
        "train_stride": sequence.get("train_stride"),
    }


def _side(results_root, experiment_id):
    root = Path(results_root) / experiment_id
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    if experiment["state"] not in ("test_opened", "evaluated"):
        raise TestAccessError(
            f"{experiment_id}: Test has not been opened by an authorized evaluation "
            f"(state {experiment['state']!r}); nothing can be compared on Test"
        )
    if not (root / "comparison.json").is_file():
        raise ComparisonError(f"{experiment_id}: run `compare` first (no valid comparison)")
    protocol = read_frozen_protocol(root)
    comparison = latest_comparison(root)
    if comparison["protocol_id"] != protocol["protocol_id"]:
        raise ComparisonError(f"{experiment_id}: comparison and frozen protocol disagree")
    construction = _construction(protocol)
    if construction["length"] is None:
        config = read_run(root / next(iter(protocol["checkpoints"].values()))["run_id"])[
            "effective_configuration"
        ]["sequence"]
        construction.update({name: config[name] for name in ("length", "stride", "train_stride")})
    return {
        "id": experiment_id,
        "root": root,
        "experiment": experiment,
        "protocol": protocol,
        "comparison": comparison,
        "construction": construction,
    }


def _check_controls(a, b):
    for name, left, right in (
        ("preparation_hash", a["protocol"]["preparation_hash"], b["protocol"]["preparation_hash"]),
        ("seeds", a["comparison"]["seeds"], b["comparison"]["seeds"]),
        ("feature_names", a["protocol"]["feature_names"], b["protocol"]["feature_names"]),
        ("length", a["construction"]["length"], b["construction"]["length"]),
        ("history", a["construction"]["history"], b["construction"]["history"]),
        ("threshold", a["protocol"]["threshold"], b["protocol"]["threshold"]),
        ("experiment_kind", a["experiment"]["experiment_kind"], b["experiment"]["experiment_kind"]),
    ):
        if left != right:
            raise ComparisonError(
                f"Constructions disagree on the shared control {name!r}: {left!r} != {right!r}"
            )
    if a["construction"]["key"] == b["construction"]["key"]:
        raise ComparisonError(
            "compare-constructions requires two different sequence keys "
            f"(both are {a['construction']['key']!r}); use `compare` inside one experiment"
        )
    if a["construction"]["history"] != "file":
        raise ComparisonError("Constructions are only comparable with sequence.history = file")


def _test_index(side):
    construction = side["construction"]
    inputs = TestInputs.load(
        side["protocol"]["preparation_ref"],
        length=construction["length"],
        stride=construction["stride"],
        key=construction["key"],
        history=construction["history"],
    )
    dataset = inputs.test
    positions = np.asarray(dataset.index.partition_positions())
    return {
        "index": dataset.index,
        "flow_ids": np.asarray(dataset.index.flow_ids)[positions],
        "labels": np.asarray(dataset.labels)[positions].astype(np.int8),
        "coverage": dataset.index.to_dict()["coverage"],
    }


def _predictions(side, run):
    directory = side["root"] / run["run_id"] / "evaluations" / side["comparison"]["evaluation_id"]
    descriptor = read_json(directory / "predictions.json")
    payload = (directory / "predictions.npy").read_bytes()
    if hashlib.sha256(payload).hexdigest() != descriptor["predictions_sha256"]:
        raise ComparisonError(f"{run['run_id']}: predictions.npy differs from its descriptor")
    logits = np.load(io.BytesIO(payload), allow_pickle=False)
    if len(logits) != descriptor["num_sequences"]:
        raise ComparisonError(f"{run['run_id']}: predictions length differs from its descriptor")
    return logits.astype(np.float64), descriptor


def _metrics(logits, labels, *, threshold, validation_threshold):
    reference = from_logits(logits, labels, threshold=threshold).metrics()
    ranking = ranking_metrics(logits, labels)
    result = {
        "num_sequences": int(len(labels)),
        "support_attack": reference["support_attack"],
        "support_normal": reference["support_normal"],
        **{name: reference[name] for name in THRESHOLD_METRICS},
        **{name: ranking[name] for name in RANKING},
        "validation_threshold": validation_threshold,
    }
    at_validation = (
        from_logits(logits, labels, threshold=validation_threshold).metrics()
        if validation_threshold is not None
        else None
    )
    for name in THRESHOLD_METRICS:
        result[f"{name}_at_validation_threshold"] = (
            None if at_validation is None else at_validation[name]
        )
    return result


def _train_set(side):
    """Windows, positives, negatives and class weight of Train: the declared confound."""
    construction = side["construction"]
    run_id = next(iter(side["protocol"]["checkpoints"].values()))["run_id"]
    inputs = TrainingInputs.load(
        side["protocol"]["preparation_ref"],
        length=construction["length"],
        stride=construction["stride"],
        train_stride=construction["train_stride"],
        key=construction["key"],
        history=construction["history"],
    )
    counts = inputs.train.target_counts()
    history = read_jsonl(side["root"] / run_id / "history.jsonl")
    train_index = read_json(side["root"] / run_id / "sequence-train.json")
    return {
        "key": construction["key"],
        "num_sequences": len(inputs.train),
        "positive": counts["positive"],
        "negative": counts["negative"],
        "class_weight": history[0].get("class_weight") if history else None,
        "train_stride": construction["train_stride"],
        "coverage": train_index.get("coverage"),
        "validation_coverage": read_json(side["root"] / run_id / "sequence-validation.json").get(
            "coverage"
        ),
    }


def _difference(left, right):
    return None if left is None or right is None else right - left


def _csv_bytes(rows, keys):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for row in rows:
        common_a, common_b = row["common"]["A"], row["common"]["B"]
        values = [row["model"], row["seed"], keys["A"], keys["B"], common_a["num_sequences"]]
        for name in ("pr_auc", "recall_at_validation_threshold", "fpr_at_validation_threshold"):
            values.extend([common_a[name], common_b[name], row["differences_b_minus_a"][name]])
        writer.writerow(
            ["" if v is None else repr(v) if isinstance(v, float) else v for v in values]
        )
    return buffer.getvalue().encode("utf-8")


def compare_constructions(results_root, experiment_a, experiment_b):
    results_root = Path(results_root)
    if experiment_a == experiment_b:
        raise ComparisonError("compare-constructions needs two different experiments")
    a, b = _side(results_root, experiment_a), _side(results_root, experiment_b)
    _check_controls(a, b)
    # MR-307: the re-read of Test labels is logged in *each* experiment before any read.
    access = {
        "A": require_test_opened(a["root"], purpose=f"compare-constructions:{experiment_b}")[
            "event"
        ],
        "B": require_test_opened(b["root"], purpose=f"compare-constructions:{experiment_a}")[
            "event"
        ],
    }
    tests = {"A": _test_index(a), "B": _test_index(b)}
    common_ids, in_a, in_b = np.intersect1d(
        tests["A"]["flow_ids"], tests["B"]["flow_ids"], assume_unique=True, return_indices=True
    )
    if len(common_ids) == 0:
        raise ComparisonError("The two constructions share no Test target")
    if not np.array_equal(tests["A"]["labels"][in_a], tests["B"]["labels"][in_b]):
        raise ComparisonError("Common targets carry different labels across constructions")
    common_labels = tests["A"]["labels"][in_a]
    threshold = a["protocol"]["threshold"]

    rows = []
    for row_a in sorted(a["comparison"]["per_run"], key=lambda r: (r["model"], r["seed"])):
        model, seed = row_a["model"], row_a["seed"]
        row_b = next(
            r for r in b["comparison"]["per_run"] if r["model"] == model and r["seed"] == seed
        )
        entry = {"model": model, "seed": seed, "run_ids": {}, "own": {}, "common": {}}
        for label, side, run, selector in (("A", a, row_a, in_a), ("B", b, row_b, in_b)):
            logits, descriptor = _predictions(side, run)
            if descriptor["sequence_index_hash"] != tests[label]["index"].index_hash:
                raise ComparisonError(
                    f"{run['run_id']}: persisted predictions do not match the reconstructed "
                    "Test index of the preparation"
                )
            validation_threshold = side["protocol"]["checkpoints"][f"{model}:{seed}"][
                "validation_threshold"
            ]
            entry["run_ids"][label] = run["run_id"]
            entry["own"][label] = _metrics(
                logits,
                tests[label]["labels"],
                threshold=threshold,
                validation_threshold=validation_threshold,
            )
            entry["common"][label] = _metrics(
                logits[selector],
                common_labels,
                threshold=threshold,
                validation_threshold=validation_threshold,
            )
        entry["differences_b_minus_a"] = {
            name: _difference(entry["common"]["A"][name], entry["common"]["B"][name])
            for name in DIFFERENCE_METRICS
        }
        rows.append(entry)

    models = sorted({row["model"] for row in rows})
    differences = {
        model: {
            name: _mean_and_dispersion(
                [row["differences_b_minus_a"][name] for row in rows if row["model"] == model]
            )
            for name in DIFFERENCE_METRICS
        }
        for model in models
    }
    keys = {"A": a["construction"]["key"], "B": b["construction"]["key"]}
    coverage = {}
    for label, side in (("A", a), ("B", b)):
        coverage[label] = {
            "key": side["construction"]["key"],
            "train": (side["protocol"].get("coverage") or {}).get("train"),
            "validation": (side["protocol"].get("coverage") or {}).get("validation"),
            "test": tests[label]["coverage"],
        }
    csv_rows = _csv_bytes(rows, keys)
    content = {
        "schema_version": 1,
        "kind": "construction_comparison",
        "experiment_id": experiment_a,  # the experiment whose directory holds the record
        "experiments": {"A": experiment_a, "B": experiment_b},
        "keys": keys,
        "history": a["construction"]["history"],
        "length": a["construction"]["length"],
        "experiment_kind": a["experiment"]["experiment_kind"],
        "protocol_id": a["protocol"]["protocol_id"],
        "protocol_hash": a["protocol"]["protocol_hash"],
        "protocol_ids": {"A": a["protocol"]["protocol_id"], "B": b["protocol"]["protocol_id"]},
        "comparison_ids": {
            "A": a["comparison"]["comparison_id"],
            "B": b["comparison"]["comparison_id"],
        },
        "evaluation_ids": {
            "A": a["comparison"]["evaluation_id"],
            "B": b["comparison"]["evaluation_id"],
        },
        "preparation_hash": a["protocol"]["preparation_hash"],
        "threshold": threshold,
        "seeds": a["comparison"]["seeds"],
        "n_seeds": len(a["comparison"]["seeds"]),
        "common_targets": int(len(common_ids)),
        "common_targets_support_attack": int(common_labels.sum()),
        "targets": {
            "A": int(len(tests["A"]["flow_ids"])),
            "B": int(len(tests["B"]["flow_ids"])),
        },
        "coverage": coverage,
        "train_sets": {"A": _train_set(a), "B": _train_set(b)},
        "train_sets_note": "Declared confound (MR-306): the constructions train on different "
        "window sets (coverage per key, stride per key, class weight); the differences below "
        "include that difference beside the sequence key itself.",
        "per_run": rows,
        "differences_b_minus_a": differences,
        "test_access_refs": access,
        "significance": None,
        "significance_reason": "no_prior_statistical_protocol; mean and dispersion alone prove nothing",
        "construction_csv_sha256": hashlib.sha256(csv_rows).hexdigest(),
    }
    # Identity is the scientific content; every access is still appended to the logs, but
    # the log coordinates of *this* call must not make a replay look like a new comparison.
    comparison_id = (
        "construction-"
        + hash_json({k: v for k, v in content.items() if k != "test_access_refs"})[:32]
    )
    snapshot = a["root"] / "construction-comparisons" / comparison_id
    if (snapshot / "comparison.json").is_file():
        existing = _read_sealed(snapshot / "comparison.json", "record_hash")
        _publish(a["root"], existing)
        return existing
    created_at = datetime.now(UTC)
    record = _sealed(
        {
            **content,
            "comparison_id": comparison_id,
            "environment": collect_environment(device="cpu", tracking_mode="online"),
            "created_at": created_at.isoformat(),
            "timestamp_ms": int(created_at.timestamp() * 1000),
        },
        "record_hash",
    )
    write_bytes(snapshot / "comparison.csv", csv_rows)
    write_json(snapshot / "comparison.json", record)
    _publish(a["root"], record)
    return record


def _publish(root, record):
    path = Path(root) / "construction-comparison.json"
    write_json(
        path,
        {
            "schema_version": 1,
            "comparison_id": record["comparison_id"],
            "experiments": record["experiments"],
            "reference": f"construction-comparisons/{record['comparison_id']}/comparison.json",
            "record_hash": record["record_hash"],
        },
        overwrite=path.exists(),
    )


def summary(record):
    return {
        "status": "compared",
        "comparison_id": record["comparison_id"],
        "experiments": [record["experiments"]["A"], record["experiments"]["B"]],
        "keys": record["keys"],
        "common_targets": record["common_targets"],
        "coverage": {
            label: {
                partition: (value or {}).get("total")
                for partition, value in record["coverage"][label].items()
                if partition != "key"
            }
            for label in ("A", "B")
        },
        "train_sets": {
            label: {k: v for k, v in record["train_sets"][label].items() if "coverage" not in k}
            for label in ("A", "B")
        },
        "differences_b_minus_a": record["differences_b_minus_a"],
        "reference": f"construction-comparisons/{record['comparison_id']}/comparison.json",
    }
