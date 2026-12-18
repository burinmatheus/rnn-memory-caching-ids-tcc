"""Portable identity of a preparation: the same partitions on any machine hash the same.

`split_hash` and `preparation_hash` are not portable: the first covers the bytes of a SQLite
file (whose header records the library that wrote it), the second embeds a random
`preparation_id`. What a reconstruction has to reproduce is the *content*: partition
membership, block boundaries, embargo discards, the preprocessing state and the context
store. Feature 004 computed this inside `scripts/record_embargo_reconstruction.py`; feature
005 moves it here (`preparation-identity` command) so the Colab runtime can write the
reconstruction record on the first build and verify it on every later build (SC-402).

Composition and coverage read Train and Validation labels only: Test labels stay behind
the frozen-protocol gate and never enter an identity record.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from ids_experiment.data.acquisition import SourceError
from ids_experiment.data.preparation import verify_prepared
from ids_experiment.data.split import load_split, rank_unit_seconds
from ids_experiment.experiments.records import hash_json, read_json, write_json

IDENTITY_FIELDS = (
    "strategy",
    "segment_seconds",
    "rank_unit_seconds",
    "pattern",
    "counts",
    "partition_hashes",
    "inventory_hash",
    "evidence_hash",
    "label_map_hash",
    "simultaneity_groups",
    "largest_group",
    "blocks_sha256",
    "embargo",
    "segments_per_partition",
    "preprocessing_hash",
    "feature_names_sha256",
    "context_store",
)


def legacy_split_identity(manifest):
    """The feature 004 `portable_split_identity` formula (split manifest only), kept so the
    versioned 2017 reconstruction records stay verifiable by the code that reads them."""
    identity = {
        "strategy": manifest["strategy"],
        "segment_seconds": manifest["segment_seconds"],
        "pattern": manifest["pattern"],
        "counts": manifest["counts"],
        "partition_hashes": manifest["partition_hashes"],
        "inventory_hash": manifest["inventory_hash"],
        "evidence_hash": manifest["evidence_hash"],
        "simultaneity_groups": manifest["simultaneity_groups"],
        "largest_group": manifest["largest_group"],
        "blocks_sha256": hash_json(manifest["blocks"]),
        "embargo": {
            "gap_segments": manifest["embargo"]["gap_segments"],
            "gap_flows": manifest["embargo"]["gap_flows"],
        },
        "segments_per_partition": manifest["segments_per_partition"],
    }
    identity["portable_identity_sha256"] = hash_json(identity)
    return identity


def portable_identity(prepared_dir):
    """Platform-independent identity of a verified preparation (data-model §4)."""
    root = Path(prepared_dir)
    prepared = verify_prepared(root)
    manifest = load_split(root)
    embargo = manifest.get("embargo") or {}
    context = prepared.get("context_store") or {"available": False}
    identity = {
        "strategy": manifest["strategy"],
        "segment_seconds": manifest.get("segment_seconds"),
        "rank_unit_seconds": rank_unit_seconds(manifest),
        "pattern": manifest.get("pattern"),
        "counts": manifest["counts"],
        "partition_hashes": manifest["partition_hashes"],
        "inventory_hash": manifest["inventory_hash"],
        "evidence_hash": manifest["evidence_hash"],
        "label_map_hash": prepared.get("label_map_hash"),
        "simultaneity_groups": manifest["simultaneity_groups"],
        "largest_group": manifest["largest_group"],
        "blocks_sha256": hash_json(manifest["blocks"]),
        "embargo": {
            "gap_segments": embargo.get("gap_segments"),
            "gap_flows": embargo.get("gap_flows"),
        },
        "segments_per_partition": manifest.get("segments_per_partition"),
        "preprocessing_hash": prepared["preprocessing_hash"],
        "feature_names_sha256": hash_json(prepared["feature_names"]),
        "context_store": (
            {
                "features_sha256": context["features_sha256"],
                "index_sha256": context["index_sha256"],
                "labels_sha256": context["labels_sha256"],
                "keys_sha256": context.get("keys_sha256"),
            }
            if context.get("available")
            else {"available": False}
        ),
    }
    identity["portable_identity_sha256"] = hash_json(identity)
    return identity


def composition(prepared_dir):
    """Family counts of Train and Validation only (their labels are readable by design)."""
    root = Path(prepared_dir)
    result = {}
    for name in ("train", "validation"):
        labels = np.load(root / name / "labels.npy", mmap_mode="r", allow_pickle=False)
        families = np.load(root / name / "families.npy", mmap_mode="r", allow_pickle=False)
        registry = read_json(root / name / "families.json")["codes"]
        codes, counts = np.unique(np.asarray(families), return_counts=True)
        entry = {
            "flows": int(len(labels)),
            "positives": int(np.asarray(labels).sum()),
            "by_family": {registry[int(c)]: int(n) for c, n in zip(codes, counts, strict=True)},
        }
        attempted_path = root / name / "attempted.npy"
        if attempted_path.exists():
            attempted = np.asarray(np.load(attempted_path, mmap_mode="r", allow_pickle=False))
            entry["attempted"] = {
                "flows": int((attempted >= 0).sum()),
                "by_category": {
                    str(int(c)): int(n)
                    for c, n in zip(
                        *np.unique(attempted[attempted >= 0], return_counts=True), strict=True
                    )
                },
            }
        result[name] = entry
    return result


def coverage_by_construction(config, prepared_dir):
    """Targets with a valid window per family and partition, for destination_host and global.

    Train and Validation only; the destination construction is the SC-403 gate input.
    """
    from ids_experiment.data.sequences import TrainingInputs

    data = config.to_dict()
    sequence = data["sequence"]
    result = {}
    for key in ("destination_host", "global"):
        inputs = TrainingInputs.load(
            prepared_dir,
            length=sequence["length"],
            stride=sequence["stride"],
            train_stride=sequence["train_stride"],
            key=key,
            history=sequence.get("history", "file"),
        )
        result[key] = {
            name: dataset.index.to_dict().get("coverage")
            for name, dataset in (("train", inputs.train), ("validation", inputs.validation))
        }
    return result


def reconstruction_record(prepared_dir, *, config=None, environment=None, timing=None, task=None):
    """The versioned record a first construction writes and later constructions verify."""
    root = Path(prepared_dir)
    prepared = read_json(root / "prepared.json")
    record = {
        "schema_version": 2,
        "task": task,
        "recorded_at": datetime.now(UTC).isoformat(),
        "preparation_id_first": prepared["preparation_id"],
        "portable_identity": portable_identity(root),
        "composition_train_validation_only": composition(root),
        "no_test_label_statistics": True,
        "environment": environment,
        "timing": timing,
        "second_run": None,
    }
    if config is not None:
        record["config"] = str(getattr(config, "path", "") or "")
        record["coverage_by_construction"] = coverage_by_construction(config, root)
    return record


def write_reconstruction_record(path, record):
    path = Path(path)
    if path.exists():
        raise SourceError(f"{path} already exists; reconstruction records are never overwritten")
    write_json(path, record)
    return path


def compare_reconstruction_record(path, prepared_dir):
    """Fields of the recorded identity that the preparation at `prepared_dir` contradicts."""
    record = read_json(path)
    expected = record["portable_identity"]
    actual = portable_identity(prepared_dir)
    differences = [
        field
        for field in (*IDENTITY_FIELDS, "portable_identity_sha256")
        if expected.get(field) != actual.get(field)
    ]
    return {
        "identical": not differences,
        "differences": differences,
        "expected_sha256": expected.get("portable_identity_sha256"),
        "actual_sha256": actual["portable_identity_sha256"],
    }


def append_second_run(path, prepared_dir, *, environment=None, timing=None):
    """Record a verified second construction inside the reconstruction record (SC-402)."""
    path = Path(path)
    outcome = compare_reconstruction_record(path, prepared_dir)
    if not outcome["identical"]:
        raise SourceError(
            "The reconstructed preparation differs from the recorded identity: "
            + json.dumps(outcome["differences"])
        )
    record = read_json(path)
    record["second_run"] = {
        "recorded_at": datetime.now(UTC).isoformat(),
        "preparation_id": read_json(Path(prepared_dir) / "prepared.json")["preparation_id"],
        "identical": True,
        "environment": environment,
        "timing": timing,
    }
    write_json(path, record, overwrite=True)
    return record
