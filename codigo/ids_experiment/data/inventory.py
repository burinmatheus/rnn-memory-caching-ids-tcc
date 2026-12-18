"""Source inventories: byte-derived facts plus researcher-declared provenance, per dataset.

An inventory certifies nothing: it measures hashes, encodings, row counts and headers and
records the provenance the researcher declares (acquisition date, channel, archive hash).
The audit re-reads every file and decides the admission separately. Feature 002 wrote the
CICIDS2017 inventory through `scripts/build_source_inventory.py`; feature 005 moves the
logic here and adds the corrected CSE-CIC-IDS2018 preset (`inventory` CLI command).
"""

import re
from datetime import datetime
from pathlib import Path

import numpy as np

from ids_experiment.data.acquisition import (
    SourceError,
    csv_headers,
    discover_csvs,
    inspect_csv,
    iter_csv,
)
from ids_experiment.data.schema import expected_header, normalize_headers
from ids_experiment.experiments.records import hash_json

CICIDS2018_FILES = (
    "csv/Wednesday-14-02-2018.csv",
    "csv/Thursday-15-02-2018.csv",
    "csv/Friday-16-02-2018.csv",
    "csv/Tuesday-20-02-2018.csv",
    "csv/Wednesday-21-02-2018.csv",
    "csv/Thursday-22-02-2018.csv",
    "csv/Friday-23-02-2018.csv",
    "csv/Wednesday-28-02-2018.csv",
    "csv/Thursday-01-03-2018.csv",
    "csv/Friday-02-03-2018.csv",
)
DATASET_PRESETS = {
    "cicids2017": {
        "dataset_name": "CICIDS2017",
        "institution": "Canadian Institute for Cybersecurity, University of New Brunswick",
        "official_page": "https://www.unb.ca/cic/datasets/ids-2017.html",
        "variants": ("MachineLearningCSV", "GeneratedLabelledFlows"),
        "encodings": ("utf-8-sig", "cp1252"),
        "expected_files": None,  # declared per call through capture days
        "capture_id_from_name": None,
        "count_duplicates": False,  # the versioned 2017 inventory predates this field
        "download_url": None,
        "correction": None,
        "source_version_reason": "The origin publishes no version; identity is by file hashes",
    },
    "cicids2018_improved": {
        "dataset_name": "CSE-CIC-IDS2018",
        "institution": (
            "Communications Security Establishment and Canadian Institute for Cybersecurity"
        ),
        "official_page": "https://www.unb.ca/cic/datasets/ids-2018.html",
        "variants": ("DistriNet_CNS2022_improved",),
        # utf-8-sig reads plain UTF-8 and BOM-prefixed files alike (as the 2017 inventory).
        "encodings": ("utf-8-sig",),
        "expected_files": CICIDS2018_FILES,
        "count_duplicates": True,
        "capture_id_from_name": re.compile(r"^[A-Za-z]+-(\d{2})-(\d{2})-(\d{4})\.csv$"),
        "download_url": (
            "https://intrusion-detection.distrinet-research.be/CNS2022/Datasets/"
            "CSECICIDS2018_improved.zip"
        ),
        "correction": {
            "authors": "Lisa Liu, Gints Engelen, Timothy Lynar, Daryl Essam, Wouter Joosen",
            "paper": (
                "Error Prevalence in NIDS datasets: A Case Study on CIC-IDS-2017 and "
                "CSE-CIC-IDS-2018"
            ),
            "venue": "IEEE Conference on Communications and Network Security (CNS) 2022",
            "page": "https://intrusion-detection.distrinet-research.be/CNS2022/",
            "labelling_code": "https://github.com/GintsEngelen/CNS2022_Code",
        },
        "source_version_reason": (
            "The corrected release publishes no version number; identity is by the archive "
            "and file hashes plus the server's Last-Modified date"
        ),
    },
}
DEFAULT_SCHEMA = {
    "cicids2017": "cicids2017_numeric_v2",
    "cicids2018_improved": "cicids2018_improved_v1",
}


