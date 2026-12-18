"""The sealed partition by scenario (research.md R-05; contract rule 6).

A scenario belongs wholly to Train, Validation or Test, as the profile's table says; the table
was fixed from the published metadata alone (family, bots, flows), before any label. Sealing
writes `partition.npy` (0 Train, 1 Validation, 2 Test) aligned with the admitted positions and
`partition.json`, bound to the admission. Labels refuse to load without it. No label is read.
"""

import os
import shutil
import tempfile
from pathlib import Path

import numpy as np

from ids_ctu13_experiment.config import Ctu13Error
from ids_ctu13_experiment.data.admission import load_array, read_admission
from ids_experiment.experiments.records import _read_sealed, _sealed, file_hash, write_json

PARTITION = "partition"
RECORD = "partition.json"
ARRAY = "partition.npy"
CODES = {"train": 0, "validation": 1, "test": 2}
RULE = (
    "families with several scenarios: the lowest-numbered to Train, the second single-bot one "
    "to Test, the remaining multi-bot ones to Validation except Rbot 10 (Train); single-scenario "
    "families: Menti and Murlo to Train, NSIS.ay to Validation, Sogou to Test (research.md R-05)"
)


def create_partition(config, admitted):
    """Seal the partition of `admitted`; idempotent for the same admission and table."""
    admitted = Path(admitted)
    record = read_admission(admitted)
    scenarios = config["scenarios"]
    roles = {item["scenario"]: item["role"] for item in scenarios}
    root = admitted / PARTITION
    if (root / RECORD).exists():
        existing = read_partition(admitted, record)
        if existing["scenarios"] != scenarios:
            raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "Partition of another scenario table")
        return {**_summary(existing), "status": "existing"}
    if root.exists():
        raise FileExistsError(root)
    admitted_scenarios = [item["scenario"] for item in record["files"]]
    if sorted(admitted_scenarios) != sorted(roles):
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "Admitted scenarios differ from the table")
    scenario = load_array(admitted, record, "scenario", mmap=False)
    lookup = np.full(int(scenario.max()) + 1, -1, dtype=np.int8)
    for number, role in roles.items():
        lookup[number] = CODES[role]
    partition = lookup[scenario]
    staging = Path(tempfile.mkdtemp(prefix=f".{PARTITION}.partial-", dir=admitted))
    try:
        np.save(staging / ARRAY, partition, allow_pickle=False)
        sealed = _sealed(
            {
                "schema_version": 1,
                "admission_hash": record["admission_hash"],
                "rule": RULE,
                "scenarios": scenarios,
                "codes": CODES,
                "array": {"path": ARRAY, "sha256": file_hash(staging / ARRAY)},
                "counts": {
                    name: {
                        "scenarios": [number for number, role in roles.items() if role == name],
                        "flows": int((partition == code).sum()),
                    }
                    for name, code in CODES.items()
                },
                "labels_read": False,
            },
            "partition_hash",
        )
        write_json(staging / RECORD, sealed)
        os.rename(staging, root)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return {**_summary(sealed), "status": "sealed"}


def _summary(partition):
    return {
        "admission_hash": partition["admission_hash"],
        "partition_hash": partition["partition_hash"],
        "counts": partition["counts"],
    }


def read_partition(admitted, record=None):
    """The sealed partition of `admitted`, bound to its admission; labels require it."""
    admitted = Path(admitted)
    record = record or read_admission(admitted)
    path = admitted / PARTITION / RECORD
    if not path.exists():
        raise Ctu13Error("LABELS_BEFORE_SEAL", "The partition is not sealed yet")
    partition = _read_sealed(path, "partition_hash")
    if partition["admission_hash"] != record["admission_hash"]:
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "The partition is of another admission")
    return partition


def load_partition(admitted, partition):
    path = Path(admitted) / PARTITION / partition["array"]["path"]
    if file_hash(path) != partition["array"]["sha256"]:
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "partition.npy changed")
    return np.load(path, allow_pickle=False)
