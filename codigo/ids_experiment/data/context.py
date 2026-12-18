"""Context store: every admitted flow of a preparation, in admitted order, keyed by entity.

Written by `prepare` only when the profile declares `sequence.history = file` (feature 004).
The store holds transform-only features of *all* flows of each origin block -- Train,
Validation, Test and gap -- so that a window can reach back through the history of the
same entity inside one file/capture/day regardless of which partition the earlier flows
fell into. Only the *target* of a window carries a label into training, selection or
evaluation; the store's own `labels.npy` is a diagnostic (`sequence-report`) that keeps −1
for Test permanently and is never opened by a dataset, the trainer or the class weight.

Entity keys are salted SHA-256 hashes (data/schema.py); no clear-text IP is ever written.
"""

import sqlite3
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from ids_experiment.data.acquisition import SourceError, iter_csv
from ids_experiment.data.audit import relative_artifact, source_context
from ids_experiment.data.bulk import bulk_settings, parallel_map
from ids_experiment.data.inventory import excluded_row_mask, excluded_row_ranges
from ids_experiment.data.schema import (
    encode_labels,
    entity_key,
    entity_key_column,
    entity_key_manifest,
    feature_names,
    numeric_features,
)
from ids_experiment.data.split import (
    BATCH_ROWS,
    GAP,
    PARTITIONS,
    POSITIONS,
    build_raw_index,
    iter_admitted_order,
    progress,
)
from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.records import file_hash, read_json, write_json

CONTEXT_DIRECTORY = "context"
PARTITION_CODES = {name: index for index, name in enumerate(POSITIONS)}
TEST_LABEL = -1
KEY_COLUMNS = {"destination_host": "destination_key", "source_host": "source_key"}


class ContextError(ExperimentError):
    def __init__(self, message):
        super().__init__("INVALID_SEQUENCES", message, ExitCode.DATA)


def _array(path, shape, dtype):
    path = Path(path)
    if path.exists():
        raise FileExistsError(path)
    return np.lib.format.open_memmap(path, mode="w+", dtype=dtype, shape=shape)


def _flush(array):
    array.flush()