def detect_encoding(path, encodings):
    """Strict decode with the encodings the preset admits; ambiguity is an error."""
    data = Path(path).read_bytes()
    for encoding in encodings:
        try:
            data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if encoding == "cp1252" and b"\x96" not in data:
            raise SourceError("cp1252 was decodable but nothing distinguishes it from UTF-8")
        return encoding
    raise SourceError(f"{Path(path).name} matches none of the admitted encodings {encodings}")


def capture_id_from_name(preset, name):
    """`<Weekday>-DD-MM-YYYY.csv` -> `YYYY-MM-DD`; the day is verified later by the audit."""
    match = preset["capture_id_from_name"].match(name)
    if match is None:
        raise SourceError(f"{name} does not follow the <Weekday>-DD-MM-YYYY.csv naming")
    day, month, year = match.groups()
    try:
        return datetime(int(year), int(month), int(day)).date().isoformat()
    except ValueError as exc:
        raise SourceError(f"{name} does not carry a valid date") from exc


PAIR = ("flow id", "timestamp")


def duplicate_flow_rows(path, *, encoding, schema, chunk_rows=100000):
    """Rows whose (Flow ID, Timestamp) pair repeats inside the file: counted, never removed."""
    seen, duplicates = set(), 0
    if any(name not in csv_headers(path, encoding=encoding, schema=schema) for name in PAIR):
        return None
    for chunk in iter_csv(
        path, chunk_rows=chunk_rows, encoding=encoding, schema=schema, columns=PAIR
    ):
        for pair in zip(chunk["flow id"].astype(str), chunk["timestamp"].astype(str), strict=True):
            if pair in seen:
                duplicates += 1
            else:
                seen.add(pair)
    return duplicates


def build_inventory(
    dataset,
    root,
    *,
    variant,
    obtained_at,
    acquisition_channel,
    researcher_confirmed,
    schema=None,
    archive=None,
    capture_days=None,
    selection_kind="full",
    chunk_rows=100000,
):
    """Measure the CSVs under `root` and assemble the inventory record (not written here).

    `archive` is `{path_hint, sha256, size_bytes, md5?}` declared by the caller. For the
    2018 preset the capture day comes from the file name and the header must equal the
    exporter's; for 2017 the caller declares `capture_days` per relative path (feature 002).
    """
    if dataset not in DATASET_PRESETS:
        raise SourceError(f"Unknown dataset preset {dataset!r}")
    preset = DATASET_PRESETS[dataset]
    if variant not in preset["variants"]:
        raise SourceError(f"{variant!r} is not a variant of {dataset}")
    schema = schema or DEFAULT_SCHEMA[dataset]
    obtained = datetime.fromisoformat(obtained_at)
    if obtained.utcoffset() is None:
        raise SourceError("obtained_at requires an explicit UTC offset")
    if not isinstance(researcher_confirmed, bool):
        raise SourceError("researcher_confirmed must be a boolean")
    root = Path(root)
    files = discover_csvs(root)
    pinned = expected_header(schema)
    capture_days = dict(capture_days or {})
    records = []
    for path in files:
        relative = path.relative_to(root).as_posix()
        if preset["capture_id_from_name"] is not None:
            capture_days[relative] = capture_id_from_name(preset, path.name)
        elif relative not in capture_days:
            raise SourceError(f"No capture day declared for {relative}")
        encoding = detect_encoding(path, preset["encodings"])
        info = inspect_csv(path, encoding=encoding, schema=schema, chunk_rows=chunk_rows)
        if pinned is not None and info["schema"] != list(normalize_headers(pinned, schema=schema)):
            raise SourceError(
                f"{relative}: header differs from the {schema} exporter header", "INVALID_SCHEMA"
            )
        record = {
            "path": relative,
            "sha256": info["sha256"],
            "size_bytes": info["size_bytes"],
            "encoding": encoding,
            "rows": info["rows"],
            "rows_blank_trailing": info["rows_blank_trailing"],
            "schema": info["schema"],
            "capture_id": capture_days[relative],
            "boundary_id": path.name,
            "completeness_evidence": (
                f"{info['rows']} data rows measured from the bytes"
                + (
                    f"; {info['rows_blank_trailing']} trailing blank rows discarded"
                    if info["rows_blank_trailing"]
                    else ""
                )
            ),
        }
        if preset["count_duplicates"]:
            duplicates = duplicate_flow_rows(
                path, encoding=encoding, schema=schema, chunk_rows=chunk_rows
            )
            record["duplicate_flow_rows"] = duplicates
            if duplicates:
                record["completeness_evidence"] += (
                    f"; {duplicates} duplicate (Flow ID, Timestamp) rows counted, none removed"
                )
        records.append(record)
    extra = set(capture_days) - {item["path"] for item in records}
    if extra:
        raise SourceError(f"Capture days name files that are not present: {sorted(extra)}")
    if preset["expected_files"] is not None:
        missing = set(preset["expected_files"]) - {item["path"] for item in records}
        if missing:
            raise SourceError(f"Expected source files are missing: {sorted(missing)}")
    records.sort(key=lambda item: item["path"])
    inventory = {
        "schema_version": 1,
        "dataset_name": preset["dataset_name"],
        "dataset_variant": variant,
        "institution": preset["institution"],
        "official_page": preset["official_page"],
        "source_version": None,
        "source_version_reason": preset["source_version_reason"],
        "obtained_at": obtained_at,
        "acquisition_channel": acquisition_channel,
        "researcher_confirmed": researcher_confirmed,
        "archive": archive or {"path_hint": None, "sha256": None, "md5": None, "size_bytes": None},
        "selection_kind": selection_kind,
        "selected_files": records,
    }
    if preset["correction"] is not None:
        inventory["correction"] = preset["correction"]
    if preset["download_url"] is not None:
        inventory["download_url"] = preset["download_url"]
    inventory["inventory_hash"] = hash_json(inventory)
    return inventory


