"""Admission of the CTU-13 scenarios (research.md R-03, R-04, R-09; contracts/admission.md).

Every file is read once, row by row, with the standard CSV reader: a row must have exactly the
15 header fields (the lesson of feature 008, whose positional parse shifted labels in silence),
and the 15th field, `Label`, is dropped before anything looks at it. Per scenario:
- `StartTime` becomes microseconds, ports decimal or hexadecimal become integers, empty
  numerical fields become NaN and an unparsable one fails with `SCHEMA_MISMATCH`;
- flows without an endpoint in 147.32.0.0/16 are dropped (and counted);
- the flows are ordered by start time, then source row, and a gap longer than
  `continuity_gap_seconds` opens a continuity block; every scenario starts a block;
- hosts are (scenario, address): the same bot address in two scenarios is two hosts.

The admitted arrays are what every later step reads; `admission.json` seals them.
"""

import csv
import os
import shutil
import tempfile
from pathlib import Path

import numpy as np
import pandas

from ids_ctu13_experiment.config import (
    CATEGORICAL_COLUMNS,
    DERIVED_COLUMNS,
    EXCLUDED_COLUMNS,
    HEADER,
    INTERNAL_START,
    NUMERIC_COLUMNS,
    Ctu13Error,
)
from ids_ctu13_experiment.data.acquisition import read_inventory, verify_files
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    file_hash,
    hash_json,
    write_json,
)

ADMISSION = "admission.json"
EVIDENCE = "temporal-evidence.json"
ARRAYS = "arrays"
FIELDS = len(HEADER)
KEPT = FIELDS - 1  # every field but `Label`
COLUMN = {name: index for index, name in enumerate(HEADER[:KEPT])}
FEATURE_NAMES = (*NUMERIC_COLUMNS, *DERIVED_COLUMNS)
TIME_FORMAT = "%Y/%m/%d %H:%M:%S.%f"
REPORTED_GAP_SECONDS = 60
MAX_REPORTED_GAPS = 200
ARRAY_TYPES = {
    "scenario": "int8",
    "start_us": "int64",
    "row": "int64",
    "block": "int32",
    "src_host": "int32",
    "dst_host": "int32",
    "numeric": "float64",
    "categorical": "int32",
    "host_scenario": "int16",
    "host_address": "<U39",
}
ORDER_KEY = ["scenario", "StartTime", "source_row"]


def read_rows(path, chunk_rows):
    """Chunks of rows without their `Label` field; any row without 15 fields is refused."""
    name = Path(path).name
    try:
        with Path(path).open(newline="", encoding="utf-8") as stream:
            reader = csv.reader(stream)
            header = next(reader, None)
            if header is None or [field.strip() for field in header] != list(HEADER):
                raise Ctu13Error("SCHEMA_MISMATCH", f"{name}: unexpected header {header!r}")
            chunk = []
            for fields in reader:
                if len(fields) != FIELDS:
                    raise Ctu13Error(
                        "SCHEMA_MISMATCH",
                        f"{name}: line {reader.line_num} has {len(fields)} fields, not {FIELDS}",
                    )
                chunk.append(fields[:KEPT])
                if len(chunk) == chunk_rows:
                    yield chunk
                    chunk = []
            if chunk:
                yield chunk
    except UnicodeDecodeError as exc:
        raise Ctu13Error("SCHEMA_MISMATCH", f"{name}: not UTF-8 text ({exc})") from None


def _numbers(values, name, file):
    series = pandas.Series(values, dtype=object).str.strip()
    try:
        return pandas.to_numeric(series.replace("", np.nan), errors="raise").to_numpy(np.float64)
    except (ValueError, TypeError) as exc:
        raise Ctu13Error("SCHEMA_MISMATCH", f"{file}: unparsable {name} ({exc})") from None


def _ports(values, name, file):
    """Decimal or hexadecimal (`0x...`, Argus' ICMP type/code) ports; empty is NaN."""
    series = pandas.Series(values, dtype=object).str.strip()
    hexadecimal = series.str.lower().str.startswith("0x").to_numpy(dtype=bool)
    result = np.full(len(series), np.nan)
    if (~hexadecimal).any():
        result[~hexadecimal] = _numbers(series[~hexadecimal].to_numpy(), name, file)
    if hexadecimal.any():
        try:
            result[hexadecimal] = [int(value, 16) for value in series[hexadecimal]]
        except ValueError as exc:
            raise Ctu13Error("SCHEMA_MISMATCH", f"{file}: unparsable {name} ({exc})") from None
    return result