def write_context_store(output, *, flow_records, data, inventory, state, input_names, workers=1):
    """Write `context/{index.sqlite,features.npy,labels.npy,keys.json}` under `output`.

    `flow_records` is the same metadata stream `create_split` consumed, so the admitted
    order and the origin-block numbering are reproduced by the shared split helpers.
    Returns the `prepared.json#context_store` record. `workers` processes transform one
    source file each (`data/bulk.py`); every flow still lands at its admitted position, so
    the arrays are the same bytes for any worker count.
    """
    output = Path(output)
    directory = output / CONTEXT_DIRECTORY
    if directory.exists():
        raise FileExistsError(directory)
    directory.mkdir(parents=False, exist_ok=False)
    schema = data["preprocessing"]["schema"]
    chunk_rows = data["preprocessing"]["chunk_rows"]
    with TemporaryDirectory(prefix="ids-context-", dir=output) as temporary:
        temporary = Path(temporary)
        raw_path = temporary / "raw.sqlite"
        with build_raw_index(flow_records, raw_path) as raw:
            raw.execute("ATTACH DATABASE ? AS split", (str(output / "split-index.sqlite"),))
            # Temporary: flow ids are unique by construction of `raw`, and the index that
            # re-proves it is built after the load, not updated at random per insertion.
            raw.execute(
                "CREATE TABLE ctx (position INTEGER PRIMARY KEY, flow_id TEXT, "
                "origin INTEGER, source_hash TEXT, original_row INTEGER, capture_id TEXT, "
                "boundary_id TEXT, availability_rank INTEGER, partition TEXT, "
                "partition_position INTEGER)"
            )
            ordered = raw.execute(
                "SELECT raw.id, raw.source, raw.row_num, raw.capture, raw.boundary, raw.rank, "
                "flows.split, flows.position FROM raw LEFT JOIN split.flows "
                "ON split.flows.flow_id = raw.id ORDER BY raw.rank, raw.id"
            )
            loaded = {"count": 0}

            def context_rows():
                for position, row in enumerate(iter_admitted_order(ordered)):
                    origin, identity, source, original, capture, boundary, rank, split, where = row
                    loaded["count"] = position + 1
                    progress("context order", position + 1)
                    yield (
                        position,
                        identity,
                        origin,
                        source,
                        original,
                        capture,
                        boundary,
                        rank,
                        GAP if split is None else split,
                        where,
                    )

            raw.executemany("INSERT INTO ctx VALUES (?,?,?,?,?,?,?,?,?,?)", context_rows())
            count = loaded["count"]
            raw.execute("CREATE UNIQUE INDEX ctx_ids ON ctx(flow_id)")
            raw.execute("CREATE INDEX ctx_rows ON ctx(source_hash, original_row)")
            raw.commit()
            if count == 0:
                raise ContextError("Empty source cannot form a context store")
            features = _array(
                directory / "features.npy", (count, len(state.feature_names)), np.float32
            )
            labels = _array(directory / "labels.npy", (count,), np.int8)
            keys = {
                name: np.zeros(count, dtype="S32") for name in ("destination_key", "source_key")
            }
            columns_used = dict.fromkeys(("destination_host", "source_host"))
            written = 0
            names = [item["path"] for item in inventory["selected_files"]]
            subset = "source_selection" in inventory
            with source_context(data["source"]["root"], names, allow_extra_files=subset) as (
                base,
                _,
            ):
                tasks = [
                    {
                        "record": record,
                        "path": str(relative_artifact(base, record["path"])),
                        "raw": str(raw_path),
                        "features": str(directory / "features.npy"),
                        "labels": str(directory / "labels.npy"),
                        "state": state,
                        "input_names": input_names,
                        "schema": schema,
                        "chunk_rows": chunk_rows,
                    }
                    for record in inventory["selected_files"]
                ]
                results = parallel_map(_write_context_file, tasks, workers)
                for index, (record, result) in enumerate(
                    zip(inventory["selected_files"], results, strict=True), start=1
                ):
                    for column_name, (positions, values) in result["keys"].items():
                        keys[column_name][positions] = values
                    # In file order, so the last file naming a column wins, as it always did.
                    columns_used.update(result["columns_used"])
                    written += result["written"]
                    print(
                        f"context features: {index}/{len(tasks)} {record['path']} "
                        f"{result['written']:,} flows",
                        file=sys.stderr,
                        flush=True,
                    )
            if written != count:
                raise SourceError("Context store rows do not cover the admitted flows")
            _flush(features)
            _flush(labels)
            del features, labels
            index_path = directory / "index.sqlite"
            with sqlite3.connect(index_path) as index:
                # Same schema, rows and order as ever: this file's hash is part of the
                # portable identity, so only settings that leave its bytes alone apply.
                bulk_settings(index)
                index.execute(
                    "CREATE TABLE context (position INTEGER PRIMARY KEY, flow_id TEXT UNIQUE, "
                    "origin_block_id TEXT, source_hash TEXT, capture_id TEXT, boundary_id TEXT, "
                    "availability_rank INTEGER, partition TEXT, partition_position INTEGER, "
                    "destination_key TEXT, source_key TEXT)"
                )
                cursor = raw.execute(
                    "SELECT position, flow_id, origin, source_hash, capture_id, boundary_id, "
                    "availability_rank, partition, partition_position FROM ctx ORDER BY position"
                )

                def index_rows():
                    for batch in iter(lambda: cursor.fetchmany(BATCH_ROWS), []):
                        start, end = batch[0][0], batch[-1][0] + 1
                        if end - start != len(batch):
                            raise ContextError("Context positions are not contiguous")
                        destinations = keys["destination_key"][start:end].tolist()
                        sources = keys["source_key"][start:end].tolist()
                        for row, destination, source in zip(
                            batch, destinations, sources, strict=True
                        ):
                            yield (
                                row[0],
                                row[1],
                                f"block-{row[2]:08d}",
                                row[3],
                                row[4],
                                row[5],
                                row[6],
                                row[7],
                                row[8],
                                _key_or_none(destination),
                                _key_or_none(source),
                            )
                        progress("context index", end)

                index.executemany(
                    "INSERT INTO context VALUES (?,?,?,?,?,?,?,?,?,?,?)", index_rows()
                )
                index.execute(
                    "CREATE INDEX by_destination ON context(origin_block_id, destination_key, position)"
                )
                index.execute(
                    "CREATE INDEX by_source ON context(origin_block_id, source_key, position)"
                )
                index.commit()
                # No VACUUM: this database is written once, in order, and indexed once, so
                # there are no free pages to reclaim -- and rebuilding it needs a second
                # full copy on disk at the worst possible moment, right after the features
                # of every admitted flow have already been written (a 63 M-flow source ran
                # a 157 GB runtime out of space here on 2026-09-26). Both SQLite files stay
                # byte-reproducible without it, which is what the portable identity needs.
    write_json(
        directory / "keys.json",
        {
            **entity_key_manifest(),
            "columns_used": columns_used,
            "available_keys": ["global"]
            + [name for name, column in columns_used.items() if column is not None],
            "partitions": list(POSITIONS),
            "test_label": TEST_LABEL,
        },
    )
    return {
        "available": True,
        "num_flows": count,
        "index_sha256": file_hash(directory / "index.sqlite"),
        "features_sha256": file_hash(directory / "features.npy"),
        "labels_sha256": file_hash(directory / "labels.npy"),
        "keys_ref": f"{CONTEXT_DIRECTORY}/keys.json",
        "keys_sha256": file_hash(directory / "keys.json"),
    }


