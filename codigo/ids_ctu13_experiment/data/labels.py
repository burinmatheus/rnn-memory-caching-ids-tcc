"""Labels of the development scenarios, after the sealed partition (research.md R-06).

Only Train and Validation scenarios are opened again, and only their `Label` field (the 15th,
with every row checked to have 15 fields) is read. Test scenarios are never opened here: their
admitted flows keep the sentinel −2. The map of contract rule 7, after an optional `flow=`:

| prefix                                   | class          |
| `From-Botnet` with a `CC…` token         | 2 botnet C&C   |
| `From-Botnet`                            | 1 botnet       |
| `From-Normal`                            | 0 normal       |
| `To-Botnet`, `To-Normal`, `To-Background`, `From-Background`, `Background`, `Normal` | −1 context |

Anything else fails with `UNKNOWN_LABEL`. A development scenario whose published C&C share is
positive but in which no `CC` token is read fails with `CC_PATTERN_MISMATCH`: the token form is
not documented on the dataset page, so a different form must stop the run, not pass in silence.
The counts over every row of each opened file (not only the admitted ones) are recorded next to
the published table (FR-904); differences are recorded, never corrected.
"""

import csv
import os
import re
import shutil
import tempfile
from pathlib import Path

import numpy as np

from ids_ctu13_experiment.config import HEADER, Ctu13Error
from ids_ctu13_experiment.data.acquisition import read_inventory
from ids_ctu13_experiment.data.admission import load_array, read_admission
from ids_ctu13_experiment.data.partition import CODES, load_partition, read_partition
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    file_hash,
    hash_json,
    write_json,
)

LABELS = "labels"
RECORD = "labels.json"
ARRAY = "class.npy"
VISIBLE = ("train", "validation")
NAMES = ("context", "normal", "botnet", "botnet_cc")


def classifier(label_map):
    """A function from one raw label to its class (contract rule 7), or None if unmapped."""
    classes = label_map["classes"]
    strip = label_map["strip_prefix"]
    token = re.compile(label_map["cc_token"])
    botnet, normal = label_map["botnet_prefix"], label_map["normal_prefix"]
    context = tuple(label_map["context_prefixes"])

    def classify(raw):
        value = raw.strip()
        if value.startswith(strip):
            value = value[len(strip) :]
        if value.startswith(botnet):
            return classes["botnet_cc"] if token.search(value) else classes["botnet"]
        if value.startswith(normal):
            return classes["normal"]
        if value.startswith(context):
            return classes["context"]
        return None

    return classify


def label_column(path):
    """The `Label` field of every data row; a row without 15 fields is refused."""
    labels = []
    with Path(path).open(newline="", encoding="utf-8") as stream:
        reader = csv.reader(stream)
        header = next(reader, None)
        if header is None or [field.strip() for field in header] != list(HEADER):
            raise Ctu13Error("SCHEMA_MISMATCH", f"{Path(path).name}: unexpected header")
        for fields in reader:
            if len(fields) != len(HEADER):
                raise Ctu13Error(
                    "SCHEMA_MISMATCH", f"{Path(path).name}: line {reader.line_num} malformed"
                )
            labels.append(fields[-1])
    return labels


def _classes(labels, classify, scenario):
    uniques, inverse = np.unique(np.array(labels, dtype=object).astype(str), return_inverse=True)
    mapped = np.empty(len(uniques), dtype=np.int8)
    for index, value in enumerate(uniques):
        result = classify(value)
        if result is None:
            raise Ctu13Error("UNKNOWN_LABEL", f"Unmapped label {value!r} in scenario {scenario}")
        mapped[index] = result
    return mapped[inverse], uniques, mapped


