"""Versioned input schemas; identity, availability, and labels are not features."""

import hashlib

import numpy as np
import pandas as pd

from ids_experiment.errors import ExitCode, ExperimentError


class SchemaError(ExperimentError):
    def __init__(self, message, code="INVALID_SCHEMA"):
        super().__init__(code, message, ExitCode.DATA)


IDENTIFIERS = {
    # A bare CSV row index the corrected CSE-CIC-IDS2018 exporter writes as its first
    # column (confirmed against the real files, T450); not present in any other schema.
    "id",
    "flow id",
    "source ip",
    "src ip",
    "destination ip",
    "dst ip",
    "source port",
    "src port",
    "destination port",
    "dst port",
    "timestamp",
    "capture_id",
    "boundary_id",
    "availability_rank",
    "available_at",
}
ATTACKS = {
    "ftp-patator",
    "ssh-patator",
    "dos slowloris",
    "dos slowhttptest",
    "dos hulk",
    "dos goldeneye",
    "heartbleed",
    "web attack – brute force",
    "web attack – xss",
    "web attack – sql injection",
    # MachineLearningCSV re-encoded the en dash as U+FFFD (bytes EF BF BD) in the published
    # files; the alias is registered explicitly rather than normalised away (feature 002).
    "web attack � brute force",
    "web attack � xss",
    "web attack � sql injection",
    "infiltration",
    "bot",
    "portscan",
    "ddos",
}
# Corrected CSE-CIC-IDS2018 (DistriNet, Liu et al. IEEE CNS 2022; feature 005). Every attack
# label also exists with the ` - attempted` suffix: traffic of the attacker during the
# campaign that did not constitute a successful attack (categories 0-6 of the dataset). The
# pre-registered policy counts it as an attack of the same family (spec 005, Clarifications).
ATTEMPTED_SUFFIX = " - attempted"
CICIDS2018_ATTACKS = {
    "botnet ares",
    "infiltration - nmap portscan",
    "infiltration - dropbox download",
    "infiltration - communication victim attacker",
    "ftp-bruteforce",
    "ssh-bruteforce",
    "dos slowloris",
    "dos hulk",
    "dos goldeneye",
    "ddos-loic-http",
    "ddos-loic-udp",
    "ddos-hoic",
    "web attack - brute force",
    "web attack - xss",
    "web attack - sql",
}
CICIDS2018_LABELS = CICIDS2018_ATTACKS | {label + ATTEMPTED_SUFFIX for label in CICIDS2018_ATTACKS}
CIC_FEATURES = {
    "protocol",
    "flow duration",
    "total fwd packets",
    "total backward packets",
    "total fwd packet",
    "total bwd packets",
    "total length of fwd packets",
    "total length of bwd packets",
    "total length of fwd packet",
    "total length of bwd packet",
    "flow bytes/s",
    "flow packets/s",
    "fwd iat total",
    "bwd iat total",
    "fwd psh flags",
    "bwd psh flags",
    "fwd urg flags",
    "bwd urg flags",
    "fwd header length",
    "fwd header length.1",
    "bwd header length",
    "fwd packets/s",
    "bwd packets/s",
    "min packet length",
    "max packet length",
    "down/up ratio",
    "average packet size",
    "avg fwd segment size",
    "avg bwd segment size",
    "fwd segment size avg",
    "bwd segment size avg",
    "fwd avg bytes/bulk",
    "fwd avg packets/bulk",
    "fwd avg bulk rate",
    "bwd avg bytes/bulk",
    "bwd avg packets/bulk",
    "bwd avg bulk rate",
    "fwd bytes/bulk avg",
    "fwd packet/bulk avg",
    "fwd bulk rate avg",
    "bwd bytes/bulk avg",
    "bwd packet/bulk avg",
    "bwd bulk rate avg",
    "subflow fwd packets",
    "subflow fwd bytes",
    "subflow bwd packets",
    "subflow bwd bytes",
    "init_win_bytes_forward",
    "init_win_bytes_backward",
    "act_data_pkt_fwd",
    "min_seg_size_forward",
    "fwd init win bytes",
    "bwd init win bytes",
    "fwd act data pkts",
    "fwd seg size min",
}
CIC_FEATURES |= {
    f"{prefix} {statistic}"
    for prefix in (
        "fwd packet length",
        "bwd packet length",
        "flow iat",
        "fwd iat",
        "bwd iat",
        "packet length",
        "active",
        "idle",
    )
    for statistic in ("min", "max", "mean", "std")
}
CIC_FEATURES.add("packet length variance")
CIC_FEATURES |= {
    f"{flag} flag count" for flag in ("fin", "syn", "rst", "psh", "ack", "urg", "cwe", "cwr", "ece")
}
# Columns that only the corrected CICFlowMeter fork (2018 improved) emits (feature 005).
# `master` (research R-03) also defines Fwd/Bwd TCP Retrans. Count, Total Connection Flow
# Time, and both Fwd/Bwd of Act Data Pkts/Seg Size Min; the 2023-04 archive this project
# admits has neither the retransmission/connection-time columns nor the `Bwd` half of the
# last two (confirmed against the real files, T450) -- registering only what is real avoids
# a name nothing ever produces silently masking a genuine header drift later.
CIC_FEATURES |= {
    "fwd rst flags",
    "bwd rst flags",
    "icmp code",
    "icmp type",
    "total tcp flow time",
}


