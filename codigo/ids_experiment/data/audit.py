"""Temporal admission separates byte integrity from methodological proof."""

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from ids_experiment.data.acquisition import (
    SourceError,
    csv_headers,
    discover_csvs,
    extract_zip,
    flow_id,
    inspect_csv,
    iter_csv,
)
from ids_experiment.data.inventory import (
    CICIDS2018_FILES,
    excluded_row_mask,
    excluded_row_ranges,
)
from ids_experiment.data.schema import (
    ATTEMPTED_COLUMN,
    auxiliary_label_columns,
    duplicate_positions,
    encode_attempted,
    encode_labels,
    feature_names,
)
from ids_experiment.data.synthetic import (
    METHOD_IDS,
    METHOD_VERSION,
    expected_source_hash,
    generation_parameters,
    method_id,
)
from ids_experiment.data.temporal import (
    METHOD_ID as START_TIMESTAMP_METHOD,
)
from ids_experiment.data.temporal import (
    METHOD_VERSION as START_TIMESTAMP_VERSION,
)
from ids_experiment.data.temporal import (
    RESOLUTIONS,
    UNITS_PER_SECOND,
    UTC_CLOCK,
    UTC_START_TIMESTAMP_METHOD,
    availability_rank,
    availability_rank_micro,
    capture_day,
    capture_site_clock,
    in_plausible_range,
    parse_local_start,
    parse_utc_start,
    units_per_second,
)
from ids_experiment.errors import ExperimentError
from ids_experiment.experiments.records import file_hash, hash_json, read_json

SHA256 = re.compile(r"[0-9a-f]{64}")
ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
REAL_VARIANTS = ("MachineLearningCSV", "GeneratedLabelledFlows")
# Real datasets the audit admits (feature 005 adds the corrected CSE-CIC-IDS2018).
REAL_DATASETS = {
    "cicids2017": {"dataset_name": "CICIDS2017", "variants": REAL_VARIANTS},
    "cicids2018_improved": {
        "dataset_name": "CSE-CIC-IDS2018",
        "variants": ("DistriNet_CNS2022_improved",),
    },
}
ATTEMPTED_POLICIES = ("attack_same_family",)
STRUCTURAL_CODES = {
    "BLANK_ROWS_MISMATCH",
    "DUPLICATE_COLUMN_DIFFERS",
    "TIMESTAMP_PARSE_FAILED",
    "RAW_HOUR_OUT_OF_12H_CLOCK",
    "INVALID_LABEL",  # label outside the registry or the label map (feature 005)
    "INVALID_SCHEMA",
}
CIC_FULL_FILES = {
    "Monday-WorkingHours.pcap_ISCX.csv",
    "Tuesday-WorkingHours.pcap_ISCX.csv",
    "Wednesday-workingHours.pcap_ISCX.csv",
    "Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv",
    "Thursday-WorkingHours-Afternoon-Infilteration.pcap_ISCX.csv",
    "Friday-WorkingHours-Morning.pcap_ISCX.csv",
    "Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv",
    "Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv",
}


def relative_artifact(directory, reference):
    if not isinstance(reference, str) or not reference or "\\" in reference:
        raise SourceError("Invalid relative artifact reference")
    part = Path(reference)
    if part.is_absolute() or ".." in part.parts or ":" in reference:
        raise SourceError("Artifact reference escapes its directory")
    base = Path(directory).resolve()
    target = base / part
    if not target.resolve().is_relative_to(base) or any(
        (base.joinpath(*part.parts[:i])).is_symlink() for i in range(1, len(part.parts) + 1)
    ):
        raise SourceError("Artifact reference follows a symlink or escapes its directory")
    return target


def _strings(value):
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) and bool(item.strip()) for item in value)
    )


def _hashes(value, expected):
    return (
        _strings(value)
        and len(set(value)) == len(value)
        and all(SHA256.fullmatch(item) for item in value)
        and set(value) == set(expected)
    )


def _version(record):
    if (
        not isinstance(record, dict)
        or type(record.get("schema_version")) is not int
        or (record["schema_version"] != 1)
    ):
        raise SourceError("Unsupported record schema version")


def _self_hash(record, key):
    digest = record.get(key)
    if (
        not isinstance(digest, str)
        or not SHA256.fullmatch(digest)
        or (hash_json({k: v for k, v in record.items() if k != key}) != digest)
    ):
        raise SourceError(f"Invalid {key}")


@contextmanager
def source_context(root, expected_files, *, allow_extra_files=False):
    """Archives remain immutable; each inspection uses a fresh extraction."""
    root = Path(root)
    if root.is_file() and root.suffix.lower() == ".zip" and not root.is_symlink():
        original_hash = file_hash(root)
        with TemporaryDirectory(prefix="ids-source-") as temporary:
            base = Path(temporary) / "extracted"
            extract_zip(root, base)
            files = discover_csvs(
                base, expected_files=expected_files, allow_extra_files=allow_extra_files
            )
            yield base, files
            if file_hash(root) != original_hash:
                raise SourceError("Source archive changed during inspection")
    else:
        files = discover_csvs(
            root, expected_files=expected_files, allow_extra_files=allow_extra_files
        )
        yield (root if root.is_dir() else root.parent).resolve(), [p.resolve() for p in files]


