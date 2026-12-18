"""Chronological splits (global cuts or blocked segments) with disk-backed identities."""

import hashlib
import math
import re
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from ids_experiment.data.bulk import bulk_settings
from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.records import file_hash, hash_json, read_json, write_json

PARTITIONS = ("train", "validation", "test")
# A `gap` segment (feature 004) supplies no target to any partition: its flows are absent
# from the split index and only ever serve as unlabelled context (data/context.py).
GAP = "gap"
POSITIONS = (*PARTITIONS, GAP)


class SplitError(ExperimentError):
    def __init__(self, message):
        super().__init__("INVALID_TEMPORAL_SPLIT", message, ExitCode.DATA)


STRATEGIES = ("global_temporal_fraction_v1", "blocked_temporal_segments_v1")


def _validate_strategy(strategy, fractions, segment_seconds, pattern):
    if strategy not in STRATEGIES:
        raise SplitError("Unknown split strategy")
    if strategy == "global_temporal_fraction_v1":
        if (
            len(fractions) != 3
            or any(not math.isfinite(v) or v <= 0 for v in fractions)
            or (not math.isclose(sum(fractions), 1.0, abs_tol=1e-12))
        ):
            raise SplitError("Split requires three positive fractions summing to one")
        return
    if type(segment_seconds) is not int or segment_seconds < 1:
        raise SplitError("Blocked split requires a positive integer segment length")
    if (
        not isinstance(pattern, (list, tuple))
        or len(pattern) < 3
        or any(entry not in POSITIONS for entry in pattern)
        or not set(PARTITIONS) <= set(pattern)
    ):
        raise SplitError("Blocked split pattern must name every partition at least once")
    if GAP in pattern:
        for index, current in enumerate(pattern):
            following = pattern[(index + 1) % len(pattern)]
            if {current, following} & {"validation", "test"} and "train" in (current, following):
                raise SplitError(
                    "An embargo pattern must separate Train from Validation/Test by a gap, "
                    "also between the last and the first positions (cyclic pattern, MR-303)"
                )


HEX64 = re.compile(r"[0-9a-f]{64}")
# Rows per `executemany` batch, and between two progress lines of a 63 M-row loop.
BATCH_ROWS = 100_000
PROGRESS_ROWS = 5_000_000


def progress(label, done):
    """A stderr heartbeat every PROGRESS_ROWS rows; never written inside a preparation."""
    if done and done % PROGRESS_ROWS == 0:
        print(f"{label}: {done:,} rows", file=sys.stderr, flush=True)


def _validated_rows(records):
    for count, item in enumerate(records, start=1):
        identity, source = item["flow_id"], item["source_hash"]
        row, rank = item["original_row"], item["availability_rank"]
        if (
            any(not isinstance(v, str) or not HEX64.fullmatch(v) for v in (identity, source))
            or any(type(v) is not int or not 0 <= v <= 2**63 - 1 for v in (row, rank))
            or any(
                not isinstance(item[k], str) or not item[k] for k in ("capture_id", "boundary_id")
            )
        ):
            raise SplitError("Invalid flow identity, availability, or boundary")
        progress("raw index", count)
        yield identity, source, row, item["capture_id"], item["boundary_id"], rank


def build_raw_index(records, path):
    """Validate flow identities and load them into a temporary chronological SQLite index.

    The uniqueness constraints are indexes built *after* the rows are in: declared inline,
    every insertion updated a B-tree keyed by a SHA-256 hex id, i.e. a random page, and at
    63 M flows that index outgrew any cache (feature 005). Sorting once enforces the same
    constraints -- a duplicate id or source row still fails with `IntegrityError` -- and
    this database is temporary, so its layout is not part of any identity.
    """
    raw = bulk_settings(sqlite3.connect(path))
    raw.execute(
        "CREATE TABLE raw (id TEXT, source TEXT, row_num INTEGER, "
        "capture TEXT, boundary TEXT, rank INTEGER)"
    )
    raw.executemany("INSERT INTO raw VALUES (?,?,?,?,?,?)", _validated_rows(records))
    raw.execute("CREATE UNIQUE INDEX raw_ids ON raw(id)")
    raw.execute("CREATE UNIQUE INDEX raw_rows ON raw(source,row_num)")
    raw.execute("CREATE INDEX chronological ON raw(rank,id)")
    return raw