def _write_context_file(task):
    """Transform one source file into the shared context arrays (a worker process).

    Runs in-process for a single worker. Writes features and labels straight into the
    memory-mapped arrays at the admitted positions of this file's flows -- disjoint from
    every other file's -- and returns the entity keys, which the parent assembles.
    """
    record, path, schema = task["record"], Path(task["path"]), task["schema"]
    state, input_names = task["state"], task["input_names"]
    features = np.load(task["features"], mmap_mode="r+")
    labels = np.load(task["labels"], mmap_mode="r+")
    keys = {column_name: ([], []) for column_name in KEY_COLUMNS.values()}
    columns_used = {}
    written = 0
    # Rows the admission excluded are not flows and have no context entry.
    ranges = excluded_row_ranges(record)
    connection = sqlite3.connect(Path(task["raw"]).as_uri() + "?mode=ro", uri=True)
    try:
        for chunk in iter_csv(
            path, chunk_rows=task["chunk_rows"], encoding=record["encoding"], schema=schema
        ):
            headers = list(chunk.columns)
            if feature_names(headers, schema=schema) != input_names:
                raise SourceError("Source feature order changed after admission")
            if ranges:
                chunk = chunk[~excluded_row_mask(chunk.index, ranges)]
                if chunk.empty:
                    continue
            start, end = int(chunk.index[0]), int(chunk.index[-1]) + 1
            rows = connection.execute(
                "SELECT position, original_row, partition FROM ctx "
                "WHERE source_hash=? AND original_row>=? AND original_row<?",
                (record["sha256"], start, end),
            ).fetchall()
            if len(rows) != len(chunk):
                raise SourceError("Admitted order no longer covers a source row")
            positions = np.array([row[0] for row in rows], dtype=np.int64)
            originals = [row[1] for row in rows]
            subset = chunk.loc[originals]
            values, _ = numeric_features(subset, input_names)
            features[positions] = state.transform(values, input_names)
            encoded = encode_labels(subset["label"], schema=schema)
            is_test = np.array([row[2] == "test" for row in rows])
            encoded[is_test] = TEST_LABEL
            labels[positions] = encoded
            for field_name, column_name in KEY_COLUMNS.items():
                column = entity_key_column(headers, field_name)
                if column is None:
                    continue
                columns_used[field_name] = column
                # Only the current chunk ever holds the clear-text values.
                keys[column_name][0].append(positions)
                keys[column_name][1].append(
                    np.array([entity_key(value) for value in subset[column].tolist()], dtype="S32")
                )
            written += len(rows)
    finally:
        connection.close()
    if file_hash(path) != record["sha256"]:
        raise SourceError("Source changed while writing the context store")
    features.flush()
    labels.flush()
    return {
        "written": written,
        "columns_used": columns_used,
        "keys": {
            column_name: (np.concatenate(positions), np.concatenate(values))
            for column_name, (positions, values) in keys.items()
            if positions
        },
    }