def validate_order_manifest(manifest, *, directory, expected_ids, source_hashes):
    """Disk-backed coverage check; valid ranks alone NEVER certify causality."""
    result = {
        "structurally_valid": False,
        "causal_order_proven": False,
        "matches_constructed_ranks": False,
        "checks": [],
        "reasons": [],
    }
    try:
        _version(manifest)
        required = {
            "schema_version",
            "source_file_hashes",
            "order_path",
            "order_sha256",
            "method_id",
            "method_version",
            "evidence_refs",
        }
        if set(manifest) != required or not _hashes(manifest["source_file_hashes"], source_hashes):
            raise SourceError("Order manifest fields or source bindings are invalid")
        if not all(
            isinstance(manifest[k], str) and manifest[k].strip()
            for k in ("method_id", "method_version")
        ) or not _strings(manifest["evidence_refs"]):
            raise SourceError("Order manifest requires a versioned method and references")
        path = relative_artifact(directory, manifest["order_path"])
        before = file_hash(path)
        if before != manifest["order_sha256"]:
            raise SourceError("Order JSONL hash mismatch")
        with TemporaryDirectory(prefix="ids-order-") as temporary:
            with sqlite3.connect(Path(temporary) / "coverage.sqlite") as connection:
                connection.execute("CREATE TABLE expected (id TEXT PRIMARY KEY, rank INTEGER)")
                connection.execute("CREATE TABLE actual (id TEXT PRIMARY KEY, rank INTEGER)")
                connection.executemany("INSERT INTO expected VALUES (?, ?)", expected_ids)
                pending = []
                with path.open(encoding="utf-8") as stream:
                    for line in stream:
                        if not line.endswith("\n"):
                            raise SourceError("Truncated order JSONL")
                        pairs = json.loads(line, object_pairs_hook=list)
                        if not isinstance(pairs, list) or len(pairs) != 2:
                            raise SourceError("Invalid order record")
                        item = dict(pairs)
                        identity, rank = item.get("flow_id"), item.get("availability_rank")
                        if (
                            set(item) != {"flow_id", "availability_rank"}
                            or not isinstance(identity, str)
                            or not SHA256.fullmatch(identity)
                            or type(rank) is not int
                            or not 0 <= rank <= 2**63 - 1
                        ):
                            raise SourceError("Invalid flow identity or availability rank")
                        pending.append((identity, rank))
                        if len(pending) == 10000:
                            connection.executemany("INSERT INTO actual VALUES (?, ?)", pending)
                            pending.clear()
                    connection.executemany("INSERT INTO actual VALUES (?, ?)", pending)
                counts = [
                    connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                    for name in ("expected", "actual")
                ]
                overlap = connection.execute(
                    "SELECT COUNT(*) FROM expected JOIN actual USING(id)"
                ).fetchone()[0]
                if counts[0] == 0 or counts != [overlap, overlap]:
                    raise SourceError("Order mapping has missing or foreign flow IDs")
                different = connection.execute(
                    "SELECT COUNT(*) FROM expected JOIN actual USING(id) "
                    "WHERE expected.rank != actual.rank"
                ).fetchone()[0]
                result["matches_constructed_ranks"] = different == 0
                result["num_flows"] = overlap
        if before != file_hash(path):
            raise SourceError("Order JSONL changed during validation")
        result["structurally_valid"] = True
        result["checks"] = ["order_schema", "order_bytes", "unique_ids", "exact_coverage"]
    except (ExperimentError, OSError, ValueError, TypeError, sqlite3.Error, OverflowError):
        result["reasons"] = [
            {
                "code": "INVALID_ORDER_MANIFEST",
                "message": "Invalid order schema, hash, ranks, or exact identity coverage",
            }
        ]
    return result


def _expected_ids(records):
    # Original row rank is only a comparison value for the constructed method.
    for record in records:
        for index in range(record["rows"]):
            yield flow_id(record["sha256"], index), index


def _provenance(inventory):
    """Optional acquisition fields are reported verbatim; they never certify anything."""
    channel = inventory.get("acquisition_channel")
    confirmed = inventory.get("researcher_confirmed")
    archive = inventory.get("archive")
    if channel is not None and (not isinstance(channel, str) or not channel.strip()):
        raise SourceError("Acquisition channel must be a non-empty string when declared")
    if confirmed is not None and type(confirmed) is not bool:
        raise SourceError("Researcher confirmation must be a boolean when declared")
    if archive is not None and (
        not isinstance(archive, dict)
        or not isinstance(archive.get("sha256"), str)
        or not SHA256.fullmatch(archive["sha256"])
    ):
        raise SourceError("Archive provenance requires a SHA-256")
    return {
        "obtained_at": inventory["obtained_at"],
        "acquisition_channel": channel,
        "researcher_confirmed": confirmed,
        "archive": archive,
        "source_version": inventory.get("source_version"),
    }