# Versioned registry of header collisions that a schema explicitly tolerates. Each entry
# names a column the exporter is known to emit twice; only the first occurrence is a
# feature and the audit verifies that both columns are equal row by row (schema.md, 002).
SCHEMAS = {
    "cicids2017_numeric_v1": {"duplicate_columns": {}},
    "cicids2017_numeric_v2": {
        "duplicate_columns": {"fwd header length": {"keep": "first", "verification": "row_equal"}}
    },
    "cicids2018_improved_v1": {"duplicate_columns": {}},
    "synthetic_temporal_v1": {"duplicate_columns": {}},
}
CIC_SCHEMAS = ("cicids2017_numeric_v1", "cicids2017_numeric_v2", "cicids2018_improved_v1")
# Header of the corrected CSE-CIC-IDS2018 CSVs in the exporter's order (GintsEngelen fork of
# CICFlowMeter, release used for the 2023-04 zip). The inventory compares every file against
# it; a divergence stops the admission (spec 005, FR-402). Confirmed against the real files
# in the first Colab session (T450, 2026-09-20): leads with a bare row index (`id`) the
# exporter writes that research R-03 did not anticipate, and carries neither the `Bwd`
# half of `Act Data Pkts`/`Seg Size Min` nor the TCP-retransmission/connection-time columns
# `master` has grown since -- only the `Fwd` variants and the confirmed columns exist.
CICIDS2018_EXPECTED_HEADER = (
    "id", "Flow ID", "Src IP", "Src Port", "Dst IP", "Dst Port", "Protocol", "Timestamp",
    "Flow Duration", "Total Fwd Packet", "Total Bwd packets", "Total Length of Fwd Packet",
    "Total Length of Bwd Packet", "Fwd Packet Length Max", "Fwd Packet Length Min",
    "Fwd Packet Length Mean", "Fwd Packet Length Std", "Bwd Packet Length Max",
    "Bwd Packet Length Min", "Bwd Packet Length Mean", "Bwd Packet Length Std", "Flow Bytes/s",
    "Flow Packets/s", "Flow IAT Mean", "Flow IAT Std", "Flow IAT Max", "Flow IAT Min",
    "Fwd IAT Total", "Fwd IAT Mean", "Fwd IAT Std", "Fwd IAT Max", "Fwd IAT Min",
    "Bwd IAT Total", "Bwd IAT Mean", "Bwd IAT Std", "Bwd IAT Max", "Bwd IAT Min",
    "Fwd PSH Flags", "Bwd PSH Flags", "Fwd URG Flags", "Bwd URG Flags", "Fwd RST Flags",
    "Bwd RST Flags", "Fwd Header Length", "Bwd Header Length", "Fwd Packets/s", "Bwd Packets/s",
    "Packet Length Min", "Packet Length Max", "Packet Length Mean", "Packet Length Std",
    "Packet Length Variance", "FIN Flag Count", "SYN Flag Count", "RST Flag Count",
    "PSH Flag Count", "ACK Flag Count", "URG Flag Count", "CWR Flag Count", "ECE Flag Count",
    "Down/Up Ratio", "Average Packet Size", "Fwd Segment Size Avg", "Bwd Segment Size Avg",
    "Fwd Bytes/Bulk Avg", "Fwd Packet/Bulk Avg", "Fwd Bulk Rate Avg", "Bwd Bytes/Bulk Avg",
    "Bwd Packet/Bulk Avg", "Bwd Bulk Rate Avg", "Subflow Fwd Packets", "Subflow Fwd Bytes",
    "Subflow Bwd Packets", "Subflow Bwd Bytes", "FWD Init Win Bytes", "Bwd Init Win Bytes",
    "Fwd Act Data Pkts", "Fwd Seg Size Min",
    "Active Mean", "Active Std", "Active Max", "Active Min", "Idle Mean", "Idle Std",
    "Idle Max", "Idle Min", "ICMP Code", "ICMP Type", "Total TCP Flow Time", "Label",
    "Attempted Category",
)  # fmt: skip
EXPECTED_HEADERS = {"cicids2018_improved_v1": CICIDS2018_EXPECTED_HEADER}


