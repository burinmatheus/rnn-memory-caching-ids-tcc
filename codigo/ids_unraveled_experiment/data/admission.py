"""Admission of the Unraveled subnet captures (research.md R-03 to R-05, R-09; contracts/admission.md).

Two passes over the acquired files, both through `read_csv` with an explicit `usecols`:
1. the identity columns (addresses, ports, protocol and first-seen timestamps): temporal
   evidence, flows without an internal endpoint, inter-subnet duplicates, order, continuity
   blocks and host codes;
2. the 61 retained features, written at their admitted positions.

No label column is ever requested, so none is ever parsed. The admitted arrays are what every
later step reads; `admission.json` seals them (`admission_hash`).
"""

import csv
import os
import shutil
import tempfile
from pathlib import Path

import numpy as np
import pandas

from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    file_hash,
    hash_json,
    write_json,
)
from ids_unraveled_experiment.config import (
    CAPTURES,
    EXCLUDED_COLUMNS,
    HEADER,
    INTERNAL_PREFIX,
    LABEL_COLUMNS,
    RETAINED_COLUMNS,
    SUBNET_OF_CAPTURE,
    UnraveledError,
)
from ids_unraveled_experiment.data.acquisition import acquired_files, read_inventory, verify_files

# The only CSV reader of the admission: tests replace it to prove no label is requested.
read_csv = pandas.read_csv

ADMISSION = "admission.json"
EVIDENCE = "temporal-evidence.json"
ARRAYS = "arrays"
FIRST_SEEN = "bidirectional_first_seen_ms"
SRC2DST_FIRST_SEEN = "src2dst_first_seen_ms"
FIVE_TUPLE = ("src_ip", "dst_ip", "src_port", "dst_port", "protocol")
IDENTITY = (*FIVE_TUPLE, FIRST_SEEN, SRC2DST_FIRST_SEEN)
INTEGERS = ("src_port", "dst_port", "protocol", FIRST_SEEN, SRC2DST_FIRST_SEEN)
# Integers are parsed as float64 and must be finite and integral: `443` and `443.0` are the same
# port, and millisecond timestamps (< 2**53) stay exact. An empty value fails the parse.
IDENTITY_TYPES = {"src_ip": str, "dst_ip": str, **dict.fromkeys(INTEGERS, "float64")}
EXCLUSION_REASONS = {
    "identifier_or_infrastructure": (
        "id",
        "src_ip",
        "src_mac",
        "src_oui",
        "src_port",
        "dst_ip",
        "dst_mac",
        "dst_oui",
        "vlan_id",
        "tunnel_id",
    ),
    "absolute_timestamp": tuple(name for name in EXCLUDED_COLUMNS if name.endswith("_seen_ms")),
    "layer7_text": (
        "application_name",
        "application_category_name",
        "application_is_guessed",
        "requested_server_name",
        "client_fingerprint",
        "server_fingerprint",
        "user_agent",
        "content_type",
    ),
}
ORDER_KEY = [FIRST_SEEN, SRC2DST_FIRST_SEEN, "capture", "relative_path", "original_row"]
# Array name -> dtype; every one is aligned with the admitted positions.
ARRAY_TYPES = {
    "first_seen": "int64",
    "capture": "int8",
    "file": "int16",
    "row": "int64",
    "block": "int32",
    "src_host": "int32",
    "dst_host": "int32",
    "features": "float64",
}
_REASONS = {name: reason for reason, names in EXCLUSION_REASONS.items() for name in names}


def _header(path):
    with Path(path).open(newline="", encoding="utf-8") as stream:
        return next(csv.reader(stream), [])


def check_header(path):
    found = _header(path)
    if found != list(HEADER):
        if len(found) != len(HEADER):
            detail = f"{len(found)} columns instead of {len(HEADER)}"
        else:
            index = next(i for i, (a, b) in enumerate(zip(found, HEADER, strict=True)) if a != b)
            detail = f"column {index + 1} is {found[index]!r}, expected {HEADER[index]!r}"
        raise UnraveledError("SCHEMA_MISMATCH", f"{Path(path).name}: {detail}")