def _check_duplicates(path, item, schema, chunk_rows=100000):
    """Registered duplicate columns must be byte-equal in every data row."""
    positions = duplicate_positions(item["schema"], schema=schema)
    if not positions:
        return False
    for chunk in iter_csv(path, chunk_rows=chunk_rows, encoding=item["encoding"], schema=schema):
        values = chunk.to_numpy()
        for name, (first, second) in positions.items():
            if (values[:, first] != values[:, second]).any():
                raise SourceError(
                    f"Registered duplicate column {name!r} differs between its occurrences",
                    "DUPLICATE_COLUMN_DIFFERS",
                )
    return True


def _read_label_map(source, schema):
    """The versioned label map of a source that declares one (feature 005, FR-404/405)."""
    if "label_map" not in source:
        return None
    label_map = read_json(source["label_map"])
    _version(label_map)
    _self_hash(label_map, "label_map_hash")
    if label_map.get("schema") != schema:
        raise SourceError("The label map was written for another schema")
    if label_map.get("attempted_policy") not in ATTEMPTED_POLICIES:
        raise SourceError("Unknown Attempted policy in the label map")
    labels = label_map.get("labels")
    if not isinstance(labels, dict) or not labels or "benign" not in labels:
        raise SourceError("The label map must list every label including benign")
    return label_map


def _select_files(source, records, experiment_kind):
    """`source.selected_files` restricts a development audit to a subset (never certifies)."""
    selected = source.get("selected_files")
    if not selected:
        return records, False
    if experiment_kind != "development":
        raise SourceError("A file selection is development-only")
    known = {item["path"]: item for item in records}
    missing = [path for path in selected if path not in known]
    if missing:
        raise SourceError(f"Selected files are not in the inventory: {missing}")
    return [known[path] for path in sorted(selected)], True