def _key_or_none(value):
    text = value.decode("ascii")
    return text or None


@contextmanager
def open_context_index(root):
    path = Path(root).resolve() / CONTEXT_DIRECTORY / "index.sqlite"
    if path.is_symlink() or not path.is_file():
        raise ContextError("Missing or invalid context index")
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        yield connection
    finally:
        connection.close()


@dataclass
class ContextStore:
    """Read-only view of a verified context store; arrays load once and are shared."""

    root: Path
    record: dict
    keys_manifest: dict
    num_flows: int
    partition: np.ndarray  # int8 codes over POSITIONS
    partition_position: np.ndarray  # int64, -1 for gap
    rank: np.ndarray  # int64 availability rank
    origin: np.ndarray  # int64 origin block number
    origin_block_ids: list
    _features: np.ndarray | None = field(default=None, repr=False)
    _lists: dict = field(default_factory=dict, repr=False)

    @property
    def index_sha256(self):
        return self.record["index_sha256"]

    @property
    def features(self):
        if self._features is None:
            self._features = np.load(
                self.root / CONTEXT_DIRECTORY / "features.npy", mmap_mode="r", allow_pickle=False
            )
            if self._features.ndim != 2 or len(self._features) != self.num_flows:
                raise ContextError("Context features do not match the context index")
            if self._features.dtype != np.float32:
                raise ContextError("Context features must be float32")
        return self._features

    def load_into_memory(self):
        """Optional runtime mitigation (R-09): one contiguous copy instead of page faults."""
        self._features = np.array(self.features, copy=True)

    def key_lists(self, key):
        """Positions grouped by (origin block, key value): `(order, starts, values)`.

        `order` is the permutation of positions sorted by (origin, key value, position);
        group `g` occupies `order[starts[g]:starts[g+1]]` and `values[g]` is its key value.
        With `key = global` the value is the origin block itself, so every group is one
        contiguous file/capture/day in admitted order.
        """
        if key in self._lists:
            return self._lists[key]
        if key == "global":
            values_per_flow = self.origin
            names = self.origin_block_ids
        else:
            column = KEY_COLUMNS.get(key)
            if column is None:
                raise ContextError(f"Unknown sequence key {key!r}")
            if key not in self.keys_manifest.get("available_keys", []):
                raise ContextError(
                    f"The preparation has no {key} column; the context store cannot key by it"
                )
            with open_context_index(self.root) as connection:
                raw = np.empty(self.num_flows, dtype="S32")
                cursor = connection.execute(
                    f"SELECT position, {column} FROM context ORDER BY position"
                )
                for batch in iter(lambda: cursor.fetchmany(200000), []):
                    positions = np.fromiter(
                        (row[0] for row in batch), dtype=np.int64, count=len(batch)
                    )
                    raw[positions] = np.array([row[1] or "" for row in batch], dtype="S32")
            if (raw == b"").any():
                raise ContextError("Context store has flows without an entity key")
            names, values_per_flow = np.unique(raw, return_inverse=True)
            names = [name.decode("ascii") for name in names]
        positions = np.arange(self.num_flows, dtype=np.int64)
        order = np.lexsort((positions, values_per_flow, self.origin))
        origin_sorted = self.origin[order]
        value_sorted = np.asarray(values_per_flow)[order]
        change = np.ones(self.num_flows, dtype=bool)
        change[1:] = (origin_sorted[1:] != origin_sorted[:-1]) | (
            value_sorted[1:] != value_sorted[:-1]
        )
        starts = np.flatnonzero(change)
        group_values = [names[int(value_sorted[start])] for start in starts]
        result = (order, np.append(starts, self.num_flows), group_values)
        self._lists[key] = result
        return result