def _convert(chunk, file, dictionaries):
    """Arrays of one chunk; categorical values receive codes in order of first appearance."""
    columns = list(zip(*chunk, strict=True))
    try:
        start = pandas.to_datetime(
            pandas.Series(columns[COLUMN["StartTime"]]).str.strip(),
            format=TIME_FORMAT,
            errors="raise",
        )
    except (ValueError, TypeError) as exc:
        raise Ctu13Error("SCHEMA_MISMATCH", f"{file}: unparsable StartTime ({exc})") from None
    numeric = np.empty((len(chunk), len(FEATURE_NAMES)), dtype=np.float64)
    for index, name in enumerate(NUMERIC_COLUMNS):
        reader = _ports if name == "Dport" else _numbers
        numeric[:, index] = reader(np.asarray(columns[COLUMN[name]], dtype=object), name, file)
    total, source = NUMERIC_COLUMNS.index("TotBytes"), NUMERIC_COLUMNS.index("SrcBytes")
    numeric[:, len(NUMERIC_COLUMNS)] = numeric[:, total] - numeric[:, source]
    categorical = np.empty((len(chunk), len(CATEGORICAL_COLUMNS)), dtype=np.int32)
    for index, name in enumerate(CATEGORICAL_COLUMNS):
        values = pandas.Series(columns[COLUMN[name]], dtype=object).str.strip()
        local, uniques = pandas.factorize(values, use_na_sentinel=False)
        table = dictionaries[name]
        mapping = np.array([table.setdefault(value, len(table)) for value in uniques], np.int32)
        categorical[:, index] = mapping[local]
    return {
        "start_us": start.to_numpy(dtype="datetime64[us]").astype(np.int64),
        "src": np.asarray(columns[COLUMN["SrcAddr"]], dtype=object),
        "dst": np.asarray(columns[COLUMN["DstAddr"]], dtype=object),
        "numeric": numeric,
        "categorical": categorical,
    }


def _internal(addresses):
    return (
        pandas.Series(addresses, dtype=object)
        .str.strip()
        .str.startswith(INTERNAL_START)
        .to_numpy(dtype=bool)
    )


def _scenario(path, scenario, chunk_rows, gap_us, dictionaries):
    """The admitted flows of one scenario, ordered, with their temporal evidence."""
    parts = [_convert(chunk, path.name, dictionaries) for chunk in read_rows(path, chunk_rows)]
    if not parts:
        raise Ctu13Error("SCHEMA_MISMATCH", f"{path.name}: no data row")
    data = {key: np.concatenate([part[key] for part in parts]) for key in parts[0]}
    rows_read = len(data["start_us"])
    start = data["start_us"]
    src = pandas.Series(data["src"], dtype=object).str.strip().to_numpy(dtype=object)
    dst = pandas.Series(data["dst"], dtype=object).str.strip().to_numpy(dtype=object)
    src_inside, dst_inside = _internal(src), _internal(dst)
    keep = np.flatnonzero(src_inside | dst_inside)
    order = keep[np.lexsort((keep, start[keep]))]
    if not len(order):
        raise Ctu13Error("INSUFFICIENT_TARGETS", f"Scenario {scenario}: no internal flow")
    ordered = start[order]
    deltas = np.diff(ordered)
    breaks = np.flatnonzero(deltas > gap_us) + 1
    block = np.zeros(len(order), dtype=np.int64)
    block[breaks] = 1
    block = np.cumsum(block)
    reported = np.flatnonzero(deltas > REPORTED_GAP_SECONDS * 1_000_000)
    addresses = np.unique(
        np.concatenate([src[order][src_inside[order]], dst[order][dst_inside[order]]]).astype(str)
    )
    evidence = {
        "rows": int(rows_read),
        "fields_per_row": FIELDS,
        "start_min_us": int(start.min()),
        "start_max_us": int(start.max()),
        "out_of_order_fraction": float((np.diff(start) < 0).mean()) if rows_read > 1 else 0.0,
        "without_internal_endpoint": int(rows_read - len(keep)),
        "admitted": int(len(order)),
        "gaps_over_seconds": REPORTED_GAP_SECONDS,
        "gaps": [
            {
                "after_start_us": int(ordered[index]),
                "gap_seconds": float(deltas[index] / 1_000_000),
                "opens_block": bool(deltas[index] > gap_us),
            }
            for index in reported[:MAX_REPORTED_GAPS]
        ],
        "gaps_reported": int(len(reported)),
        "blocks": int(block[-1] + 1),
        "hosts": int(len(addresses)),
    }
    flows = {
        "start_us": ordered,
        "row": order.astype(np.int64),
        "block": block,
        "numeric": data["numeric"][order],
        "categorical": data["categorical"][order],
        "src": src[order],
        "dst": dst[order],
        "src_inside": src_inside[order],
        "dst_inside": dst_inside[order],
    }
    return flows, addresses, evidence


def admission_profile_hash(config):
    data = config.to_dict()
    return hash_json(
        {"source": data["source"], "scenarios": data["scenarios"], "admission": data["admission"]}
    )


def admit(config, source, output):
    """Admit the acquired scenarios into `output`; returns the sealed record."""
    source, output = Path(source), Path(output)
    profile_hash = admission_profile_hash(config)
    inventory = read_inventory(source, config["source"], config["scenarios"])
    if (output / ADMISSION).exists():
        existing = read_admission(output)
        if (
            existing["profile_hash"] != profile_hash
            or existing["source_identity"] != inventory["source_identity"]
        ):
            raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "The output holds another admission")
        return {**existing, "status": "existing"}
    if output.exists():
        raise FileExistsError(output)
    verify_files(source, inventory)
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output.name}.partial-", dir=output.parent))
    try:
        record = _admit(config, source, staging, inventory, profile_hash)
        os.rename(staging, output)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return {**record, "status": "admitted"}