def iter_admitted_order(rows):
    """Prefix each `(identity, source, original, capture, boundary, rank, ...)` row with `origin`.

    `rows` must already be in admitted (rank, id) order. `origin` numbers the origin blocks
    exactly as `create_split` labels them: it increments whenever the (source, capture,
    boundary) key changes along that order, so any other consumer (the context store) sees
    the same `block-<origin>` identities.
    """
    previous, origin = None, -1
    for row in rows:
        key = (row[1], row[3], row[4])
        if key != previous:
            origin += 1
        previous = key
        yield (origin, *row)


def create_split(
    records,
    output,
    *,
    strategy="global_temporal_fraction_v1",
    fractions=(0.7, 0.15, 0.15),
    segment_seconds=None,
    pattern=None,
    inventory_hash=None,
    evidence_hash=None,
    units_per_second=1,
):
    """Assign every flow to exactly one partition from its admitted availability rank.

    `global_temporal_fraction_v1`: cumulative cuts over the global order (Train precedes
    Validation precedes Test), retreating to the start of an exactly tied group.
    `blocked_temporal_segments_v1`: within each origin block (source, capture, boundary),
    contiguous segments of `segment_seconds` seconds follow `pattern` cyclically from the
    block's first rank. A partition is a function of the rank alone, so a simultaneity
    group can never be divided, and windows still never cross a partition or origin block.

    `units_per_second` is how many rank units make one second (1 for the 2017 method, whose
    ranks are whole seconds; 1_000_000 for the microsecond ranks of the corrected 2018
    source). With the default the manifest is byte-identical to the feature 004 one.
    """
    _validate_strategy(strategy, fractions, segment_seconds, pattern)
    if type(units_per_second) is not int or units_per_second < 1:
        raise SplitError("units_per_second must be a positive integer")
    segment_units = None if segment_seconds is None else segment_seconds * units_per_second
    blocked = strategy == "blocked_temporal_segments_v1"
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    db_path = output / "split-index.sqlite"
    if db_path.exists():
        raise FileExistsError(db_path)
    try:
        with TemporaryDirectory(prefix="ids-split-") as temporary:
            with build_raw_index(records, Path(temporary) / "raw.sqlite") as raw:
                count = raw.execute("SELECT COUNT(*) FROM raw").fetchone()[0]
                if count == 0:
                    raise SplitError("Empty or insufficient source")
                nominal, cuts, first_ranks = None, None, {}
                if blocked:
                    first_ranks = {
                        (source, capture, boundary): first
                        for source, capture, boundary, first in raw.execute(
                            "SELECT source, capture, boundary, MIN(rank) FROM raw "
                            "GROUP BY source, capture, boundary"
                        )
                    }
                else:
                    nominal = [math.floor(count * sum(fractions[:i])) for i in (1, 2)]
                    cuts = []
                    for cut in nominal:
                        rank_row = raw.execute(
                            "SELECT rank FROM raw ORDER BY rank,id LIMIT 1 OFFSET ?", (cut,)
                        ).fetchone()
                        if rank_row is None:
                            raise SplitError("Empty or insufficient source")
                        actual = raw.execute(
                            "SELECT COUNT(*) FROM raw WHERE rank < ?", (rank_row[0],)
                        ).fetchone()[0]
                        cuts.append(actual)
                    if not 0 < cuts[0] < cuts[1] < count:
                        raise SplitError("Temporal cuts produce an empty partition")
                with sqlite3.connect(db_path) as destination:
                    # Same schema, same rows in the same order and the same transaction:
                    # the bytes of this file are pinned (`split_hash`), the speed is not.
                    bulk_settings(destination)
                    destination.execute(
                        "CREATE TABLE flows (split TEXT, position INTEGER, "
                        "flow_id TEXT UNIQUE, source_hash TEXT, original_row INTEGER, "
                        "capture_id TEXT, boundary_id TEXT, availability_rank INTEGER, "
                        "block_id TEXT, PRIMARY KEY(split,position))"
                    )
                    counts = dict.fromkeys(PARTITIONS, 0)
                    hashers = {name: hashlib.sha256() for name in PARTITIONS}
                    blocks = {name: [] for name in PARTITIONS}
                    origin_fragments = {}
                    segment_runs = 0
                    previous_segment = None
                    embargo = blocked and GAP in pattern
                    segment_counts = dict.fromkeys(POSITIONS if embargo else PARTITIONS, 0)
                    seen_segments = set()
                    # Per origin block, only when the pattern declares gaps: discarded
                    # segments/flows and the identity of the block (never a label).
                    gaps = {}
                    pending = []
                    for global_index, row in enumerate(
                        iter_admitted_order(raw.execute("SELECT * FROM raw ORDER BY rank,id"))
                    ):
                        origin, identity, source, original, capture, boundary, rank = row
                        key = (source, capture, boundary)
                        if blocked:
                            segment = (rank - first_ranks[key]) // segment_units
                            split = pattern[segment % len(pattern)]
                            if (origin, segment) != previous_segment:
                                if (key, segment) not in seen_segments:
                                    seen_segments.add((key, segment))
                                    segment_counts[split] += 1
                                    if split == GAP:
                                        gaps.setdefault(origin, _gap_record(origin, key))[
                                            "gap_segments"
                                        ] += 1
                                if previous_segment is None or (
                                    previous_segment[0] != origin
                                    or pattern[previous_segment[1] % len(pattern)] != split
                                ):
                                    segment_runs += 1
                                previous_segment = (origin, segment)
                            if split == GAP:
                                gaps.setdefault(origin, _gap_record(origin, key))
                                gaps[origin]["gap_flows"] += 1
                                continue  # never a target: absent from the index
                            block_id = f"block-{origin:08d}-s{segment_runs:06d}-{split}"
                        else:
                            split = PARTITIONS[
                                0 if global_index < cuts[0] else 1 if global_index < cuts[1] else 2
                            ]
                            block_id = f"block-{origin:08d}-{split}"
                        position = counts[split]
                        if not blocks[split] or blocks[split][-1]["block_id"] != block_id:
                            block = {
                                "block_id": block_id,
                                "origin_block_id": f"block-{origin:08d}",
                                "source_hash": source,
                                "capture_id": capture,
                                "boundary_id": boundary,
                                "split": split,
                                "start": position,
                                "end": position,
                                "fragmented_by_split": False,
                            }
                            blocks[split].append(block)
                            origin_fragments.setdefault(origin, []).append(block)
                        blocks[split][-1]["end"] = position + 1
                        pending.append(
                            (
                                split,
                                position,
                                identity,
                                source,
                                original,
                                capture,
                                boundary,
                                rank,
                                block_id,
                            )
                        )
                        if len(pending) == BATCH_ROWS:
                            destination.executemany(_INSERT_FLOW, pending)
                            pending.clear()
                        counts[split] += 1
                        hashers[split].update(identity.encode("ascii") + b"\n")
                        progress("split index", global_index + 1)
                    if pending:
                        destination.executemany(_INSERT_FLOW, pending)
                    for fragments in origin_fragments.values():
                        for block in fragments:
                            block["fragmented_by_split"] = len(fragments) > 1
                            block["num_flows"] = block["end"] - block["start"]
                    if blocked and any(counts[name] == 0 for name in PARTITIONS):
                        raise SplitError("Temporal segments leave a partition empty")
                    empty_by_origin = {}
                    if embargo:
                        # A partition missing in one file is permitted (short file); the
                        # empty-in-the-whole-set case was refused just above.
                        for origin, fragments in origin_fragments.items():
                            present = {block["split"] for block in fragments}
                            missing = [name for name in PARTITIONS if name not in present]
                            if missing:
                                empty_by_origin[f"block-{origin:08d}"] = missing
                        for record in gaps.values():
                            record["empty_partitions"] = empty_by_origin.get(
                                record["origin_block_id"], []
                            )
                    destination.execute(
                        "CREATE UNIQUE INDEX source_rows ON flows(source_hash,original_row)"
                    )
                    destination.commit()
                    destination.execute("VACUUM")
                groups = _simultaneity(raw, cuts)
        manifest = {
            "schema_version": 1,
            "strategy": strategy,
            "fractions": None if blocked else list(fractions),
            "segment_seconds": segment_seconds if blocked else None,
            "pattern": list(pattern) if blocked else None,
            "segments_per_partition": segment_counts if blocked else None,
            "fractions_observed": {name: counts[name] / count for name in PARTITIONS},
            "num_flows": count,
            "nominal_cuts": nominal,
            "effective_cuts": cuts,
            "inventory_hash": inventory_hash,
            "evidence_hash": evidence_hash,
            "counts": counts,
            "blocks": blocks,
            "partition_hashes": {key: value.hexdigest() for key, value in hashers.items()},
            "index_path": db_path.name,
            "index_sha256": file_hash(db_path),
            **groups,
        }
        if embargo:
            by_origin = [gaps[origin] for origin in sorted(gaps)]
            manifest["embargo"] = {
                "gap_segments": sum(item["gap_segments"] for item in by_origin),
                "gap_flows": sum(item["gap_flows"] for item in by_origin),
                "by_origin_block": by_origin,
            }
            manifest["empty_partitions_by_origin_block"] = empty_by_origin
        if units_per_second != 1:
            # Declared only for non-second ranks so that every existing manifest keeps its
            # bytes and hash; readers treat an absent field as one second per unit.
            manifest["rank_unit_seconds"] = 1 / units_per_second
        manifest["split_hash"] = hash_json(manifest)
        write_json(output / "split.json", manifest)
        return manifest
    except (sqlite3.Error, KeyError, TypeError, OverflowError) as exc:
        raise SplitError("Flow records cannot form a valid temporal split") from exc