def _chunks(path, columns, chunk_rows, **options):
    """Chunks of exactly `columns` (pandas returns `usecols` in file order)."""
    if any(name in LABEL_COLUMNS for name in columns):
        raise AssertionError("The admission never requests a label column")
    try:
        for frame in read_csv(
            path, usecols=list(columns), chunksize=chunk_rows, engine="c", **options
        ):
            yield frame[list(columns)]
    except ValueError as exc:
        raise UnraveledError(
            "SCHEMA_MISMATCH", f"{Path(path).name}: unreadable values ({exc})"
        ) from None


def _identity(path, chunk_rows):
    """Identity columns of one file and its temporal evidence (no label column)."""
    parts = {name: [] for name in IDENTITY}
    for frame in _chunks(
        path, IDENTITY, chunk_rows, dtype=IDENTITY_TYPES, keep_default_na=False, na_filter=False
    ):
        for name in IDENTITY:
            parts[name].append(frame[name].to_numpy())
    columns = {
        name: np.concatenate(values) if values else np.empty(0, dtype=object)
        for name, values in parts.items()
    }
    for name in INTEGERS:
        values = np.asarray(columns[name], dtype=np.float64)
        if not (np.isfinite(values).all() and (values == np.floor(values)).all()):
            raise UnraveledError("SCHEMA_MISMATCH", f"{Path(path).name}: non-integral {name}")
        columns[name] = values.astype(np.int64)
    first = columns[FIRST_SEEN]
    rows = len(first)
    evidence = {
        "rows": rows,
        "first_seen_min_ms": int(first.min()) if rows else None,
        "first_seen_max_ms": int(first.max()) if rows else None,
        "out_of_order_fraction": float((np.diff(first) < 0).mean()) if rows > 1 else 0.0,
        "src2dst_first_seen_differs": int((columns[SRC2DST_FIRST_SEEN] != first).sum()),
    }
    return columns, evidence


def _subnet(addresses):
    """`a.b.c.` for an internal IPv4 address, '' otherwise."""
    series = pandas.Series(addresses, dtype=object)
    inside = series.str.startswith(INTERNAL_PREFIX).to_numpy(dtype=bool)
    prefix = series.str.rsplit(".", n=1).str[0] + "."
    return np.where(inside, prefix.to_numpy(dtype=object), ""), inside


def _duplicates(columns, capture_subnet, keep, tolerance_ms, subnets):
    """Destination-side copies of inter-subnet flows (contract rule 2): indices to drop.

    A copy is a row whose internal source belongs to another admitted subnet; it is dropped
    when the source subnet's capture has the same five-tuple within `tolerance_ms` (nearest
    first-seen). The rule reads no label.
    """
    src_subnet, src_internal = _subnet(columns["src_ip"])
    candidate = (
        keep & src_internal & (src_subnet != capture_subnet) & np.isin(src_subnet, list(subnets))
    )
    origin = keep & src_internal & (src_subnet == capture_subnet)
    if not candidate.any() or not origin.any():
        return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.int64)
    codes, _ = pandas.factorize(
        np.concatenate([columns["src_ip"], columns["dst_ip"]]), use_na_sentinel=False
    )
    total = len(columns["src_ip"])
    frame = pandas.DataFrame(
        {
            "first": columns[FIRST_SEEN],
            "src": codes[:total],
            "dst": codes[total:],
            "src_port": columns["src_port"],
            "dst_port": columns["dst_port"],
            "protocol": columns["protocol"],
            "index": np.arange(total, dtype=np.int64),
        }
    )
    by = ["src", "dst", "src_port", "dst_port", "protocol"]
    left = frame[candidate].sort_values(["first", "index"], kind="stable")
    right = (
        frame[origin]
        .rename(columns={"index": "match"})
        .sort_values(["first", "match"], kind="stable")
    )
    matched = pandas.merge_asof(
        left,
        right,
        on="first",
        by=by,
        tolerance=int(tolerance_ms),
        direction="nearest",
        allow_exact_matches=True,
    )
    found = matched["match"].notna().to_numpy()
    return (
        matched["index"].to_numpy(dtype=np.int64)[found],
        matched["match"].to_numpy()[found].astype(np.int64),
    )