def load_context_store(root, prepared=None, *, artifacts_verified=False):
    """Verify the store against `prepared.json#context_store` and load its index arrays.

    `artifacts_verified` is for callers that have just run `verify_prepared` on this `root`,
    which hashes these same files through `prepared.json#artifacts`: hashing the ~10 GB
    index again, in the same process, only repeated that work. The store's own digests must
    still agree with those artifacts.
    """
    root = Path(root)
    if prepared is None:
        prepared = read_json(root / "prepared.json")
    record = prepared.get("context_store") or {"available": False}
    if not record.get("available"):
        raise ContextError(
            "sequence.history = file requires a preparation with a context store "
            "(prepare with a profile declaring sequence.history = file)"
        )
    keys_path = relative_artifact(root, record["keys_ref"])
    checks = (
        (f"{CONTEXT_DIRECTORY}/index.sqlite", record["index_sha256"], "index.sqlite hash"),
        (f"{CONTEXT_DIRECTORY}/labels.npy", record["labels_sha256"], "labels.npy hash"),
        (record["keys_ref"], record.get("keys_sha256"), "keys manifest hash"),
    )
    artifacts = prepared.get("artifacts", {})
    for relative, expected, what in checks:
        if artifacts_verified:
            actual = artifacts.get(relative)
        else:
            actual = file_hash(keys_path if relative == record["keys_ref"] else root / relative)
        if actual is None or actual != expected:
            raise ContextError(f"Context store {what} mismatch")
    keys_manifest = read_json(keys_path)
    # features.npy is 780 MB on the real source; its hash is verified by `verify_prepared`
    # through `prepared.json#artifacts`, which every loader calls before reaching here.
    count = record["num_flows"]
    partition = np.empty(count, dtype=np.int8)
    partition_position = np.full(count, -1, dtype=np.int64)
    rank = np.empty(count, dtype=np.int64)
    origin = np.empty(count, dtype=np.int64)
    seen = 0
    with open_context_index(root) as connection:
        cursor = connection.execute(
            "SELECT position, partition, partition_position, availability_rank, "
            "CAST(substr(origin_block_id, 7) AS INTEGER) FROM context ORDER BY position"
        )
        for batch in iter(lambda: cursor.fetchmany(200000), []):
            positions = np.fromiter((row[0] for row in batch), dtype=np.int64, count=len(batch))
            if positions.max() >= count:
                raise ContextError("Context index exceeds its declared size")
            partition[positions] = [PARTITION_CODES[row[1]] for row in batch]
            partition_position[positions] = [-1 if row[2] is None else row[2] for row in batch]
            rank[positions] = [row[3] for row in batch]
            origin[positions] = [row[4] for row in batch]
            seen += len(batch)
    if seen != count:
        raise ContextError("Context index does not cover its declared flows")
    if not (np.diff(origin) >= 0).all():
        raise ContextError("Context positions are not ordered by origin block")
    origin_block_ids = [f"block-{index:08d}" for index in range(int(origin.max()) + 1)]
    gap_code = PARTITION_CODES[GAP]
    if ((partition == gap_code) != (partition_position < 0)).any():
        raise ContextError("Gap flows must be the only flows without a partition position")
    for name in PARTITIONS:
        code = PARTITION_CODES[name]
        expected = prepared["counts"][name]
        if int((partition == code).sum()) != expected:
            raise ContextError(f"Context store disagrees with the {name} partition size")
    return ContextStore(
        root=root,
        record=record,
        keys_manifest=keys_manifest,
        num_flows=count,
        partition=partition,
        partition_position=partition_position,
        rank=rank,
        origin=origin,
        origin_block_ids=origin_block_ids,
    )


def context_labels(root):
    """Diagnostic labels of the store (−1 for Test). Only `sequence-report` may call this."""
    return np.load(Path(root) / CONTEXT_DIRECTORY / "labels.npy", mmap_mode="r", allow_pickle=False)
