"""Host histories, eligible targets and the Train-only preprocessing (research.md R-08, R-09).

- **History**: every internal host owns the admitted positions where it is either endpoint,
  in admitted order (a compressed row layout: `history[offsets[h]:offsets[h + 1]]`).
- **Target**: each flow is a target exactly once, in the history of its internal source, or
  of its destination when the source is external.
- **Eligibility**: at least `max_length - 1` earlier flows of the target host in the same
  continuity block, so the window of the largest L is complete and never crosses a block. The
  same targets serve every L (invariant 6). Gap flows are never targets (invariant 5).
- **Gate set** (contract rule 7): APT flows with stage >= 2 against the benign flows of the
  same partition; Test has no labels in stage 1, so it has no gate flags.
- **Preprocessing**: the imported `Preprocessor`, fitted on the Train rows only (invariant 7).
"""

import os
import shutil
import tempfile
from pathlib import Path

import numpy as np

from ids_experiment.data.preprocessing import Preprocessor
from ids_experiment.experiments.records import _read_sealed, _sealed, file_hash, write_json
from ids_unraveled_experiment.config import RETAINED_COLUMNS, SIGNATURES, UnraveledError
from ids_unraveled_experiment.data.admission import load_array, read_admission
from ids_unraveled_experiment.data.labels import load_labels, read_labels
from ids_unraveled_experiment.data.splitting import (
    CODES,
    load_partition,
    read_assignment,
    split_manifest,
)

TARGETS = "targets"
RECORD = "targets.json"
PREPROCESSOR = "preprocessor"
LABELLED = ("train", "validation")


def host_histories(src_host, dst_host, hosts):
    """(history, owner, offsets): the positions of every host, sorted by (host, position)."""
    positions = np.arange(len(src_host), dtype=np.int64)
    src_inside = src_host >= 0
    dst_inside = (dst_host >= 0) & (dst_host != src_host)
    owner = np.concatenate([src_host[src_inside], dst_host[dst_inside]]).astype(np.int64)
    history = np.concatenate([positions[src_inside], positions[dst_inside]])
    order = np.lexsort((history, owner))
    owner, history = owner[order], history[order]
    offsets = np.searchsorted(owner, np.arange(hosts + 1), side="left").astype(np.int64)
    return history, owner, offsets


def target_hosts(src_host, dst_host):
    target = np.where(src_host >= 0, src_host, dst_host).astype(np.int64)
    if (target < 0).any():
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "A flow without internal endpoint")
    return target


def locate(history, owner, target_host):
    """Index of every flow inside its target host's history."""
    count = len(target_host)
    keys = owner * count + history
    index = np.searchsorted(keys, target_host * count + np.arange(count, dtype=np.int64))
    if (index >= len(history)).any() or (
        history[np.minimum(index, len(history) - 1)] != np.arange(count)
    ).any():
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "A target is missing from its history")
    return index


def prior_in_block(history, owner, block, index):
    """Earlier flows of the same host in the same continuity block, for every target."""
    blocks = block[history]
    starts = np.ones(len(history), dtype=bool)
    starts[1:] = (owner[1:] != owner[:-1]) | (blocks[1:] != blocks[:-1])
    run_start = np.maximum.accumulate(np.where(starts, np.arange(len(history)), 0))
    return index - run_start[index]


def fit_train_preprocessor(features, partition, *, names, train_ids_hash, chunk_rows):
    """The imported `Preprocessor`, fitted on the Train rows only (invariant 7)."""
    train = np.flatnonzero(partition == CODES["train"])
    if not len(train):
        raise UnraveledError("INSUFFICIENT_TARGETS", "The Train partition is empty")
    matrix = np.empty((len(train), features.shape[1]), dtype=np.float64)
    for start in range(0, len(train), chunk_rows):
        matrix[start : start + chunk_rows] = features[train[start : start + chunk_rows]]
    return Preprocessor.fit(
        matrix, list(names), train_flow_ids_hash=train_ids_hash, chunk_rows=chunk_rows
    )


def _entry(mask, eligible):
    total = int(mask.sum())
    kept = int((mask & eligible).sum())
    return {
        "flows": total,
        "eligible": kept,
        "discarded_fraction": (total - kept) / total if total else None,
    }