def _save(directory, name, values):
    path = directory / ARRAYS / f"{name}.npy"
    np.save(path, np.ascontiguousarray(values, dtype=ARRAY_TYPES[name]), allow_pickle=False)
    return path


def _admit(config, source, staging, inventory, profile_hash):
    settings = config["admission"]
    gap_us = settings["continuity_gap_seconds"] * 1_000_000
    (staging / ARRAYS).mkdir()
    dictionaries = {name: {} for name in CATEGORICAL_COLUMNS}
    parts, evidence, host_scenario, host_address = {}, {}, [], []
    block_offset = 0
    for item in inventory["files"]:
        scenario = item["scenario"]
        flows, addresses, stats = _scenario(
            source / item["relative_path"], scenario, settings["chunk_rows"], gap_us, dictionaries
        )
        stats.update(name=item["name"], sha256=item["sha256"])
        evidence[str(scenario)] = stats
        base = len(host_address)
        host_scenario.extend([scenario] * len(addresses))
        host_address.extend(addresses.tolist())
        count = len(flows["start_us"])
        src_host = np.full(count, -1, dtype=np.int64)
        dst_host = np.full(count, -1, dtype=np.int64)
        inside = flows["src_inside"]
        src_host[inside] = base + np.searchsorted(addresses, flows["src"][inside].astype(str))
        inside = flows["dst_inside"]
        dst_host[inside] = base + np.searchsorted(addresses, flows["dst"][inside].astype(str))
        parts[scenario] = {
            "scenario": np.full(count, scenario, dtype=np.int64),
            "start_us": flows["start_us"],
            "row": flows["row"],
            "block": flows["block"] + block_offset,
            "src_host": src_host,
            "dst_host": dst_host,
            "numeric": flows["numeric"],
            "categorical": flows["categorical"],
        }
        block_offset += stats["blocks"]
    arrays = {
        name: np.concatenate([part[name] for part in parts.values()])
        for name in next(iter(parts.values()))
    }
    arrays["host_scenario"] = np.array(host_scenario, dtype=np.int64)
    arrays["host_address"] = np.array(host_address, dtype=ARRAY_TYPES["host_address"])
    del parts
    paths = {name: _save(staging, name, values) for name, values in arrays.items()}
    temporal = _sealed(
        {
            "schema_version": 1,
            "source_identity": inventory["source_identity"],
            "continuity_gap_seconds": settings["continuity_gap_seconds"],
            "scenarios": evidence,
            "labels_read": False,
        },
        "evidence_hash",
    )
    write_json(staging / EVIDENCE, temporal)
    count = len(arrays["start_us"])
    record = _sealed(
        {
            "schema_version": 1,
            "profile_hash": profile_hash,
            "source_identity": inventory["source_identity"],
            "evidence_hash": temporal["evidence_hash"],
            "files": [
                {
                    "scenario": item["scenario"],
                    "name": item["name"],
                    "relative_path": item["relative_path"],
                    "sha256": item["sha256"],
                    "rows": evidence[str(item["scenario"])]["rows"],
                }
                for item in inventory["files"]
            ],
            "counts": {
                "rows_read": sum(stats["rows"] for stats in evidence.values()),
                "without_internal_endpoint": sum(
                    stats["without_internal_endpoint"] for stats in evidence.values()
                ),
                "admitted": int(count),
                "hosts": len(host_address),
                "blocks": int(block_offset),
                "by_scenario": {
                    key: {
                        name: stats[name]
                        for name in (
                            "rows",
                            "without_internal_endpoint",
                            "admitted",
                            "hosts",
                            "blocks",
                        )
                    }
                    for key, stats in evidence.items()
                },
            },
            "columns": {
                "numeric": list(FEATURE_NAMES),
                "categorical": list(CATEGORICAL_COLUMNS),
                "excluded": dict(EXCLUDED_COLUMNS),
                "labels_read": False,
            },
            # Category values in order of first appearance (protocol, direction and state
            # names; never addresses).
            "dictionaries": {name: list(table) for name, table in dictionaries.items()},
            "order_key": ORDER_KEY,
            "arrays": {
                name: {
                    "path": f"{ARRAYS}/{name}.npy",
                    "dtype": ARRAY_TYPES[name],
                    "sha256": file_hash(path),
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
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", f"No admission in {root}")
    return _read_sealed(path, "admission_hash")


def load_array(root, record, name, *, verify=True, mmap=True):
    """One admitted array, checked against its sha256 in `admission.json`."""
    entry = record["arrays"][name]
    path = Path(root) / entry["path"]
    if verify and file_hash(path) != entry["sha256"]:
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", f"Admitted array changed: {name}")
    values = np.load(path, mmap_mode="r" if mmap else None, allow_pickle=False)
    if str(values.dtype) != entry["dtype"]:
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", f"Unexpected dtype: {name}")
    return values