def _continuity(files, evidence, gap_seconds):
    """Per capture: the gaps between consecutive files, and the global block boundaries.

    A block never contains a period in which some admitted capture is absent: a gap longer
    than `gap_seconds` closes the block just after the capture's last flow and opens another
    at its restart, and the first and last flows of every capture are boundaries as well. The
    flows of the hole (seen through the other captures) form their own block.
    """
    captures, points = {}, set()
    for capture in sorted({item["capture"] for item in files}, key=CAPTURES.index):
        spans = sorted(
            (
                evidence[item["relative_path"]]["first_seen_min_ms"],
                evidence[item["relative_path"]]["first_seen_max_ms"],
                item["relative_path"],
            )
            for item in files
            if item["capture"] == capture and evidence[item["relative_path"]]["rows"]
        )
        if spans:
            points.update((spans[0][0], max(span[1] for span in spans) + 1))
        gaps, covered = [], None
        for previous, following in zip(spans, spans[1:], strict=False):
            covered = max(previous[1], covered or previous[1])
            gap_ms = following[0] - covered
            breaks = gap_ms > gap_seconds * 1000
            if breaks:
                points.update((covered + 1, following[0]))
            gaps.append(
                {
                    "from": previous[2],
                    "to": following[2],
                    "gap_seconds": gap_ms / 1000,
                    "opens_block": breaks,
                }
            )
        captures[capture] = {"files": [span[2] for span in spans], "gaps": gaps}
    return captures, sorted(points)


def assign_blocks(first_seen, breakpoints):
    """Dense block ids (0, 1, ...) of the admitted flows, in time order."""
    raw = np.searchsorted(np.array(breakpoints, dtype=np.int64), first_seen, side="right")
    _, dense = np.unique(raw, return_inverse=True)
    return dense.astype(np.int64)


def _hash_array(path):
    return file_hash(path)


def _save(directory, name, values):
    path = directory / ARRAYS / f"{name}.npy"
    np.save(path, np.ascontiguousarray(values, dtype=ARRAY_TYPES[name]), allow_pickle=False)
    return path


def admission_profile_hash(config):
    data = config.to_dict()
    return hash_json({"source": data["source"], "admission": data["admission"]})


def admit(config, source, output):
    """Admit the acquired subnet captures into `output`; returns the sealed record."""
    source, output = Path(source), Path(output)
    profile_hash = admission_profile_hash(config)
    inventory = read_inventory(source, config["source"])
    if (output / ADMISSION).exists():
        existing = read_admission(output)
        if (
            existing["profile_hash"] != profile_hash
            or existing["source_identity"] != inventory["source_identity"]
        ):
            raise UnraveledError(
                "ADMISSION_IDENTITY_MISMATCH", "The output holds another admission"
            )
        return {**existing, "status": "existing"}
    if output.exists():
        raise FileExistsError(output)
    verify_files(source, inventory)
    settings = config["admission"]
    chunk_rows = settings["chunk_rows"]
    files = sorted(
        acquired_files(inventory),
        key=lambda item: (CAPTURES.index(item["capture"]), item["relative_path"]),
    )
    for item in files:
        check_header(source / item["relative_path"])
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output.name}.partial-", dir=output.parent))
    try:
        record = _admit(config, source, staging, files, inventory, profile_hash, chunk_rows)
        os.rename(staging, output)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return {**record, "status": "admitted"}