def _inspect_inventory(data):
    source = data["source"]
    schema = data["preprocessing"]["schema"]
    inventory = read_json(source["inventory"])
    label_map = _read_label_map(source, schema)
    auxiliary = auxiliary_label_columns(schema)
    _version(inventory)
    _self_hash(inventory, "inventory_hash")
    for key in ("dataset_name", "dataset_variant", "institution", "official_page"):
        if not isinstance(inventory.get(key), str) or not inventory[key].strip():
            raise SourceError("Inventory provenance is incomplete")
    obtained = datetime.fromisoformat(inventory.get("obtained_at", ""))
    if obtained.tzinfo is None or obtained.utcoffset() is None:
        raise SourceError("Obtained-at requires a real timestamp with an offset")
    if inventory.get("source_version") is None and not inventory.get("source_version_reason"):
        raise SourceError("Missing source version requires a documented reason")
    provenance = _provenance(inventory)
    selection = inventory.get("selection_kind")
    if selection not in ("full", "subset") or (
        selection == "subset" and data["experiment_kind"] != "development"
    ):
        raise SourceError("A limited source selection is development-only")
    records = inventory.get("selected_files")
    if not isinstance(records, list) or not records:
        raise SourceError("An explicit non-empty file inventory is required")
    names = [item["path"] for item in records]
    if names != sorted(names) or len(names) != len(set(names)):
        raise SourceError("Inventory paths must be ordered and unique")
    if source["kind"] == "synthetic":
        if inventory["dataset_name"] != "synthetic_temporal_probe":
            raise SourceError("Synthetic configuration requires its constructed inventory")
    else:
        real = REAL_DATASETS[source["kind"]]
        if (
            inventory["dataset_name"] != real["dataset_name"]
            or inventory["dataset_variant"] not in real["variants"]
            or inventory["dataset_variant"] != source["variant"]
        ):
            raise SourceError(
                "Only the real dataset variants declared in the profile are supported"
            )
    if source["kind"] == "cicids2017" and selection == "full":
        if {Path(name).name.casefold() for name in names} != {
            name.casefold() for name in CIC_FULL_FILES
        } or len(names) != len(CIC_FULL_FILES):
            raise SourceError("Full CICIDS2017 inventory must contain the eight expected files")
    if source["kind"] == "cicids2018_improved" and selection == "full":
        if set(names) != set(CICIDS2018_FILES):
            raise SourceError("Full CSE-CIC-IDS2018 inventory must contain the ten expected files")
    all_names = names
    records, partial = _select_files(source, records, data["experiment_kind"])
    names = [item["path"] for item in records]
    checks = []
    with source_context(source["root"], all_names) as (base, files):
        expected = {relative_artifact(base, item["path"]): item for item in records}
        if not set(expected) <= set(files) or (not partial and set(files) != set(expected)):
            raise SourceError("Inventory paths do not match the local source")
        files = [path for path in files if path in expected]
        common_features = None
        duplicates_checked = False
        exclusions_declared = False
        for path in files:
            item = expected[path]
            if not isinstance(item.get("encoding"), str) or not item["encoding"]:
                raise SourceError("Each inventoried file must declare its encoding")
            # Constructed sources never contain blank records; real inventories must declare.
            declared_blank = item.get(
                "rows_blank_trailing", 0 if source["kind"] == "synthetic" else None
            )
            if type(declared_blank) is not int or declared_blank < 0:
                raise SourceError("Each inventoried file must declare its trailing blank rows")
            if source["kind"] != "synthetic" and not (
                isinstance(item.get("capture_id"), str) and ISO_DAY.fullmatch(item["capture_id"])
            ):
                raise SourceError("Real captures must be identified by an ISO calendar day")
            # One pass over the bytes does the measuring, the label validation and the
            # duplicate-pair count that used to cost three separate reads of the file.
            header = csv_headers(path, encoding=item["encoding"], schema=schema)
            pairs = ("flow id", "timestamp")
            counts_duplicates = "duplicate_flow_rows" in item and all(c in header for c in pairs)
            wanted = ["label"] if "label" in header else []
            if ATTEMPTED_COLUMN in auxiliary and ATTEMPTED_COLUMN in header:
                wanted.append(ATTEMPTED_COLUMN)
            if counts_duplicates:
                wanted.extend(pairs)
            seen_pairs, measured_duplicates = set(), 0

            def observe(chunk, _item=item, _duplicates=counts_duplicates, _seen=seen_pairs):
                nonlocal measured_duplicates
                # Validate labels but never compute/report class statistics: the file
                # holds flows of every future partition, Test included (constitution I).
                encode_labels(chunk["label"], schema=schema)
                if label_map is not None:
                    observed = set(chunk["label"].astype(str).str.strip().str.lower())
                    unmapped = sorted(observed - set(label_map["labels"]))
                    if unmapped:
                        raise SourceError(
                            f"Labels absent from the label map: {unmapped}", "INVALID_LABEL"
                        )
                if ATTEMPTED_COLUMN in auxiliary:
                    if ATTEMPTED_COLUMN not in chunk.columns:
                        raise SourceError("The schema declares an Attempted Category column")
                    encode_attempted(chunk["label"], chunk[ATTEMPTED_COLUMN], schema=schema)
                if _duplicates:
                    for pair in zip(
                        chunk["flow id"].astype(str), chunk["timestamp"].astype(str), strict=True
                    ):
                        if pair in _seen:
                            measured_duplicates += 1
                        else:
                            _seen.add(pair)

            actual = inspect_csv(
                path,
                encoding=item["encoding"],
                schema=schema,
                columns=tuple(wanted),
                observer=observe,
            )
            del seen_pairs
            for key in ("sha256", "size_bytes", "rows", "schema"):
                if actual[key] != item.get(key):
                    raise SourceError(f"Source inventory disagrees with actual {key}")
            if actual["rows_blank_trailing"] != declared_blank:
                raise SourceError(
                    "Declared trailing blank rows differ from the bytes", "BLANK_ROWS_MISMATCH"
                )
            for key in ("capture_id", "boundary_id", "completeness_evidence"):
                if not isinstance(item.get(key), str) or not item[key]:
                    raise SourceError(
                        "File capture, boundary, and completeness evidence are required"
                    )
            if excluded_row_ranges(item):
                exclusions_declared = True
            names_in_model = feature_names(actual["schema"], schema=schema)
            if common_features is not None and names_in_model != common_features:
                raise SourceError("Source files disagree on their ordered feature schema")
            common_features = names_in_model
            if "duplicate_flow_rows" in item:
                measured = measured_duplicates if counts_duplicates else None
                if measured != item["duplicate_flow_rows"]:
                    raise SourceError("Declared duplicate flow rows differ from the bytes")
            duplicates_checked |= _check_duplicates(path, item, schema)
            if file_hash(path) != item["sha256"]:
                raise SourceError("Source changed while validating its labels")
    if exclusions_declared:
        checks.append("declared_row_exclusions")
    checks.append("blank_trailing_rows_match")
    if duplicates_checked:
        checks.append("duplicate_column_row_equal")
    if label_map is not None:
        checks.append("labels_in_label_map")
    if ATTEMPTED_COLUMN in auxiliary:
        checks.append("attempted_categories_valid")
    if any("duplicate_flow_rows" in item for item in records):
        checks.append("duplicate_flow_rows_match")
    extra = {
        "label_map_hash": None if label_map is None else label_map["label_map_hash"],
        "attempted_policy": None if label_map is None else label_map["attempted_policy"],
        "partial_source": partial,
        "selected_files": names if partial else None,
        "duplicate_flow_rows": {
            item["path"]: item["duplicate_flow_rows"]
            for item in records
            if "duplicate_flow_rows" in item
        }
        or None,
        "_all_paths": all_names,
    }
    return inventory, records, provenance, checks, extra