def expected_header(schema):
    """Exporter header a schema pins, or None when the schema tolerates any registered header."""
    if schema not in SCHEMAS:
        raise SchemaError("Unknown source schema")
    return EXPECTED_HEADERS.get(schema)


# Auxiliary label columns a schema carries beside `Label`: never features, never targets.
# The 2018 improved files add the DistriNet `Attempted Category` (-1 when not attempted).
ATTEMPTED_COLUMN = "attempted category"
AUXILIARY_LABEL_COLUMNS = {"cicids2018_improved_v1": (ATTEMPTED_COLUMN,)}


def auxiliary_label_columns(schema):
    """Header names (normalized) that the schema treats as labels, not features."""
    if schema is not None and schema not in SCHEMAS:
        raise SchemaError("Unknown source schema")
    return AUXILIARY_LABEL_COLUMNS.get(schema, ())


def _registered_duplicates(schema):
    if schema is None:
        return {}
    if schema not in SCHEMAS:
        raise SchemaError("Unknown source schema")
    return SCHEMAS[schema]["duplicate_columns"]


def normalize_headers(headers, *, schema=None):
    """Trim/lowercase headers; collisions are errors unless the schema registers them."""
    normalized = [" ".join(str(value).strip().lower().split()) for value in headers]
    if not all(normalized):
        raise SchemaError("Empty or colliding normalized column names")
    allowed = _registered_duplicates(schema)
    counts = {}
    for name in normalized:
        counts[name] = counts.get(name, 0) + 1
    for name, count in counts.items():
        if count > 2 or (count == 2 and name not in allowed):
            raise SchemaError("Empty or colliding normalized column names")
    if "label" not in normalized:
        raise SchemaError("Missing Label column", "INVALID_LABEL")
    return normalized


def duplicate_positions(headers, *, schema):
    """Column indexes of each registered duplicate actually present in this header."""
    names = normalize_headers(headers, schema=schema)
    positions = {}
    for name in _registered_duplicates(schema):
        found = [index for index, value in enumerate(names) if value == name]
        if len(found) == 2:
            positions[name] = found
    return positions


def feature_names(headers, *, schema):
    names = normalize_headers(headers, schema=schema)
    auxiliary = set(auxiliary_label_columns(schema))
    candidates, seen = [], set()
    for name in names:
        if name in IDENTIFIERS or name == "label" or name in auxiliary:
            continue
        if name in seen:
            continue  # second occurrence of a registered duplicate: excluded, never renamed
        seen.add(name)
        candidates.append(name)
    if schema in CIC_SCHEMAS:
        if any(name not in CIC_FEATURES for name in candidates):
            raise SchemaError("Unregistered CICFlowMeter feature")
    elif schema == "synthetic_temporal_v1":
        expected = [f"x{i}" for i in range(len(candidates))]
        if candidates != expected:
            raise SchemaError("Synthetic features must be x0,...,xF in declared order")
    else:
        raise SchemaError("Unknown source schema")
    if not candidates:
        raise SchemaError("No numerical features")
    return candidates


def attack_labels(schema):
    """Registered attack labels of a schema: a 2018 label in a 2017 file is still an error."""
    if schema not in SCHEMAS:
        raise SchemaError("Unknown source schema")
    if schema == "cicids2018_improved_v1":
        return CICIDS2018_LABELS
    if schema in CIC_SCHEMAS:
        return ATTACKS
    return {"attack"}


def encode_labels(values, *, schema="cicids2017_numeric_v1"):
    labels = pd.Series(values, dtype="string").str.strip().str.lower()
    allowed = attack_labels(schema)
    if labels.isna().any() or not labels.isin(allowed | {"benign"}).all():
        raise SchemaError("Missing or unregistered Label value", "INVALID_LABEL")
    return (labels != "benign").to_numpy(dtype=np.int8)


