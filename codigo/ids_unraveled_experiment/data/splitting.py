"""The sealed split of the admitted flows (research.md R-06; contract rule 5).

The imported `create_split` receives one record per admitted flow:
- `flow_id` = sha256 of "<file sha256>:<row>", the identity of the source row;
- `source_hash` = sha256 of the continuity block and `capture_id` = "unraveled", so the
  origin block of `create_split` is the global continuity block of the admission;
- `boundary_id` = "block-<k>";
- `original_row` = the admitted position;
- `availability_rank` = `bidirectional_first_seen_ms`.

A partition is a function of the rank and the block alone, so the admitted positions map to it
one to one: `partition.npy` holds it (0 Train, 1 Validation, 2 Test, 3 gap). `assignment.json`
seals that array with the split it came from. No label is read here.
"""

import hashlib
import os
import shutil
import tempfile
from pathlib import Path

import numpy as np

from ids_experiment.data.split import PARTITIONS, create_split, load_split, open_index
from ids_experiment.experiments.records import _read_sealed, _sealed, file_hash, write_json
from ids_unraveled_experiment.config import UnraveledError
from ids_unraveled_experiment.data.admission import load_array, read_admission

SPLIT = "split"
ASSIGNMENT = "assignment.json"
PARTITION = "partition.npy"
CODES = {"train": 0, "validation": 1, "test": 2, "gap": 3}
CAPTURE_ID = "unraveled"


def block_hash(block):
    return hashlib.sha256(f"unraveled-continuity-block:{block}".encode()).hexdigest()


def _records(record, first_seen, files, rows, blocks):
    shas = [item["sha256"] for item in record["files"]]
    hashes = {}
    for position in range(len(first_seen)):
        block = int(blocks[position])
        if block not in hashes:
            hashes[block] = block_hash(block)
        yield {
            "flow_id": hashlib.sha256(
                f"{shas[files[position]]}:{int(rows[position])}".encode()
            ).hexdigest(),
            "source_hash": hashes[block],
            "original_row": position,
            "capture_id": CAPTURE_ID,
            "boundary_id": f"block-{block:05d}",
            "availability_rank": int(first_seen[position]),
        }


def create_assignment(config, admitted):
    """Create and seal the split of `admitted`; idempotent for the same admission."""
    admitted = Path(admitted)
    record = read_admission(admitted)
    root = admitted / SPLIT
    if (root / ASSIGNMENT).exists():
        assignment = read_assignment(admitted, record)
        return {**_summary(assignment), "status": "existing"}
    if root.exists():
        raise FileExistsError(root)
    parameters = config["split"]
    first_seen = load_array(admitted, record, "first_seen", mmap=False)
    files = load_array(admitted, record, "file", mmap=False)
    rows = load_array(admitted, record, "row", mmap=False)
    blocks = load_array(admitted, record, "block", mmap=False)
    staging = Path(tempfile.mkdtemp(prefix=f".{SPLIT}.partial-", dir=admitted))
    try:
        manifest = create_split(
            _records(record, first_seen, files, rows, blocks),
            staging,
            strategy=parameters["strategy"],
            segment_seconds=parameters["segment_seconds"],
            pattern=parameters["pattern"],
            inventory_hash=record["source_identity"],
            evidence_hash=record["admission_hash"],
            units_per_second=parameters["units_per_second"],
        )
        partition = np.full(len(first_seen), CODES["gap"], dtype=np.int8)
        with open_index(staging) as connection:
            for name in PARTITIONS:
                positions = np.fromiter(
                    (
                        row[0]
                        for row in connection.execute(
                            "SELECT original_row FROM flows WHERE split=?", (name,)
                        )
                    ),
                    dtype=np.int64,
                )
                partition[positions] = CODES[name]
        counts = {name: int((partition == code).sum()) for name, code in CODES.items()}
        if any(counts[name] != manifest["counts"][name] for name in PARTITIONS) or (
            counts["gap"] != manifest.get("embargo", {}).get("gap_flows", 0)
        ):
            raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "Split and positions disagree")
        np.save(staging / PARTITION, partition, allow_pickle=False)
        assignment = _sealed(
            {
                "schema_version": 1,
                "admission_hash": record["admission_hash"],
                "split_hash": manifest["split_hash"],
                "split_parameters": parameters,
                "origin": "global continuity block (capture_id 'unraveled')",
                "partition": {
                    "path": PARTITION,
                    "sha256": file_hash(staging / PARTITION),
                    "codes": CODES,
                },
                "counts": counts,
                "segments_per_partition": manifest["segments_per_partition"],
                "empty_partitions_by_origin_block": manifest.get(
                    "empty_partitions_by_origin_block", {}
                ),
                "labels_read": False,
            },
            "assignment_hash",
        )
        write_json(staging / ASSIGNMENT, assignment)
        os.rename(staging, root)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return {**_summary(assignment), "status": "sealed"}


def _summary(assignment):
    return {
        "admission_hash": assignment["admission_hash"],
        "split_hash": assignment["split_hash"],
        "assignment_hash": assignment["assignment_hash"],
        "counts": assignment["counts"],
    }


def read_assignment(admitted, record=None):
    """The sealed split of `admitted`, bound to its admission; labels require it (rule 5)."""
    admitted = Path(admitted)
    record = record or read_admission(admitted)
    root = admitted / SPLIT
    if not (root / ASSIGNMENT).exists() or not (root / "split.json").exists():
        raise UnraveledError("LABELS_BEFORE_SEAL", "The split is not sealed yet")
    assignment = _read_sealed(root / ASSIGNMENT, "assignment_hash")
    manifest = load_split(root)
    if (
        assignment["admission_hash"] != record["admission_hash"]
        or manifest["evidence_hash"] != record["admission_hash"]
        or manifest["split_hash"] != assignment["split_hash"]
    ):
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "The split is of another admission")
    return assignment


def load_partition(admitted, assignment):
    path = Path(admitted) / SPLIT / PARTITION
    if file_hash(path) != assignment["partition"]["sha256"]:
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "partition.npy changed")
    return np.load(path, allow_pickle=False)


def split_manifest(admitted):
    return load_split(Path(admitted) / SPLIT)