def audit(config):
    data = config.to_dict()
    report = {
        "schema_version": 1,
        "status": "rejected",
        "schema_valid": False,
        "integrity_valid": False,
        "causal_order_proven": False,
        "checks": [],
        "reasons": [],
    }
    try:
        inventory, records, provenance, inventory_checks, extra = _inspect_inventory(data)
        all_paths = extra.pop("_all_paths")
        hashes = [item["sha256"] for item in records]
        report.update(
            {
                "schema_valid": True,
                "integrity_valid": True,
                "inventory_hash": inventory["inventory_hash"],
                "num_flows": sum(
                    item["rows"] - sum(e - s + 1 for s, e in excluded_row_ranges(item))
                    for item in records
                ),
                "provenance": provenance,
                **extra,
            }
        )
        report["checks"].extend(
            [
                "inventory_schema",
                "source_bytes",
                "source_schema",
                "label_registry_without_class_statistics",
                *inventory_checks,
            ]
        )
        evidence_path = Path(data["source"]["temporal_evidence"])
        evidence = read_json(evidence_path)
        _version(evidence)
        _self_hash(evidence, "evidence_hash")
        declared_hashes = evidence.get("source_file_hashes")
        if extra["partial_source"]:
            # A development subset audits the selected files only; the evidence still has to
            # cover every one of them, and it may not be the file-hash list of the subset.
            if not (isinstance(declared_hashes, list) and set(hashes) <= set(declared_hashes)):
                raise SourceError("Temporal evidence does not cover the selected files")
        elif not _hashes(declared_hashes, hashes):
            raise SourceError("Temporal evidence source hashes differ from the inventory")
        report["evidence_hash"] = evidence["evidence_hash"]
        if evidence.get("availability_kind") not in ("field", "verified_order"):
            raise SourceError("Unknown availability evidence kind")
        if evidence["availability_kind"] == "field" and evidence.get("availability_field") is None:
            if not isinstance(evidence.get("availability_field_reason"), str):
                raise SourceError("A missing availability field requires a documented reason")
            return _unverified(
                report,
                "NO_AVAILABILITY_FIELD",
                "The source declares no availability field; temporal admission is impossible",
            )
        if evidence["availability_kind"] == "field":
            return _verify_start_timestamp(
                report, data, evidence, records, inventory_checks, all_paths=all_paths
            )
        necessary = ("exporter_identity", "exporter_version", "unit", "resolution", "tie_policy")
        if not all(isinstance(evidence.get(key), str) and evidence[key] for key in necessary) or (
            not _strings(evidence.get("boundary_rules"))
            or not _strings(evidence.get("evidence_refs"))
        ):
            return _unverified(
                report, "INSUFFICIENT_EVIDENCE", "Exporter or availability evidence is incomplete"
            )
        if evidence.get("timezone") is None and not evidence.get("timezone_reason"):
            return _unverified(
                report, "INCOMPARABLE_CLOCKS", "No timezone or justified relative time base"
            )
        manifest_path = relative_artifact(evidence_path.parent, evidence["order_evidence_ref"])
        if file_hash(manifest_path) != evidence["order_evidence_hash"]:
            raise SourceError("Temporal order manifest hash mismatch")
        manifest = read_json(manifest_path)
        structure = validate_order_manifest(
            manifest,
            directory=manifest_path.parent,
            expected_ids=_expected_ids(records),
            source_hashes=hashes,
        )
        report["checks"].extend(structure["checks"])
        if not structure["structurally_valid"]:
            report["reasons"].extend(structure["reasons"])
            return report
        report["method_id"], report["method_version"] = (
            manifest["method_id"],
            manifest["method_version"],
        )
        if manifest["method_id"] not in METHOD_IDS or manifest["method_version"] != METHOD_VERSION:
            return _unverified(
                report,
                "UNSUPPORTED_METHOD",
                "No methodological validator for this method and version",
            )
        if data["source"]["kind"] != "synthetic":
            raise SourceError("A synthetic method cannot certify a real dataset")
        expected_method = method_id(data)
        if manifest["method_id"] != expected_method:
            raise SourceError("The constructed method does not match the configured variant")
        if (evidence["exporter_identity"], evidence["exporter_version"]) != (
            expected_method,
            METHOD_VERSION,
        ):
            raise SourceError("Evidence and order manifest identify different constructed methods")
        params = generation_parameters(config)
        if (
            inventory.get("generation") != params
            or len(records) != 1
            or (records[0]["sha256"] != expected_source_hash(config))
        ):
            raise SourceError("Source bytes do not reproduce the claimed synthetic generator")
        if not structure["matches_constructed_ranks"] or (
            evidence["tie_policy"] != "no_ties_by_construction"
            or evidence["resolution"] != "exact_integer_rank"
            or evidence["boundary_rules"] != ["file", "capture_id"]
        ):
            raise SourceError("Declared availability contradicts the constructed method")
        report["checks"].extend(
            [
                "regenerated_source_bytes",
                "constructed_global_availability",
                "constructed_feature_availability",
                "constructed_capture_boundaries",
            ]
        )
        report.update({"status": "verified", "causal_order_proven": True})
    except (ExperimentError, OSError, ValueError, TypeError, KeyError) as exc:
        code = getattr(exc, "code", None)
        if code in STRUCTURAL_CODES:
            report["reasons"].append({"code": code, "message": str(exc)})
        report["reasons"].append(
            {
                "code": "INVALID_SOURCE_EVIDENCE",
                "message": "Missing, malformed, incomplete, or contradictory source evidence",
            }
        )
    return report