# Attack families (feature 003): a diagnostic grouping of registered labels, used only to
# break Test results down per family after an authorized evaluation. Families are never
# features and never influence the split, the selection, or the binary target.
FAMILIES = {
    "benign": "benign",
    "attack": "attack",  # constructed sources carry a single, unnamed attack family
    "ftp-patator": "brute_force",
    "ssh-patator": "brute_force",
    # Feature 004 separates the slow DoS variants (persistent connections: sequential
    # structure expected) from the flooding ones (controls). `dos` stays registered so that
    # `families.json` of an older preparation still decodes by position.
    "dos slowloris": "dos_slow",
    "dos slowhttptest": "dos_slow",
    "dos hulk": "dos_fast",
    "dos goldeneye": "dos_fast",
    "heartbleed": "heartbleed",
    "web attack – brute force": "web_attack",
    "web attack – xss": "web_attack",
    "web attack – sql injection": "web_attack",
    "web attack � brute force": "web_attack",
    "web attack � xss": "web_attack",
    "web attack � sql injection": "web_attack",
    "infiltration": "infiltration",
    "bot": "bot",
    "portscan": "portscan",
    "ddos": "ddos",
}
# Corrected CSE-CIC-IDS2018 labels (feature 005, FR-404): every label maps onto a family that
# already exists, so `FAMILY_CODES` keeps its positions; the NMAP scan of the infiltration
# stage is a port scan, the other two infiltration stages stay `infiltration`.
CICIDS2018_FAMILIES = {
    "botnet ares": "bot",
    "infiltration - nmap portscan": "portscan",
    "infiltration - dropbox download": "infiltration",
    "infiltration - communication victim attacker": "infiltration",
    "ftp-bruteforce": "brute_force",
    "ssh-bruteforce": "brute_force",
    "dos slowloris": "dos_slow",
    "dos hulk": "dos_fast",
    "dos goldeneye": "dos_fast",
    "ddos-loic-http": "ddos",
    "ddos-loic-udp": "ddos",
    "ddos-hoic": "ddos",
    "web attack - brute force": "web_attack",
    "web attack - xss": "web_attack",
    "web attack - sql": "web_attack",
}
FAMILIES.update(CICIDS2018_FAMILIES)
FAMILIES.update({label + ATTEMPTED_SUFFIX: family for label, family in CICIDS2018_FAMILIES.items()})
FAMILY_CODES = (
    "benign",
    "brute_force",
    "dos",
    "heartbleed",
    "web_attack",
    "infiltration",
    "bot",
    "portscan",
    "ddos",
    "attack",
    "dos_slow",  # appended (feature 004): earlier codes keep their positions
    "dos_fast",
)
# Pre-registered grouping (feature 004, FR-310): families whose attacks are expected to
# carry sequential structure per victim host versus controls with no such expectation. Used
# only to break Test recall down after an authorized evaluation; never a feature.
FAMILY_GROUPS = {
    "sequential_structure_expected": ("brute_force", "bot", "dos_slow", "portscan"),
    "controls_no_structure_expected": ("ddos", "dos_fast", "web_attack"),
    "other": ("heartbleed", "infiltration", "attack"),
}
# Feature 005 (FR-404): on the corrected 2018 source `infiltration` has support (hours of
# victim-attacker communication) and joins the group with sequential structure expected.
# Every other schema keeps the feature 004 grouping unchanged.
FAMILY_GROUPS_BY_SCHEMA = {
    "cicids2018_improved_v1": {
        "sequential_structure_expected": (
            "brute_force",
            "bot",
            "dos_slow",
            "portscan",
            "infiltration",
        ),
        "controls_no_structure_expected": ("ddos", "dos_fast", "web_attack"),
        "other": ("heartbleed", "attack"),
    }
}


def family_registry():
    """Code -> family name, fixed by position so persisted codes stay comparable."""
    return list(FAMILY_CODES)


def family_groups(schema=None):
    """Pre-registered grouping for a schema; the feature 004 grouping when unspecified."""
    if schema is not None and schema not in SCHEMAS:
        raise SchemaError("Unknown source schema")
    return {
        group: tuple(members)
        for group, members in FAMILY_GROUPS_BY_SCHEMA.get(schema, FAMILY_GROUPS).items()
    }


def family_group(name, schema=None):
    """Pre-registered group of an attack family; benign and undeclared families are None."""
    for group, members in family_groups(schema).items():
        if name in members:
            return group
    return None


