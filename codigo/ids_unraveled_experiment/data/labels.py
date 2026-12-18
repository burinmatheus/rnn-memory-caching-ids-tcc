"""Labels after the sealed split (research.md R-07; contract rule 6).

Only `Signature` and `Stage` are used, and only once `split.json` and `assignment.json` are
sealed for this admission. Rows of the Test partition keep the sentinel `TEST_SENTINEL`: their
values are never mapped, checked or counted in stage 1 (constitution, principle I), so an
unmapped value there cannot even be noticed. Train, Validation and gap rows are mapped with the
pre-registered table; any other value fails with `UNKNOWN_LABEL`, without reclassification.

**Labels are taken from the end of every row.** Some source rows carry unquoted commas in the
layer-7 text columns (user agents, TLS fingerprints) and have more fields than the header (90 to
104 instead of 89 on the pinned commit). A positional parse shifts the label columns of those
rows, and in the 90-field ones the shifted values are valid benign tokens, so the error would be
silent. The labels are the last four columns of the header, and the overflow always comes before
them, so `Signature` is the last field of the row and `Stage` the third from the end. A row with
fewer fields than the header is refused. The admission is unaffected: identity and features are
the first 77 columns, before any text column.
"""

import csv
import os
import re
import shutil
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    file_hash,
    hash_json,
    write_json,
)
from ids_unraveled_experiment.config import HEADER, UnraveledError
from ids_unraveled_experiment.data.acquisition import read_inventory
from ids_unraveled_experiment.data.admission import load_array, read_admission
from ids_unraveled_experiment.data.splitting import CODES, load_partition, read_assignment

LABELS = "labels"
RECORD = "labels.json"
LABEL_READ = ("Signature", "Stage")
# Positions counted from the end of a row (the last four header columns are the labels).
SIGNATURE_FROM_END = len(HEADER) - HEADER.index("Signature")
STAGE_FROM_END = len(HEADER) - HEADER.index("Stage")
TEST_SENTINEL = -2
BENIGN_STAGE = -1
VISIBLE = ("train", "validation", "gap")
SIGNATURE_NAMES = {0: "benign", 1: "aa", 2: "sh", 3: "apt"}


def normalize(value):
    """Lower case, without spaces, hyphens or underscores (contract rule 6)."""
    return re.sub(r"[\s_-]", "", str(value).lower())


def _mapper(table, benign, benign_value, field):
    names = {code: name for name, code in CODES.items()}

    def apply(values, partitions):
        uniques, inverse = np.unique(values.astype(str), return_inverse=True)
        mapped = np.empty(len(uniques), dtype=np.int8)
        for index, value in enumerate(uniques):
            key = normalize(value)
            if key in table:
                mapped[index] = table[key]
            elif key in benign:
                mapped[index] = benign_value
            else:
                where = names[int(partitions[np.flatnonzero(inverse == index)[0]])]
                raise UnraveledError(
                    "UNKNOWN_LABEL", f"Unmapped {field} value {value!r} in {where}"
                )
        return mapped[inverse]

    return apply


def label_rows(path):
    """`Signature`, `Stage` and the field count of every data row, labels taken from the end."""
    signatures, stages, lengths = [], [], []
    with Path(path).open(newline="", encoding="utf-8") as stream:
        reader = csv.reader(stream)
        if next(reader, None) != list(HEADER):
            raise UnraveledError("SCHEMA_MISMATCH", f"{Path(path).name}: unexpected header")
        for fields in reader:
            if len(fields) < len(HEADER):
                raise UnraveledError(
                    "SCHEMA_MISMATCH", f"{Path(path).name}: a row with {len(fields)} fields"
                )
            signatures.append(fields[-SIGNATURE_FROM_END])
            stages.append(fields[-STAGE_FROM_END])
            lengths.append(len(fields))
    return (
        np.array(signatures, dtype=object),
        np.array(stages, dtype=object),
        np.array(lengths, dtype=np.int64),
    )