def _declared(evidence):
    keys = (
        "semantics",
        "timezone",
        "capture_site_offset",
        "hour_rule",
        "resolution",
        "plausible_local_range",
        "tie_policy",
        "boundary_rules",
        "exporter_identity",
    )
    return [{"assumption": key, "value": evidence.get(key), "source": "declared"} for key in keys]


def _field_evidence_shape(evidence, records, kind):
    """Structural requirements of the start-timestamp declaration.

    Contradictions (a method applied to the wrong kind of source, a file without declared
    formats) raise and become `rejected`; a merely incomplete declaration returns a reason
    and stays `unverified`, as the admission contract distinguishes.
    """
    if kind == "synthetic":
        raise SourceError("A real-data method cannot certify a constructed source")
    if evidence.get("method_id") in METHOD_IDS:
        raise SourceError("A synthetic method cannot certify a real dataset")
    strings = ("availability_field", "semantics", "exporter_identity", "exporter_version", "unit")
    utc_clock = evidence.get("clock") == UTC_CLOCK
    hour_rule_ok = (
        evidence.get("hour_rule") is None
        if utc_clock
        else isinstance(evidence.get("hour_rule"), dict)
    )
    if (
        not all(isinstance(evidence.get(k), str) and evidence[k] for k in strings)
        or not _strings(evidence.get("boundary_rules"))
        or not _strings(evidence.get("evidence_refs"))
        or not isinstance(evidence.get("tie_policy"), str)
        or not evidence["tie_policy"]
        or not hour_rule_ok
        or not isinstance(evidence.get("plausible_local_range"), list)
    ):
        return ("INSUFFICIENT_EVIDENCE", "Exporter or availability evidence is incomplete")
    paths = [item["path"] for item in records]
    formats, resolution = evidence.get("timestamp_formats"), evidence.get("resolution")
    if not isinstance(formats, dict) or not isinstance(resolution, dict):
        raise SourceError("Per-file timestamp formats and resolutions are required")
    for path in paths:
        if not _strings(formats.get(path)):
            raise SourceError("Every inventoried file needs declared timestamp formats")
        if resolution.get(path) not in RESOLUTIONS:
            raise SourceError("Every inventoried file needs a declared resolution")
    if evidence["availability_field"] != "timestamp" or any(
        "timestamp" not in item["schema"] for item in records
    ):
        raise SourceError("The declared availability field is absent from the source schema")
    if evidence.get("unit") not in UNITS_PER_SECOND or evidence.get("semantics") != "flow_start":
        return (
            "UNSUPPORTED_METHOD",
            "Unsupported unit or semantics for the start-timestamp method",
        )
    return None


# Real start-timestamp methods: (parse, rank, unit, raw hour range) per method id.
START_TIMESTAMP_METHODS = {
    START_TIMESTAMP_METHOD: {
        "unit": "seconds_since_epoch",
        "clock": None,
        "raw_hours": "1..12",
    },
    UTC_START_TIMESTAMP_METHOD: {
        "unit": "microseconds_since_epoch",
        "clock": UTC_CLOCK,
        "raw_hours": "0..23",
    },
}


def _method_functions(evidence):
    """Parse and rank callables of the declared method, checked against its declaration."""
    method = START_TIMESTAMP_METHODS[evidence["method_id"]]
    if evidence.get("unit") != method["unit"] or evidence.get("clock") != method["clock"]:
        raise SourceError("Evidence unit or clock contradicts the declared method")
    if evidence["method_id"] == UTC_START_TIMESTAMP_METHOD:
        if evidence.get("timezone") != "+00:00":
            raise SourceError("The UTC method requires timezone +00:00")
        formats_of = evidence["timestamp_formats"]
        return (
            lambda raw, path: parse_utc_start(raw, formats_of[path]),
            availability_rank_micro,
            method["raw_hours"],
        )
    offset, rule = evidence["timezone"], evidence["hour_rule"]
    formats_of = evidence["timestamp_formats"]
    return (
        lambda raw, path: parse_local_start(raw, formats_of[path], rule),
        lambda local: availability_rank(local, offset),
        method["raw_hours"],
    )