# Entity keys (feature 004): a host is pseudonymised by a salted SHA-256 of the raw column
# value and lives only in the context index. It is pseudonymisation, not anonymisation (the
# salt is public); its purpose is that no clear-text IP ever reaches an artifact, record,
# tracking payload or log. The key never enters the feature vector (MR-304).
ENTITY_KEY_SALT = "ids-experiment-entity-v1"
ENTITY_KEY_WIDTH = 32  # hexadecimal characters: 128 bits
ENTITY_KEY_FIELDS = {
    "destination_host": ("destination ip", "dst ip"),
    "source_host": ("source ip", "src ip"),
}


def entity_key(value, *, salt=ENTITY_KEY_SALT):
    """sha256(salt + ":" + stripped value)[:32]; the value is never parsed as an address."""
    if not isinstance(value, str):
        raise SchemaError("Entity key values must be strings")
    normalized = value.strip()
    if not normalized:
        raise SchemaError("Entity key values must be nonempty")
    return hashlib.sha256(f"{salt}:{normalized}".encode()).hexdigest()[:ENTITY_KEY_WIDTH]


def entity_key_manifest():
    """The derivation, declared in the preparation so a key can be recomputed, never an IP."""
    return {
        "schema_version": 1,
        "function": "sha256",
        "salt": ENTITY_KEY_SALT,
        "width_bits": ENTITY_KEY_WIDTH * 4,
        "width_hex": ENTITY_KEY_WIDTH,
        "fields": {name: list(columns) for name, columns in ENTITY_KEY_FIELDS.items()},
        "normalization": "strip",
        "derivation": "sha256(salt + ':' + value.strip()).hexdigest()[:32]",
        "scope": "pseudonymisation; salt is public; never a feature",
    }


def entity_key_column(names, field):
    """First header among the registered aliases of `field`, or None when absent."""
    for candidate in ENTITY_KEY_FIELDS[field]:
        if candidate in names:
            return candidate
    return None


def encode_families(values, *, schema="cicids2017_numeric_v1"):
    """Integer family code per row, from the same registered labels `encode_labels` accepts."""
    labels = pd.Series(values, dtype="string").str.strip().str.lower()
    allowed = attack_labels(schema)
    if labels.isna().any() or not labels.isin(allowed | {"benign"}).all():
        raise SchemaError("Missing or unregistered Label value", "INVALID_LABEL")
    codes = labels.map(lambda label: FAMILY_CODES.index(FAMILIES[label]))
    return codes.to_numpy(dtype=np.int8)


def encode_attempted(values, categories, *, schema):
    """DistriNet `Attempted Category` per row as int8: -1 when the label is not attempted.

    Only schemas that declare the auxiliary column produce anything but -1. An attempted
    label without a category in 0..6 is a labelling error and stops the admission.
    """
    if schema not in SCHEMAS:
        raise SchemaError("Unknown source schema")
    labels = pd.Series(values, dtype="string").str.strip().str.lower()
    attempted = labels.str.endswith(ATTEMPTED_SUFFIX).fillna(False).to_numpy(dtype=bool)
    result = np.full(len(labels), -1, dtype=np.int8)
    if ATTEMPTED_COLUMN not in auxiliary_label_columns(schema):
        if attempted.any():
            raise SchemaError("Attempted labels require a schema with an attempted column")
        return result
    parsed = pd.to_numeric(pd.Series(categories), errors="coerce").to_numpy(dtype=np.float64)
    valid = np.isfinite(parsed) & (parsed == np.floor(parsed)) & (parsed >= 0) & (parsed <= 6)
    if not valid[attempted].all():
        raise SchemaError("Attempted labels need an Attempted Category in 0..6", "INVALID_LABEL")
    result[attempted] = parsed[attempted].astype(np.int8)
    return result


def numeric_features(frame, names):
    # Select by first-occurrence position: a registered duplicate header must never widen
    # the feature matrix (label-based selection would return both columns).
    columns = list(frame.columns)
    positions = [columns.index(name) for name in names]
    converted = (
        frame.iloc[:, positions]
        .apply(pd.to_numeric, errors="coerce")
        .to_numpy(dtype=np.float64, copy=True)
    )
    invalid = ~np.isfinite(converted)
    counts = {name: int(invalid[:, i].sum()) for i, name in enumerate(names)}
    converted[invalid] = np.nan
    return converted, counts