def _admit(config, source, staging, files, inventory, profile_hash, chunk_rows):
    settings = config["admission"]
    (staging / ARRAYS).mkdir()
    # Pass 1: identity columns of every file.
    parts, evidence, file_codes, rows = [], {}, [], []
    for code, item in enumerate(files):
        columns, stats = _identity(source / item["relative_path"], chunk_rows)
        stats.update(capture=item["capture"], sha256=item["sha256"])
        evidence[item["relative_path"]] = stats
        parts.append(columns)
        file_codes.append(np.full(stats["rows"], code, dtype=np.int16))
        rows.append(np.arange(stats["rows"], dtype=np.int64))
    columns = {name: np.concatenate([part[name] for part in parts]) for name in IDENTITY}
    file_index, row_index = np.concatenate(file_codes), np.concatenate(rows)
    capture_of_file = np.array([CAPTURES.index(item["capture"]) for item in files], np.int8)
    capture_code = capture_of_file[file_index]
    capture_subnet = np.array([SUBNET_OF_CAPTURE[item["capture"]] for item in files], object)[
        file_index
    ]
    src_internal = pandas.Series(columns["src_ip"]).str.startswith(INTERNAL_PREFIX).to_numpy()
    dst_internal = pandas.Series(columns["dst_ip"]).str.startswith(INTERNAL_PREFIX).to_numpy()
    keep = src_internal | dst_internal
    without_internal = ~keep
    subnets = {SUBNET_OF_CAPTURE[item["capture"]] for item in files}
    dropped, matched = _duplicates(
        columns, capture_subnet, keep, settings["dedup_tolerance_ms"], subnets
    )
    keep[dropped] = False
    pairs = {}
    for copy, origin in zip(dropped, matched, strict=True):
        key = f"{CAPTURES[capture_code[origin]]}->{CAPTURES[capture_code[copy]]}"
        pairs[key] = pairs.get(key, 0) + 1
    # Order (contract rule 3): first-seen, src2dst first-seen, capture, file path, row. The
    # file codes follow (capture, path), so the file code is the capture-then-path key.
    kept = np.flatnonzero(keep)
    order = kept[
        np.lexsort(
            (
                row_index[kept],
                file_index[kept],
                columns[SRC2DST_FIRST_SEEN][kept],
                columns[FIRST_SEEN][kept],
            )
        )
    ]
    first_seen = columns[FIRST_SEEN][order]
    captures, breakpoints = _continuity(
        files, evidence, config["admission"]["continuity_gap_seconds"]
    )
    block = assign_blocks(first_seen, breakpoints)
    count = len(order)
    if count == 0:
        raise UnraveledError("INSUFFICIENT_TARGETS", "No flow survives the admission")
    # Internal hosts: codes over the sorted addresses (never model inputs).
    src, dst = columns["src_ip"][order], columns["dst_ip"][order]
    src_inside, dst_inside = src_internal[order], dst_internal[order]
    hosts = np.unique(np.concatenate([src[src_inside], dst[dst_inside]]).astype(str))
    src_host = np.full(count, -1, dtype=np.int64)
    dst_host = np.full(count, -1, dtype=np.int64)
    src_host[src_inside] = np.searchsorted(hosts, src[src_inside].astype(str))
    dst_host[dst_inside] = np.searchsorted(hosts, dst[dst_inside].astype(str))
    file_order, row_order = file_index[order], row_index[order]
    paths = {
        "first_seen": _save(staging, "first_seen", first_seen),
        "capture": _save(staging, "capture", capture_code[order]),
        "file": _save(staging, "file", file_order),
        "row": _save(staging, "row", row_order),
        "block": _save(staging, "block", block),
        "src_host": _save(staging, "src_host", src_host),
        "dst_host": _save(staging, "dst_host", dst_host),
    }
    del columns, parts
    # Pass 2: the retained features, scattered to their admitted positions.
    features_path = staging / ARRAYS / "features.npy"
    features = np.lib.format.open_memmap(
        features_path, mode="w+", dtype=np.float64, shape=(count, len(RETAINED_COLUMNS))
    )
    written = 0  # every admitted position is written exactly once (checked below)
    for code, item in enumerate(files):
        positions = np.full(evidence[item["relative_path"]]["rows"], -1, dtype=np.int64)
        mine = np.flatnonzero(file_order == code)
        positions[row_order[mine]] = mine
        start = 0
        for frame in _chunks(
            source / item["relative_path"],
            RETAINED_COLUMNS,
            chunk_rows,
            dtype=dict.fromkeys(RETAINED_COLUMNS, "float64"),
        ):
            targets = positions[start : start + len(frame)]
            start += len(frame)
            inside = targets >= 0
            features[targets[inside]] = frame.to_numpy(dtype=np.float64)[inside]
            written += int(inside.sum())
        if start != len(positions):
            raise UnraveledError("SCHEMA_MISMATCH", f"Row count changed: {item['relative_path']}")
    features.flush()
    del features
    if written != count:
        raise UnraveledError("SCHEMA_MISMATCH", "Not every admitted flow received its features")
    paths["features"] = features_path
    blocks = []
    for index in range(int(block.max()) + 1):
        inside = first_seen[block == index]
        blocks.append(
            {
                "block": index,
                "flows": int(len(inside)),
                "first_seen_min_ms": int(inside.min()) if len(inside) else None,
                "first_seen_max_ms": int(inside.max()) if len(inside) else None,
            }
        )
    temporal = _sealed(
        {
            "schema_version": 1,
            "source_identity": inventory["source_identity"],
            "continuity_gap_seconds": settings["continuity_gap_seconds"],
            "files": evidence,
            "captures": captures,
            "breakpoints_ms": breakpoints,
            "blocks": blocks,
            "labels_read": False,
        },
        "evidence_hash",
    )
    write_json(staging / EVIDENCE, temporal)
    by_capture = {}
    for code, capture in enumerate(CAPTURES):
        mine = capture_code == code
        if not mine.any() and capture not in {item["capture"] for item in files}:
            continue
        by_capture[capture] = {
            "rows_read": int(mine.sum()),
            "without_internal_endpoint": int((mine & without_internal).sum()),
            "duplicates_removed": int(np.isin(np.flatnonzero(mine), dropped).sum()),
            "admitted": int((capture_code[order] == code).sum()),
        }
    record = _sealed(
        {
            "schema_version": 1,
            "profile_hash": profile_hash,
            # The content identity of the source; the inventory hash also seals when it was
            # acquired, which is not part of what is admitted.
            "source_identity": inventory["source_identity"],
            "evidence_hash": temporal["evidence_hash"],
            "files": [
                {
                    "index": code,
                    "relative_path": item["relative_path"],
                    "capture": item["capture"],
                    "day": item["day"],
                    "sha256": item["sha256"],
                    "rows": evidence[item["relative_path"]]["rows"],
                }
                for code, item in enumerate(files)
            ],
            "counts": {
                "rows_read": int(len(file_index)),
                "without_internal_endpoint": int(without_internal.sum()),
                "duplicates_removed": int(len(dropped)),
                "duplicates_by_pair": dict(sorted(pairs.items())),
                "admitted": count,
                "by_capture": by_capture,
            },
            "columns": {
                "retained": list(RETAINED_COLUMNS),
                "excluded": {name: _REASONS[name] for name in EXCLUDED_COLUMNS},
                "identity_only": list(IDENTITY),
                "labels": list(LABEL_COLUMNS),
                "labels_read": False,
            },
            "order_key": ORDER_KEY,
            "dedup": {
                "five_tuple": list(FIVE_TUPLE),
                "tolerance_ms": settings["dedup_tolerance_ms"],
                "kept_copy": "source_subnet_capture",
            },
            "hosts": hosts.tolist(),
            "blocks": blocks,
            "arrays": {
                name: {
                    "path": f"{ARRAYS}/{name}.npy",
                    "dtype": ARRAY_TYPES[name],
                    "sha256": _hash_array(path),
                }
                for name, path in paths.items()
            },
        },
        "admission_hash",
    )
    write_json(staging / ADMISSION, record)
    return record


def read_admission(root):
    """The sealed admission record of `root` (integrity of the record, not of the arrays)."""
    path = Path(root) / ADMISSION
    if not path.exists():
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", f"No admission in {root}")
    return _read_sealed(path, "admission_hash")


def load_array(root, record, name, *, verify=True, mmap=True):
    """One admitted array, checked against its sha256 in `admission.json`."""
    entry = record["arrays"][name]
    path = Path(root) / entry["path"]
    if verify and file_hash(path) != entry["sha256"]:
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", f"Admitted array changed: {name}")
    values = np.load(path, mmap_mode="r" if mmap else None, allow_pickle=False)
    if str(values.dtype) != entry["dtype"]:
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", f"Unexpected dtype: {name}")
    return values