def map_labels(config, admitted, source):
    """Map `Signature` and `Stage` of the visible partitions; writes the sealed `labels/`."""
    admitted, source = Path(admitted), Path(source)
    record = read_admission(admitted)
    assignment = read_assignment(admitted, record)  # LABELS_BEFORE_SEAL without a seal
    root = admitted / LABELS
    label_map = config["admission"]["label_map"]
    label_map_hash = hash_json(label_map)
    if (root / RECORD).exists():
        existing = read_labels(admitted, record, assignment)
        if existing["label_map_hash"] != label_map_hash:
            raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "Labels of another label map")
        return {**_summary(existing), "status": "existing"}
    if root.exists():
        raise FileExistsError(root)
    inventory = read_inventory(source, config["source"])
    if inventory["source_identity"] != record["source_identity"]:
        raise UnraveledError("SOURCE_MISMATCH", "The source is not the admitted one")
    shas = {item["relative_path"]: item["sha256"] for item in inventory["files"]}
    partition = load_partition(admitted, assignment)
    files = load_array(admitted, record, "file", mmap=False)
    rows = load_array(admitted, record, "row", mmap=False)
    signature_of = _mapper(
        label_map["signature"]["attack"], set(label_map["signature"]["benign"]), 0, "Signature"
    )
    stage_of = _mapper(
        label_map["stage"]["order"], set(label_map["stage"]["benign"]), BENIGN_STAGE, "Stage"
    )
    count = len(partition)
    structure = {name: Counter() for name in VISIBLE}
    signature = np.full(count, TEST_SENTINEL, dtype=np.int8)
    stage = np.full(count, TEST_SENTINEL, dtype=np.int8)
    for code, item in enumerate(record["files"]):
        path = source / item["relative_path"]
        if file_hash(path) != shas.get(item["relative_path"]) or item["sha256"] != shas.get(
            item["relative_path"]
        ):
            raise UnraveledError("SOURCE_MISMATCH", f"sha256 differs: {item['relative_path']}")
        positions = np.full(item["rows"], -1, dtype=np.int64)
        mine = np.flatnonzero(files == code)
        positions[rows[mine]] = mine
        signatures, stages, lengths = label_rows(path)
        if len(signatures) != item["rows"]:
            raise UnraveledError("SCHEMA_MISMATCH", f"Row count changed: {item['relative_path']}")
        admitted_rows = positions >= 0
        visible = np.zeros(item["rows"], dtype=bool)
        visible[admitted_rows] = partition[positions[admitted_rows]] != CODES["test"]
        if not visible.any():
            continue
        where = positions[visible]
        signature[where] = signature_of(signatures[visible], partition[where])
        stage[where] = stage_of(stages[visible], partition[where])
        for name in VISIBLE:
            inside = np.zeros(item["rows"], dtype=bool)
            inside[admitted_rows] = partition[positions[admitted_rows]] == CODES[name]
            structure[name].update(lengths[inside].tolist())
    is_test = partition == CODES["test"]
    if ((signature == TEST_SENTINEL) != is_test).any() or (
        (stage == TEST_SENTINEL) != is_test
    ).any():
        raise UnraveledError("SCHEMA_MISMATCH", "A visible admitted flow received no label")
    binary = np.where(is_test, TEST_SENTINEL, (signature > 0).astype(np.int8)).astype(np.int8)
    counts, inconsistencies = {}, {}
    for name in VISIBLE:
        inside = partition == CODES[name]
        inconsistencies[name] = {
            "attack_without_stage": int((inside & (binary == 1) & (stage == BENIGN_STAGE)).sum()),
            "benign_with_stage": int((inside & (binary == 0) & (stage >= 1)).sum()),
        }
        counts[name] = {
            "flows": int(inside.sum()),
            "attack": int((inside & (binary == 1)).sum()),
            "benign": int((inside & (binary == 0)).sum()),
            "by_signature": {
                label: int((inside & (signature == value)).sum())
                for value, label in SIGNATURE_NAMES.items()
            },
            "by_stage": {
                str(value): int((inside & (stage == value)).sum()) for value in range(1, 7)
            },
        }
    admitted.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{LABELS}.partial-", dir=admitted))
    try:
        arrays = {}
        for name, values in (("binary", binary), ("stage", stage), ("signature", signature)):
            np.save(staging / f"{name}.npy", values, allow_pickle=False)
            arrays[name] = {"path": f"{name}.npy", "sha256": file_hash(staging / f"{name}.npy")}
        labels = _sealed(
            {
                "schema_version": 1,
                "admission_hash": record["admission_hash"],
                "split_hash": assignment["split_hash"],
                "assignment_hash": assignment["assignment_hash"],
                "label_map_hash": label_map_hash,
                "columns_read": list(LABEL_READ),
                "label_fields": {
                    "Signature": "last field of the row",
                    "Stage": "third field from the end of the row",
                    "reason": "unquoted commas in the layer-7 text columns of some rows",
                },
                "csv_structure": {
                    name: {
                        "rows_by_field_count": {
                            str(fields): number for fields, number in sorted(counter.items())
                        },
                        "realigned_rows": sum(
                            number for fields, number in counter.items() if fields > len(HEADER)
                        ),
                    }
                    for name, counter in structure.items()
                },
                "partitions_read": list(VISIBLE),
                "test_sentinel": TEST_SENTINEL,
                "benign_stage": BENIGN_STAGE,
                "codes": {
                    "binary": {"benign": 0, "attack": 1},
                    "signature": {label: value for value, label in SIGNATURE_NAMES.items()},
                },
                "counts": counts,
                "inconsistencies": inconsistencies,
                "arrays": arrays,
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
        "split_hash": labels["split_hash"],
        "counts": labels["counts"],
        "inconsistencies": labels["inconsistencies"],
    }


def read_labels(admitted, record=None, assignment=None):
    admitted = Path(admitted)
    record = record or read_admission(admitted)
    assignment = assignment or read_assignment(admitted, record)
    path = admitted / LABELS / RECORD
    if not path.exists():
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "Labels are not mapped yet")
    labels = _read_sealed(path, "labels_hash")
    if (
        labels["admission_hash"] != record["admission_hash"]
        or labels["assignment_hash"] != assignment["assignment_hash"]
    ):
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "Labels of another split")
    return labels


def load_labels(admitted, labels):
    result = {}
    for name, entry in labels["arrays"].items():
        path = Path(admitted) / LABELS / entry["path"]
        if file_hash(path) != entry["sha256"]:
            raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", f"Label array changed: {name}")
        result[name] = np.load(path, allow_pickle=False)
    return result