def _prefix_counts(labels, strip):
    counts = {}
    for value in labels:
        value = value.strip()
        if value.startswith(strip):
            value = value[len(strip) :]
        parts = value.split("-")
        key = "-".join(parts[:2]) if parts[0] in ("From", "To") else parts[0]
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def map_labels(config, admitted, source):
    """Map the labels of the development scenarios; writes the sealed `labels/`."""
    admitted, source = Path(admitted), Path(source)
    record = read_admission(admitted)
    partition = read_partition(admitted, record)  # LABELS_BEFORE_SEAL without a seal
    root = admitted / LABELS
    label_map = config["admission"]["label_map"]
    label_map_hash = hash_json(label_map)
    if (root / RECORD).exists():
        existing = read_labels(admitted, record, partition)
        if existing["label_map_hash"] != label_map_hash:
            raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "Labels of another label map")
        return {**_summary(existing), "status": "existing"}
    if root.exists():
        raise FileExistsError(root)
    inventory = read_inventory(source, config["source"], config["scenarios"])
    if inventory["source_identity"] != record["source_identity"]:
        raise Ctu13Error("SOURCE_MISMATCH", "The source is not the admitted one")
    classes = label_map["classes"]
    classify = classifier(label_map)
    codes = load_partition(admitted, partition)
    scenario_of = load_array(admitted, record, "scenario", mmap=False)
    rows = load_array(admitted, record, "row", mmap=False)
    result = np.full(len(codes), classes["test_sentinel"], dtype=np.int8)
    published = {item["scenario"]: item for item in partition["scenarios"]}
    by_scenario = {}
    for item in record["files"]:
        number = item["scenario"]
        role = published[number]["role"]
        if role not in VISIBLE:
            continue  # Test scenarios are never opened in stage 0
        path = source / item["relative_path"]
        if file_hash(path) != item["sha256"]:
            raise Ctu13Error("SOURCE_MISMATCH", f"sha256 differs: {item['relative_path']}")
        labels = label_column(path)
        if len(labels) != item["rows"]:
            raise Ctu13Error("SCHEMA_MISMATCH", f"Row count changed: {item['relative_path']}")
        values, uniques, mapped = _classes(labels, classify, number)
        positions = np.flatnonzero(scenario_of == number)
        result[positions] = values[rows[positions]]
        read_cc = int((values == classes["botnet_cc"]).sum())
        if published[number]["cc_percent"] > 0 and read_cc == 0:
            raise Ctu13Error(
                "CC_PATTERN_MISMATCH",
                f"Scenario {number}: the published C&C share is "
                f"{published[number]['cc_percent']}% but no label carries a CC token",
            )
        total = len(values)
        by_scenario[str(number)] = {
            "role": role,
            "rows_read": total,
            "classes_all_rows": {name: int((values == classes[name]).sum()) for name in NAMES},
            "classes_admitted": {
                name: int((result[positions] == classes[name]).sum()) for name in NAMES
            },
            "prefixes": _prefix_counts(labels, label_map["strip_prefix"]),
            "distinct_labels": int(len(uniques)),
            "comparison_with_published_percent": {
                "botnet_and_cc_read": 100 * float(np.isin(values, (1, 2)).sum()) / total,
                "cc_read": 100 * read_cc / total,
                "normal_read": 100 * float((values == classes["normal"]).sum()) / total,
                "published_botnet": published[number]["botnet_percent"],
                "published_cc": published[number]["cc_percent"],
                "published_normal": published[number]["normal_percent"],
                "published_background": published[number]["background_percent"],
            },
        }
    test = codes == CODES["test"]
    if ((result == classes["test_sentinel"]) != test).any():
        raise Ctu13Error("SCHEMA_MISMATCH", "A development flow received no label")
    counts = {
        name: {
            label: int(((codes == CODES[name]) & (result == classes[label])).sum())
            for label in NAMES
        }
        for name in VISIBLE
    }
    staging = Path(tempfile.mkdtemp(prefix=f".{LABELS}.partial-", dir=admitted))
    try:
        np.save(staging / ARRAY, result, allow_pickle=False)
        labels = _sealed(
            {
                "schema_version": 1,
                "admission_hash": record["admission_hash"],
                "partition_hash": partition["partition_hash"],
                "label_map_hash": label_map_hash,
                "column_read": "Label",
                "partitions_read": list(VISIBLE),
                "classes": classes,
                "counts": counts,
                "by_scenario": by_scenario,
                "array": {"path": ARRAY, "sha256": file_hash(staging / ARRAY)},
            },
            "labels_hash",
        )
        write_json(staging / RECORD, labels)
        os.rename(staging, root)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return {**_summary(labels), "status": "mapped"}