_INSERT_FLOW = "INSERT INTO flows VALUES (?,?,?,?,?,?,?,?,?)"


def _gap_record(origin, key):
    return {
        "origin_block_id": f"block-{origin:08d}",
        "source_hash": key[0],
        "capture_id": key[1],
        "boundary_id": key[2],
        "gap_segments": 0,
        "gap_flows": 0,
        "empty_partitions": [],
    }


def _simultaneity(raw, cuts):
    """Exact-tie statistics of the admitted order; ranks equal => simultaneous group.

    Nothing here moves a cut: the values only make visible what `create_split` already
    enforced (a cut retreats to the start of the group it would otherwise divide).
    """
    total, largest = raw.execute(
        "SELECT COUNT(*), MAX(n) FROM (SELECT rank, COUNT(*) AS n FROM raw GROUP BY rank)"
    ).fetchone()
    at_cuts = None if cuts is None else []
    for cut in cuts or ():
        rank = raw.execute(
            "SELECT rank FROM raw ORDER BY rank,id LIMIT 1 OFFSET ?", (cut,)
        ).fetchone()
        at_cuts.append(
            raw.execute("SELECT COUNT(*) FROM raw WHERE rank=?", (rank[0],)).fetchone()[0]
        )
    boundaries = []
    for (capture,) in raw.execute(
        "SELECT capture FROM raw GROUP BY capture HAVING COUNT(DISTINCT source) > 1 ORDER BY capture"
    ):
        spans = raw.execute(
            "SELECT source, MIN(rank), MAX(rank) FROM raw WHERE capture=? "
            "GROUP BY source ORDER BY MIN(rank), source",
            (capture,),
        ).fetchall()
        worst = 0
        for previous, following in zip(spans, spans[1:], strict=False):
            worst = max(worst, previous[2] - following[1])
        boundaries.append(
            {"capture_day": capture, "files": [s[0] for s in spans], "overlap_seconds": worst}
        )
    return {
        "order_key": ["capture_day", "local_start_epoch_seconds", "flow_id"],
        "simultaneity_groups": total,
        "largest_group": largest,
        "groups_at_cuts": at_cuts,
        "same_day_boundaries": boundaries,
    }


def rank_unit_seconds(manifest):
    """Seconds per rank unit declared by a split manifest (1 when absent: 2017 ranks)."""
    return float(manifest.get("rank_unit_seconds", 1))


def load_split(root):
    root = Path(root)
    manifest = read_json(root / "split.json")
    digest = manifest.get("split_hash")
    if (
        manifest.get("schema_version") != 1
        or (hash_json({k: v for k, v in manifest.items() if k != "split_hash"}) != digest)
        or manifest.get("index_path") != "split-index.sqlite"
        or (file_hash(root / "split-index.sqlite") != manifest["index_sha256"])
    ):
        raise SplitError("Split manifest or index integrity failure")
    return manifest


@contextmanager
def open_index(root):
    path = Path(root).resolve() / "split-index.sqlite"
    if path.is_symlink() or not path.is_file():
        raise SplitError("Missing or invalid split index")
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
    finally:
        connection.close()


def iter_partition(root, partition):
    if partition not in PARTITIONS:
        raise SplitError("Unknown partition")
    with open_index(root) as connection:
        for row in connection.execute(
            "SELECT * FROM flows WHERE split=? ORDER BY position", (partition,)
        ):
            yield dict(row)
