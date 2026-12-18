"""Index diagnostics per construction and partition: coverage, span, context composition.

Feature 004 (FR-306, US-024). The report rebuilds the `entity_history_v1` index of one
partition from the preparation and describes, per family of the *target*, how much of the
context is labelled attack, how much is unlabelled, and which partition segments the
context rows came from. It is the only reader of `context/labels.npy`. For `train` and
`validation` it never touches Test labels: Test rows inside a window count as unlabelled.
For `test` it requires an experiment whose authorized `evaluate` already opened Test, logs
the access with its purpose (MR-307) and only then joins `test/labels.npy`.
"""

from pathlib import Path

import numpy as np

from ids_experiment.config import ExperimentConfig, sequence_options
from ids_experiment.data.context import (
    PARTITION_CODES,
    TEST_LABEL,
    ContextError,
    context_labels,
)
from ids_experiment.data.preparation import materialize_test
from ids_experiment.data.schema import family_group
from ids_experiment.data.sequences import TestInputs, TrainingInputs
from ids_experiment.data.split import POSITIONS
from ids_experiment.experiments.protocol import require_test_opened
from ids_experiment.experiments.records import read_json, write_json

CHUNK_WINDOWS = 16384


def _dataset(config, prepared, split, experiment_root):
    data = config.to_dict() if isinstance(config, ExperimentConfig) else config
    construction = sequence_options(data["sequence"])
    if construction["history"] != "file":
        raise ContextError("sequence-report describes the context store: sequence.history = file")
    sequence = data["sequence"]
    access = None
    if split == "test":
        if experiment_root is None:
            raise ContextError("A Test report requires the experiment that opened Test")
        access = require_test_opened(Path(experiment_root), purpose="sequence-report")["event"]
        # Authorized above: a local copy of a preparation evaluated elsewhere materializes
        # its Test arrays here (transform-only), exactly as `inspect --split test` does.
        materialize_test(prepared)
        dataset = TestInputs.load(
            prepared, length=sequence["length"], stride=sequence["stride"], **construction
        ).test
    else:
        inputs = TrainingInputs.load(
            prepared,
            length=sequence["length"],
            stride=sequence["stride"],
            train_stride=sequence["train_stride"],
            **construction,
        )
        dataset = inputs.train if split == "train" else inputs.validation
    return dataset, construction, access


def sequence_report(config, prepared, split, output, *, experiment_root=None):
    if split not in ("train", "validation", "test"):
        raise ContextError(f"Unknown partition {split!r}")
    prepared = Path(prepared)
    dataset, construction, access = _dataset(config, prepared, split, experiment_root)
    index = dataset.index
    store = index.store
    labels = np.array(context_labels(prepared), dtype=np.int8)
    if split == "test":
        # Authorized above: Test labels join the store's diagnostic vector for this report only.
        test_rows = store.partition == PARTITION_CODES["test"]
        test_labels = np.load(prepared / "test/labels.npy", mmap_mode="r", allow_pickle=False)
        labels[test_rows] = np.asarray(test_labels)[store.partition_position[test_rows]]
    families_path = prepared / split / "families.npy"
    registry = read_json(prepared / split / "families.json")["codes"]
    target_family = np.asarray(np.load(families_path, mmap_mode="r", allow_pickle=False))[
        index.partition_positions()
    ].astype(np.int64)

    num_windows = len(index)
    length = index.length
    codes = np.unique(target_family)
    sums = {
        int(code): {
            "num_windows": 0,
            "labeled_rows": 0,
            "attack_rows": 0,
            "unlabeled_rows": 0,
            "partition_rows": np.zeros(len(POSITIONS), dtype=np.int64),
        }
        for code in codes
    }
    for start in range(0, num_windows, CHUNK_WINDOWS):
        stop = min(start + CHUNK_WINDOWS, num_windows)
        targets_k = index._target_k[start:stop]
        offsets = np.arange(-length + 1, 1)
        positions = index._order[targets_k[:, None] + offsets[None, :]]  # [n, L]
        window_labels = labels[positions]
        window_partitions = store.partition[positions]
        for code in np.unique(target_family[start:stop]):
            mask = target_family[start:stop] == code
            block_labels = window_labels[mask]
            block_partitions = window_partitions[mask]
            entry = sums[int(code)]
            entry["num_windows"] += int(mask.sum())
            entry["unlabeled_rows"] += int((block_labels == TEST_LABEL).sum())
            entry["labeled_rows"] += int((block_labels >= 0).sum())
            entry["attack_rows"] += int((block_labels == 1).sum())
            entry["partition_rows"] += np.bincount(
                block_partitions.ravel(), minlength=len(POSITIONS)
            )
    by_family = {}
    for code, entry in sums.items():
        rows = entry["num_windows"] * length
        by_family[registry[code]] = {
            "group": family_group(registry[code]),
            "num_windows": entry["num_windows"],
            "attack_share_labeled": (
                entry["attack_rows"] / entry["labeled_rows"] if entry["labeled_rows"] else None
            ),
            "unlabeled_share": entry["unlabeled_rows"] / rows if rows else None,
            "context_partition_shares": {
                name: float(entry["partition_rows"][PARTITION_CODES[name]] / rows) if rows else None
                for name in POSITIONS
            },
        }
    total_rows = num_windows * length
    unlabeled_total = sum(entry["unlabeled_rows"] for entry in sums.values())
    metadata = index.to_dict()
    report = {
        "schema_version": 1,
        "split": split,
        "key": construction["key"],
        "history": construction["history"],
        "length": length,
        "stride": index.stride,
        "algorithm": metadata["algorithm"],
        "sequence_index_hash": metadata["sequence_index_hash"],
        "targets_flow_ids_hash": metadata["targets_flow_ids_hash"],
        "preparation_id": metadata["preparation_id"],
        "num_sequences": num_windows,
        "coverage": metadata["coverage"],
        "availability_span": metadata["availability_span"],
        "context_composition": {
            "unit": "context rows",
            "labels_read": ["context/labels.npy"]
            + (["test/labels.npy (authorized)"] if split == "test" else []),
            "unlabeled_context_share": unlabeled_total / total_rows if total_rows else None,
            "test_rows_as_context_note": (
                "Test rows inside a Train/Validation window are transform-only features used "
                "as unlabelled causal context (constitution I, amendment 1.1.0, condition d); "
                "their share is `context_partition_shares.test`."
            ),
            "by_target_family": by_family,
        },
        "test_access": access,
    }
    output = Path(output)
    path = output / f"sequence-report-{split}.json"
    write_json(path, report, overwrite=path.exists())
    return {
        "status": "reported",
        "split": split,
        "key": construction["key"],
        "history": construction["history"],
        "num_sequences": num_windows,
        "coverage_total": metadata["coverage"]["total"],
        "unlabeled_context_share": report["context_composition"]["unlabeled_context_share"],
        "output": str(path),
    }