def _verify_start_timestamp(report, data, evidence, records, inventory_checks, *, all_paths=None):
    """Verify every declared assumption of a start-timestamp method on 100% of the flows.

    `records` are the files being audited; `all_paths` lists every inventoried file so that
    a development subset (`source.selected_files`) can be discovered inside the full source.
    """
    insufficient = _field_evidence_shape(evidence, records, data["source"]["kind"])
    report["declared"] = _declared(evidence)
    if insufficient is not None:
        return _unverified(report, *insufficient)
    report["method_id"], report["method_version"] = (
        evidence.get("method_id"),
        evidence.get("method_version"),
    )
    if (
        evidence.get("method_id") not in START_TIMESTAMP_METHODS
        or evidence.get("method_version") != START_TIMESTAMP_VERSION
    ):
        return _unverified(
            report, "UNSUPPORTED_METHOD", "No methodological validator for this method and version"
        )
    if not isinstance(evidence.get("timezone"), str):
        return _unverified(
            report, "INCOMPARABLE_CLOCKS", "A fixed offset is required to compare files"
        )
    parse, rank_of, raw_hours = _method_functions(evidence)
    # Days and plausible hours are judged on the capture site's clock; ranks stay as parsed.
    site_clock = capture_site_clock(evidence)
    units = units_per_second(evidence)
    report["rank_unit_seconds"] = 1 / units
    checked = [
        {"check": name, "status": "passed", "observed": None}
        for name in inventory_checks
        if name in ("blank_trailing_rows_match", "duplicate_column_row_equal")
    ]
    reasons = []
    per_file = []
    tie = evidence["tie_policy"]
    if tie != "same_instant_is_simultaneous":
        reasons.append(("UNSUPPORTED_METHOD", f"Unsupported tie policy {tie!r}"))
    if list(evidence["boundary_rules"]) != ["file", "capture_day"]:
        reasons.append(("UNSUPPORTED_METHOD", "Boundary rules must be [file, capture_day]"))
    plausible = evidence["plausible_local_range"]
    schema = data["preprocessing"]["schema"]
    chunk_rows = data["preprocessing"]["chunk_rows"]
    names = [item["path"] for item in records]
    parsed_total = 0
    with source_context(data["source"]["root"], all_paths or names) as (base, _files):
        with TemporaryDirectory(prefix="ids-groups-") as temporary:
            with sqlite3.connect(Path(temporary) / "groups.sqlite") as groups:
                groups.execute(
                    "CREATE TABLE g (path TEXT, rank INTEGER, n INTEGER, PRIMARY KEY(path, rank))"
                )
                for item in records:
                    path = relative_artifact(base, item["path"])
                    formats = evidence["timestamp_formats"][item["path"]]
                    cache = {}
                    days, has_second, has_micro, out_of_range = set(), False, False, 0
                    lo, hi = None, None
                    ranges = excluded_row_ranges(item)
                    dropped, admissible_dropped = 0, 0
                    for chunk in iter_csv(
                        path,
                        chunk_rows=chunk_rows,
                        encoding=item["encoding"],
                        schema=schema,
                        columns=("timestamp",),
                    ):
                        if ranges:
                            mask = excluded_row_mask(chunk.index, ranges)
                            # An exclusion may only remove rows that already contradict the
                            # file's capture day; anything else would be silent data loss.
                            for raw, count in chunk[mask]["timestamp"].value_counts().items():
                                dropped += int(count)
                                if (
                                    capture_day(site_clock(parse(raw, item["path"])))
                                    == (item["capture_id"])
                                ):
                                    admissible_dropped += int(count)
                            chunk = chunk[~mask]
                            if chunk.empty:
                                continue
                        counts = chunk["timestamp"].value_counts()
                        for raw, count in counts.items():
                            local = cache.get(raw)
                            if local is None:
                                local = parse(raw, item["path"])
                                cache[raw] = local
                            on_site = site_clock(local)
                            days.add(capture_day(on_site))
                            has_second |= local.second != 0
                            has_micro |= local.microsecond != 0
                            if not in_plausible_range(on_site, plausible):
                                out_of_range += int(count)
                            lo = local if lo is None or local < lo else lo
                            hi = local if hi is None or local > hi else hi
                            groups.execute(
                                "INSERT INTO g VALUES (?,?,?) ON CONFLICT(path, rank) "
                                "DO UPDATE SET n = n + excluded.n",
                                (item["path"], rank_of(local), int(count)),
                            )
                        parsed_total += len(chunk)
                    if file_hash(path) != item["sha256"]:
                        raise SourceError("Source changed while verifying its timestamps")
                    if ranges and dropped != item["excluded_rows"]["count"]:
                        raise SourceError("Declared exclusion count differs from the bytes")
                    if admissible_dropped:
                        reasons.append(
                            (
                                "EXCLUSION_COVERS_ADMISSIBLE_ROWS",
                                f"{item['path']}: an exclusion removes {admissible_dropped} rows "
                                "that match their file's capture day",
                            )
                        )
                    observed = "microsecond" if has_micro else "second" if has_second else "minute"
                    declared = evidence["resolution"][item["path"]]
                    count, largest = groups.execute(
                        "SELECT COUNT(*), MAX(n) FROM g WHERE path=?", (item["path"],)
                    ).fetchone()
                    per_file.append(
                        {
                            "path": item["path"],
                            "capture_day": item["capture_id"],
                            "days_observed": sorted(days),
                            "rows": item["rows"],
                            "rows_excluded": dropped,
                            "rows_blank_trailing": item.get("rows_blank_trailing", 0),
                            "formats_declared": formats,
                            "resolution": declared,
                            "resolution_observed": observed,
                            "local_start_min": site_clock(lo).strftime("%H:%M:%S"),
                            "local_start_max": site_clock(hi).strftime("%H:%M:%S"),
                            "rank_min": rank_of(lo),
                            "rank_max": rank_of(hi),
                            "out_of_range": out_of_range,
                            "groups": count,
                            "largest_group": largest,
                        }
                    )
                total_groups, total_largest = groups.execute(
                    "SELECT COUNT(DISTINCT rank), MAX(s) FROM "
                    "(SELECT rank, SUM(n) AS s FROM g GROUP BY rank)"
                ).fetchone()
    # --- verdicts -------------------------------------------------------------------
    checked.append(
        {"check": "timestamp_parse", "status": "passed", "observed": {"parsed": parsed_total}}
    )
    checked.append({"check": "raw_hour_range", "status": "passed", "observed": raw_hours})
    bad_days = [f for f in per_file if f["days_observed"] != [f["capture_day"]]]
    checked.append(
        {
            "check": "single_capture_day_per_file",
            "status": "failed" if bad_days else "passed",
            "observed": {f["path"]: f["days_observed"] for f in per_file},
        }
    )
    if bad_days:
        reasons.append(
            ("MULTIPLE_CAPTURE_DAYS", "A file mixes capture days or contradicts its capture_id")
        )
    bad_resolution = [f for f in per_file if f["resolution"] != f["resolution_observed"]]
    checked.append(
        {
            "check": "resolution_matches_bytes",
            "status": "failed" if bad_resolution else "passed",
            "observed": {f["path"]: f["resolution_observed"] for f in per_file},
        }
    )
    if bad_resolution:
        reasons.append(("RESOLUTION_MISMATCH", "Declared resolution differs from the bytes"))
    implausible = {f["path"]: f["out_of_range"] for f in per_file if f["out_of_range"]}
    checked.append(
        {
            "check": "local_range_plausible",
            "status": "failed" if implausible else "passed",
            "observed": {f["path"]: [f["local_start_min"], f["local_start_max"]] for f in per_file},
        }
    )
    if implausible:
        reasons.append(
            ("LOCAL_RANGE_IMPLAUSIBLE", f"Flows outside the plausible range: {implausible}")
        )
    overlaps, overlap_failed = {}, False
    by_day = {}
    for f in per_file:
        by_day.setdefault(f["capture_day"], []).append(f)
    for day, files in by_day.items():
        ordered = sorted(files, key=lambda f: f["rank_min"])
        worst = 0
        for previous, following in zip(ordered, ordered[1:], strict=False):
            allowed = 60 if "minute" in (previous["resolution"], following["resolution"]) else 1
            overlap = max(0, previous["rank_max"] - following["rank_min"]) / units
            worst = max(worst, overlap)
            if overlap > allowed:
                overlap_failed = True
        overlaps[day] = {"files": [f["path"] for f in ordered], "overlap_seconds": worst}
    checked.append(
        {
            "check": "same_day_file_overlap",
            "status": "failed" if overlap_failed else "passed",
            "observed": overlaps,
        }
    )
    if overlap_failed:
        reasons.append(
            ("FILE_OVERLAP_EXCEEDS_RESOLUTION", "Same-day files overlap beyond the resolution")
        )
    checked.append(
        {
            "check": "simultaneity_groups",
            "status": "passed",
            "observed": {"groups": total_groups, "largest_group": total_largest},
        }
    )
    report["checked"] = checked
    report["per_file"] = per_file
    report["checks"].extend([item["check"] for item in checked if item["status"] == "passed"])
    for code, message in reasons:
        _unverified(report, code, message)
    if reasons:
        return report
    # A development subset (source.selected_files) proves its own files only; it never
    # certifies the whole source, so its verdict carries a distinct status.
    status = "verified_partial" if report.get("partial_source") else "verified"
    report.update({"status": status, "causal_order_proven": True})
    return report


def _unverified(report, code, message):
    report["status"] = "unverified"
    report["reasons"].append({"code": code, "message": message})
    return report