def excluded_row_ranges(record):
    """Declared, inclusive `[start, end]` data-row ranges of an inventoried file, or `[]`.

    Row indices are 0-based over data rows (the header is not a row), the same numbering
    `flow_id` and `original_row` use. An exclusion is a researcher declaration, never a
    measurement: `audit` re-reads the bytes and refuses one that covers any row it could
    have admitted, so the only rows it can ever remove are those that already contradict
    their file's capture day (feature 005, T450).
    """
    declared = record.get("excluded_rows")
    if declared is None:
        return []
    rows = record.get("rows")
    if (
        not isinstance(declared, dict)
        or set(declared) != {"ranges", "count", "reason"}
        or not isinstance(declared["reason"], str)
        or not declared["reason"].strip()
        or not isinstance(declared["ranges"], list)
        or not declared["ranges"]
    ):
        raise SourceError("A row exclusion needs ranges, a count and a documented reason")
    ranges = []
    for item in declared["ranges"]:
        if (
            not isinstance(item, list)
            or len(item) != 2
            or any(type(value) is not int for value in item)
            or not 0 <= item[0] <= item[1]
            or (isinstance(rows, int) and item[1] >= rows)
        ):
            raise SourceError("Row exclusion ranges must be inclusive index pairs inside the file")
        ranges.append((item[0], item[1]))
    ranges.sort()
    if any(
        previous[1] >= following[0] for previous, following in zip(ranges, ranges[1:], strict=False)
    ):
        raise SourceError("Row exclusion ranges overlap")
    if declared["count"] != sum(end - start + 1 for start, end in ranges):
        raise SourceError("Declared exclusion count differs from its ranges")
    return ranges


def excluded_row_mask(index, ranges):
    """Boolean mask of the positions of `index` that fall inside any declared range."""
    values = np.asarray(index)
    mask = np.zeros(len(values), dtype=bool)
    for start, end in ranges:
        mask |= (values >= start) & (values <= end)
    return mask