def build_targets(config, admitted):
    """Histories, eligible targets, gate flags and the Train-only `Preprocessor`; sealed."""
    admitted = Path(admitted)
    record = read_admission(admitted)
    assignment = read_assignment(admitted, record)
    labels = read_labels(admitted, record, assignment)
    root = admitted / TARGETS
    settings = config["targets"]
    if (root / RECORD).exists():
        existing = read_targets(admitted, record, labels)
        if existing["max_length"] != settings["max_length"]:
            raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "Targets of another max_length")
        return {**_summary(existing), "status": "existing"}
    if root.exists():
        raise FileExistsError(root)
    partition = load_partition(admitted, assignment)
    values = load_labels(admitted, labels)
    binary, stage, signature = values["binary"], values["stage"], values["signature"]
    src_host = load_array(admitted, record, "src_host", mmap=False)
    dst_host = load_array(admitted, record, "dst_host", mmap=False)
    block = load_array(admitted, record, "block", mmap=False)
    history, owner, offsets = host_histories(src_host, dst_host, len(record["hosts"]))
    target_host = target_hosts(src_host, dst_host)
    index = locate(history, owner, target_host)
    prior = prior_in_block(history, owner, block, index)
    max_length = settings["max_length"]
    eligible = (partition != CODES["gap"]) & (prior >= max_length - 1)
    gate_positive = (signature == SIGNATURES[settings["gate_signature"]]) & (
        stage >= settings["gate_min_stage"]
    )
    coverage = {}
    for name in LABELLED:
        inside = partition == CODES[name]
        coverage[name] = {
            **_entry(inside, eligible),
            "attack": _entry(inside & (binary == 1), eligible),
            "benign": _entry(inside & (binary == 0), eligible),
            "gate": {
                "positive": _entry(inside & gate_positive, eligible),
                "negative": _entry(inside & (binary == 0), eligible),
            },
        }
    coverage["test"] = _entry(partition == CODES["test"], eligible)
    coverage["gap"] = {"flows": int((partition == CODES["gap"]).sum()), "eligible": 0}
    for name in LABELLED:
        for kind in ("attack", "benign"):
            if not coverage[name][kind]["eligible"]:
                raise UnraveledError("INSUFFICIENT_TARGETS", f"No eligible {kind} in {name}")
    if not coverage["validation"]["gate"]["positive"]["eligible"]:
        raise UnraveledError("INSUFFICIENT_TARGETS", "No eligible gate target in Validation")
    features = load_array(admitted, record, "features")
    manifest = split_manifest(admitted)
    preprocessor = fit_train_preprocessor(
        features,
        partition,
        names=RETAINED_COLUMNS,
        train_ids_hash=manifest["partition_hashes"]["train"],
        chunk_rows=config["admission"]["chunk_rows"],
    )
    staging = Path(tempfile.mkdtemp(prefix=f".{TARGETS}.partial-", dir=admitted))
    try:
        arrays = {
            "history": history,
            "offsets": offsets,
            "target_host": target_host,
            "target_index": index,
            "prior_in_block": prior,
        }
        for name in ("train", "validation", "test"):
            positions = np.flatnonzero((partition == CODES[name]) & eligible)
            arrays[name] = positions
            if name in LABELLED:
                arrays[f"{name}-gate"] = gate_positive[positions] | (binary[positions] == 0)
        entries = {}
        for name, values in arrays.items():
            np.save(staging / f"{name}.npy", values, allow_pickle=False)
            entries[name] = {"path": f"{name}.npy", "sha256": file_hash(staging / f"{name}.npy")}
        preprocessor.save(staging / PREPROCESSOR)
        targets = _sealed(
            {
                "schema_version": 1,
                "admission_hash": record["admission_hash"],
                "split_hash": assignment["split_hash"],
                "assignment_hash": assignment["assignment_hash"],
                "labels_hash": labels["labels_hash"],
                "max_length": max_length,
                "eligibility": "at least max_length - 1 earlier flows of the host in the block",
                "gate": {
                    "signature": settings["gate_signature"],
                    "min_stage": settings["gate_min_stage"],
                    "negative": "benign of the same partition",
                },
                "preprocessor_hash": preprocessor.state_hash,
                "preprocessor": {
                    "path": PREPROCESSOR,
                    "fit_partition": "train",
                    "input_names": list(RETAINED_COLUMNS),
                    "feature_names": preprocessor.feature_names,
                    "features": len(preprocessor.feature_names),
                },
                "history": {
                    "hosts": len(record["hosts"]),
                    "entries": int(len(history)),
                    "flows_in_two_histories": int(len(history) - len(src_host)),
                },
                "coverage": coverage,
                "arrays": entries,
            },
            "targets_hash",
        )
        write_json(staging / RECORD, targets)
        os.rename(staging, root)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return {**_summary(targets), "status": "built"}


def _summary(targets):
    return {
        "targets_hash": targets["targets_hash"],
        "preprocessor_hash": targets["preprocessor_hash"],
        "features": targets["preprocessor"]["features"],
        "max_length": targets["max_length"],
        "coverage": targets["coverage"],
    }


def read_targets(admitted, record=None, labels=None):
    admitted = Path(admitted)
    record = record or read_admission(admitted)
    labels = labels or read_labels(admitted, record)
    path = admitted / TARGETS / RECORD
    if not path.exists():
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "Targets are not built yet")
    targets = _read_sealed(path, "targets_hash")
    if (
        targets["admission_hash"] != record["admission_hash"]
        or targets["labels_hash"] != labels["labels_hash"]
    ):
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "Targets of another admission")
    preprocessor = Preprocessor.load(admitted / TARGETS / PREPROCESSOR)
    if preprocessor.state_hash != targets["preprocessor_hash"]:
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "The preprocessor changed")
    return targets


def load_targets(admitted, targets, names=None):
    result = {}
    for name, entry in targets["arrays"].items():
        if names is not None and name not in names:
            continue
        path = Path(admitted) / TARGETS / entry["path"]
        if file_hash(path) != entry["sha256"]:
            raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", f"Target array changed: {name}")
        result[name] = np.load(path, allow_pickle=False)
    return result