def _summary(labels):
    return {
        "labels_hash": labels["labels_hash"],
        "label_map_hash": labels["label_map_hash"],
        "partition_hash": labels["partition_hash"],
        "counts": labels["counts"],
        "by_scenario": labels["by_scenario"],
    }


def read_labels(admitted, record=None, partition=None):
    admitted = Path(admitted)
    record = record or read_admission(admitted)
    partition = partition or read_partition(admitted, record)
    path = admitted / LABELS / RECORD
    if not path.exists():
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "Labels are not mapped yet")
    labels = _read_sealed(path, "labels_hash")
    if (
        labels["admission_hash"] != record["admission_hash"]
        or labels["partition_hash"] != partition["partition_hash"]
    ):
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "Labels of another partition")
    return labels


def load_labels(admitted, labels):
    path = Path(admitted) / LABELS / labels["array"]["path"]
    if file_hash(path) != labels["array"]["sha256"]:
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "Label array changed")
    return np.load(path, allow_pickle=False)


UNMAPPED = -3


def map_test_labels(config, admitted, source):
    """The labels of the Test scenarios, read once by a stage-2 evaluation (never sealed here).

    Same map as the development scenarios. A Test label outside the map is not a failure at
    this point (the Test is already open): it becomes `UNMAPPED`, is excluded from every
    metric, and is counted (spec, Clarifications 2026-10-08, T937–T938).
    """
    admitted, source = Path(admitted), Path(source)
    record = read_admission(admitted)
    partition = read_partition(admitted, record)
    label_map = config["admission"]["label_map"]
    classify = classifier(label_map)
    codes = load_partition(admitted, partition)
    scenario_of = load_array(admitted, record, "scenario", mmap=False)
    rows = load_array(admitted, record, "row", mmap=False)
    result = np.full(len(codes), label_map["classes"]["test_sentinel"], dtype=np.int8)
    roles = {item["scenario"]: item["role"] for item in partition["scenarios"]}
    by_scenario = {}
    for item in record["files"]:
        number = item["scenario"]
        if roles[number] != "test":
            continue
        path = source / item["relative_path"]
        if file_hash(path) != item["sha256"]:
            raise Ctu13Error("SOURCE_MISMATCH", f"sha256 differs: {item['relative_path']}")
        labels = label_column(path)
        if len(labels) != item["rows"]:
            raise Ctu13Error("SCHEMA_MISMATCH", f"Row count changed: {item['relative_path']}")
        uniques, inverse = np.unique(
            np.array(labels, dtype=object).astype(str), return_inverse=True
        )
        mapped = np.array(
            [UNMAPPED if classify(value) is None else classify(value) for value in uniques],
            dtype=np.int8,
        )
        values = mapped[inverse]
        positions = np.flatnonzero(scenario_of == number)
        result[positions] = values[rows[positions]]
        by_scenario[str(number)] = {
            "rows_read": len(values),
            "classes_admitted": {
                name: int((result[positions] == label_map["classes"][name]).sum()) for name in NAMES
            },
            "unmapped_admitted": int((result[positions] == UNMAPPED).sum()),
            "unmapped_labels": sorted(
                str(value) for value, code in zip(uniques, mapped, strict=True) if code == UNMAPPED
            )[:20],
        }
    return result, {
        "admission_hash": record["admission_hash"],
        "partition_hash": partition["partition_hash"],
        "label_map_hash": hash_json(label_map),
        "by_scenario": by_scenario,
    }
