"""Profiles of feature 009 (contracts/configuration.md) and the fixed CTU-13 schema.

The admission profile pins the source, the 13 scenarios with their published metadata and
partition role, the columns and the label map of contracts/admission.md; the model profiles
(ceiling and grid) pin training, evaluation and the gate. The model-profile sections are
validated by the feature 008 validators, imported unchanged, so both features share one
training protocol and one gate. Both profiles are strict JSON.
"""

import copy
import re
from dataclasses import dataclass

from ids_experiment.errors import ExitCode, ExperimentError
from ids_unraveled_experiment.config import (
    CEILING_LENGTHS,
    HEX64,
    MC_ARCHITECTURE,
    MODELS,
    ConfigurationError,
    _choice,
    _fields,
    _integer,
    _string,
    _validate_evaluation,
    _validate_gate,
    _validate_model,
    _validate_reproducibility,
    _validate_training,
    comparison_configuration,
    read_strict_json,
)

# Stage 2 compares the gateless pair (spec, Clarifications 2026-10-08, T937–T938): the feature
# 006 RNN and its Memory Caching variant; the GRU pair stays for the ceiling only.
MODELS_ALL = ("gru", "gru_mc", "rnn", "rnn_mc")
RNN_MC_ARCHITECTURE = "rnn_mc_state_key_gate_v2"
MODEL_SETS = (["gru"], ["gru", "gru_mc"], ["rnn", "rnn_mc"])
# "Learns" in stage 2: Validation gate-set PR-AUC at or above this in at least 2 of 3 seeds.
LEARNS_PR_AUC = 0.99

__all__ = [
    "CEILING_LENGTHS",
    "MC_ARCHITECTURE",
    "MODELS",
    "AdmissionConfig",
    "ConfigurationError",
    "Ctu13Error",
    "ProfileConfig",
    "comparison_configuration",
    "load_admission_config",
    "load_profile",
]

# --- The CTU-13 bidirectional NetFlow files (contracts/admission.md) -----------------------

HEADER = (
    "StartTime",
    "Dur",
    "Proto",
    "SrcAddr",
    "Sport",
    "Dir",
    "DstAddr",
    "Dport",
    "State",
    "sTos",
    "dTos",
    "TotPkts",
    "TotBytes",
    "SrcBytes",
    "Label",
)
LABEL_COLUMN = "Label"
# Model inputs: the numeric columns (plus DstBytes = TotBytes - SrcBytes) and the categorical
# ones, one-hot with a Train-only vocabulary. Addresses, the source port and the start time are
# identity only (hosts, order, blocks).
NUMERIC_COLUMNS = ("Dur", "Dport", "sTos", "dTos", "TotPkts", "TotBytes", "SrcBytes")
DERIVED_COLUMNS = ("DstBytes",)
CATEGORICAL_COLUMNS = ("Proto", "Dir", "State")
EXCLUDED_COLUMNS = {
    "StartTime": "absolute_timestamp",
    "SrcAddr": "identifier",
    "DstAddr": "identifier",
    "Sport": "ephemeral_port",
    "Label": "label",
}
INTERNAL_PREFIX = "147.32.0.0/16"
INTERNAL_START = "147.32."
GATE_SERVICES = (("udp", 53), ("tcp", 53), ("tcp", 80), ("tcp", 443))
ROLES = ("train", "validation", "test")
# Label map (contract rule 7): the prefix after an optional "flow=", evaluated in this order.
CC_TOKEN = r"(^|-)CC[0-9A-Za-z]*(-|$)"
LABEL_MAP = {
    "strip_prefix": "flow=",
    "botnet_prefix": "From-Botnet",
    "cc_token": CC_TOKEN,
    "normal_prefix": "From-Normal",
    # To-Background, From-Background and the bare Normal prefix are not in the dataset page;
    # read on the development scenarios after the seal (spec, Clarifications 2026-10-08, T934).
    "context_prefixes": [
        "To-Botnet",
        "To-Normal",
        "To-Background",
        "From-Background",
        "Background",
        "Normal",
    ],
    "classes": {"test_sentinel": -2, "context": -1, "normal": 0, "botnet": 1, "botnet_cc": 2},
}

# The published scenario table (spec.md, Clarifications 2026-10-08 T902) and the partition of
# research.md R-05. Percentages are those of the authors' table; bots and families were checked
# against the 13 scenario READMEs (scenario 6's README names the family DonBot).
SCENARIOS = (
    (1, 42, "Neris", 1, 2824636, 1.41, 1.07, 0.03, 97.47, "train"),
    (2, 43, "Neris", 1, 1808122, 1.04, 0.5, 0.11, 98.33, "test"),
    (3, 44, "Rbot", 1, 4710638, 0.56, 2.48, 0.001, 96.94, "train"),
    (4, 45, "Rbot", 1, 1121076, 0.15, 2.25, 0.004, 97.58, "test"),
    (5, 46, "Virut", 1, 129832, 0.53, 3.6, 1.15, 95.7, "train"),
    (6, 47, "Menti", 1, 558919, 0.79, 1.34, 0.03, 97.83, "train"),
    (7, 48, "Sogou", 1, 114077, 0.03, 1.47, 0.02, 98.47, "test"),
    (8, 49, "Murlo", 1, 2954230, 0.17, 2.46, 2.4, 97.32, "train"),
    (9, 50, "Neris", 10, 2753884, 6.5, 1.57, 0.18, 91.7, "validation"),
    (10, 51, "Rbot", 10, 1309791, 8.11, 1.2, 0.002, 90.67, "train"),
    (11, 52, "Rbot", 3, 107251, 7.6, 2.53, 0.002, 89.85, "validation"),
    (12, 53, "NSIS.ay", 3, 325471, 0.65, 2.34, 0.007, 96.99, "validation"),
    (13, 54, "Virut", 1, 1925149, 2.01, 1.65, 0.06, 96.26, "test"),
)
SCENARIO_FIELDS = (
    "scenario",
    "capture",
    "family",
    "bots",
    "flows",
    "botnet_percent",
    "normal_percent",
    "cc_percent",
    "background_percent",
    "role",
)
PUBLISHED_SCENARIOS = [dict(zip(SCENARIO_FIELDS, row, strict=True)) for row in SCENARIOS]
SOURCE = {
    "base_url": "https://mcfp.felk.cvut.cz/publicDatasets/",
    "capture_offset": 41,
    "labels_directory": "detailed-bidirectional-flow-labels",
    "file_pattern": r"^capture\d{8}(-\d+)?\.binetflow$",
}
CATEGORICAL_LIMITS = {"Proto": 16, "Dir": 16, "State": 32}


class Ctu13Error(ExperimentError):
    """Data and protocol failures of feature 009 (codes listed in tasks.md T903)."""

    CODES = {
        "SOURCE_MISMATCH": ExitCode.DATA,
        "SCHEMA_MISMATCH": ExitCode.DATA,
        "LABELS_BEFORE_SEAL": ExitCode.DATA,
        "UNKNOWN_LABEL": ExitCode.DATA,
        "CC_PATTERN_MISMATCH": ExitCode.DATA,
        "INSUFFICIENT_TARGETS": ExitCode.DATA,
        "GATE_NOT_APPROVED": ExitCode.CONFIGURATION,
        "ADMISSION_IDENTITY_MISMATCH": ExitCode.ARTIFACT,
    }

    def __init__(self, code, message):
        if code not in self.CODES:
            raise ValueError(f"Unknown feature 009 error code: {code}")
        super().__init__(code, message, self.CODES[code])


# --- Admission profile ---------------------------------------------------------------------

ADMISSION_TOP = ("schema_version", "kind", "source", "scenarios", "admission", "targets", "runtime")
ADMISSION_FIELDS = (
    "header",
    "internal_prefix",
    "continuity_gap_seconds",
    "numeric_columns",
    "derived_columns",
    "categorical_columns",
    "min_count",
    "chunk_rows",
    "preprocessor_fit_rows",
    "label_map",
)


def _validate_scenarios(scenarios, *, final):
    if not isinstance(scenarios, list) or not scenarios:
        raise ConfigurationError("scenarios must be a non-empty list")
    for item in scenarios:
        _fields(item, SCENARIO_FIELDS, name="scenario")
        _integer(item["scenario"], "scenario.scenario")
        _integer(item["capture"], "scenario.capture")
        _string(item["family"], "scenario.family")
        _integer(item["bots"], "scenario.bots")
        _integer(item["flows"], "scenario.flows")
        for key in ("botnet_percent", "normal_percent", "cc_percent", "background_percent"):
            if type(item[key]) not in (int, float) or not 0 <= item[key] <= 100:
                raise ConfigurationError(f"scenario.{key} must be a percentage")
        _choice(item["role"], ROLES, "scenario.role")
    numbers = [item["scenario"] for item in scenarios]
    if numbers != sorted(set(numbers)):
        raise ConfigurationError("Scenarios are distinct and in ascending order")
    roles = {item["role"] for item in scenarios}
    if roles != set(ROLES):
        raise ConfigurationError("Every role (train, validation, test) needs a scenario")
    # Q1 of the spec: a family with several scenarios is on the development side and in Test.
    families = {}
    for item in scenarios:
        families.setdefault(item["family"], set()).add(item["role"])
    for family, family_roles in families.items():
        count = sum(item["family"] == family for item in scenarios)
        if count > 1 and ("test" not in family_roles or family_roles == {"test"}):
            raise ConfigurationError(f"Family {family} must be in development and in Test")
    if final and scenarios != PUBLISHED_SCENARIOS:
        raise ConfigurationError("A final admission pins the published scenario table")


def _validate_admission(data):
    _fields(data, ADMISSION_TOP, name="admission profile")
    if data["schema_version"] != 1:
        raise ConfigurationError("Unsupported schema_version")
    _choice(data["kind"], ("final", "development"), "kind")
    final = data["kind"] == "final"
    source = data["source"]
    _fields(source, tuple(SOURCE), name="source")
    _string(source["base_url"], "source.base_url")
    if not source["base_url"].startswith("https://") or not source["base_url"].endswith("/"):
        raise ConfigurationError("source.base_url is an https:// directory URL")
    _integer(source["capture_offset"], "source.capture_offset", minimum=0)
    _string(source["labels_directory"], "source.labels_directory")
    _string(source["file_pattern"], "source.file_pattern")
    try:
        re.compile(source["file_pattern"])
    except re.error as exc:
        raise ConfigurationError("source.file_pattern is not a regular expression") from exc
    if final and source != SOURCE:
        raise ConfigurationError("A final admission pins the source of contracts/admission.md")
    _validate_scenarios(data["scenarios"], final=final)
    admission = data["admission"]
    _fields(admission, ADMISSION_FIELDS, name="admission")
    if admission["header"] != list(HEADER):
        raise ConfigurationError("admission.header must be the 15 bidirectional NetFlow columns")
    if admission["internal_prefix"] != INTERNAL_PREFIX:
        raise ConfigurationError(f"admission.internal_prefix is {INTERNAL_PREFIX}")
    _integer(admission["continuity_gap_seconds"], "admission.continuity_gap_seconds")
    if admission["numeric_columns"] != list(NUMERIC_COLUMNS):
        raise ConfigurationError("admission.numeric_columns must be those of the contract")
    if admission["derived_columns"] != list(DERIVED_COLUMNS):
        raise ConfigurationError("admission.derived_columns must be ['DstBytes']")
    if admission["categorical_columns"] != CATEGORICAL_LIMITS:
        raise ConfigurationError("admission.categorical_columns must be those of the contract")
    _integer(admission["min_count"], "admission.min_count")
    _integer(admission["chunk_rows"], "admission.chunk_rows")
    _integer(admission["preprocessor_fit_rows"], "admission.preprocessor_fit_rows")
    if admission["label_map"] != LABEL_MAP:
        raise ConfigurationError("admission.label_map must be the pre-registered map")
    if final and (
        admission["continuity_gap_seconds"] != 3600
        or admission["min_count"] != 100
        or admission["preprocessor_fit_rows"] != 2_000_000
    ):
        raise ConfigurationError("A final admission uses 3600 s, min_count 100 and 2e6 fit rows")
    targets = data["targets"]
    _fields(targets, ("max_length", "gate_services"), name="targets")
    _integer(targets["max_length"], "targets.max_length", minimum=2)
    if targets["gate_services"] != [list(service) for service in GATE_SERVICES]:
        raise ConfigurationError("targets.gate_services are DNS, HTTP and HTTPS (R-08)")
    if final and targets["max_length"] != max(CEILING_LENGTHS):
        raise ConfigurationError("A final admission targets the largest ceiling length")
    runtime = data["runtime"]
    _fields(runtime, ("data_root", "admitted_root", "scratch_root"), name="runtime")
    for key in runtime:
        _string(runtime[key], f"runtime.{key}")


@dataclass(frozen=True)
class AdmissionConfig:
    data: dict

    @classmethod
    def from_dict(cls, data):
        data = copy.deepcopy(data)
        _validate_admission(data)
        return cls(data)

    def to_dict(self):
        return copy.deepcopy(self.data)

    def __getitem__(self, key):
        return copy.deepcopy(self.data[key])

    @property
    def scenarios(self):
        return copy.deepcopy(self.data["scenarios"])

    @property
    def max_length(self):
        return self.data["targets"]["max_length"]


def load_admission_config(path):
    return AdmissionConfig.from_dict(read_strict_json(path))


# --- Model profiles (ceiling and grid) ------------------------------------------------------

PROFILE_TOP = (
    "schema_version",
    "experiment_kind",
    "admission_identity",
    "models",
    "model",
    "training",
    "evaluation",
    "reproducibility",
    "gate",
    "development_limits",
    "runtime",
    "tracking",
)
IDENTITY_FIELDS = ("admission_hash", "partition_hash", "labels_hash", "preprocessor_hash")


def _validate_profile(data):
    _fields(data, PROFILE_TOP, name="profile")
    if data["schema_version"] != 1:
        raise ConfigurationError("Unsupported schema_version")
    _choice(data["experiment_kind"], ("final", "development"), "experiment_kind")
    final = data["experiment_kind"] == "final"
    identity = data["admission_identity"]
    _fields(identity, IDENTITY_FIELDS, name="admission_identity")
    for key, value in identity.items():
        if value is not None and (not isinstance(value, str) or not HEX64.fullmatch(value)):
            raise ConfigurationError(f"admission_identity.{key} must be null or 64-hex")
    if data["models"] not in MODEL_SETS:
        raise ConfigurationError(f"models is one of {MODEL_SETS}")
    grid = len(data["models"]) == 2
    if data["models"][0] == "rnn":
        _validate_rnn_grid_model(data["model"], final=final)
    else:
        _validate_model(data["model"], grid=grid, final=final)
    _validate_training(data["training"])
    _validate_evaluation(data["evaluation"])
    _validate_reproducibility(data["reproducibility"], final=final)
    _validate_gate(data["gate"], grid=grid)
    limits = data["development_limits"]
    _fields(limits, ("max_train_batches",), name="development_limits")
    if limits["max_train_batches"] is not None:
        if final:
            raise ConfigurationError("A final profile has no development limits")
        _integer(limits["max_train_batches"], "development_limits.max_train_batches")
    runtime = data["runtime"]
    _fields(
        runtime,
        ("results_root", "checkpoints_root", "scratch_root", "context_placement", "device"),
        name="runtime",
    )
    for key in ("results_root", "checkpoints_root", "scratch_root"):
        _string(runtime[key], f"runtime.{key}")
    _choice(runtime["context_placement"], ("auto", "device", "memory"), "runtime.placement")
    _choice(runtime["device"], ("auto", "cpu", "mps", "cuda"), "runtime.device")
    if data["tracking"] != {"mode": "disabled"}:
        raise ConfigurationError("Training never publishes: tracking.mode is 'disabled'")


def _validate_rnn_grid_model(model, *, final):
    """The stage-2 gateless pair: the GRU checks, with the RNN Memory Caching version."""
    if model.get("mc_architecture_version") != RNN_MC_ARCHITECTURE:
        raise ConfigurationError(f"model.mc_architecture_version is {RNN_MC_ARCHITECTURE}")
    _validate_model({**model, "mc_architecture_version": MC_ARCHITECTURE}, grid=True, final=final)


@dataclass(frozen=True)
class ProfileConfig:
    data: dict

    @classmethod
    def from_dict(cls, data):
        data = copy.deepcopy(data)
        _validate_profile(data)
        return cls(data)

    def to_dict(self):
        return copy.deepcopy(self.data)

    def __getitem__(self, key):
        return copy.deepcopy(self.data[key])

    @property
    def length(self):
        return self.data["model"]["length"]

    @property
    def is_final(self):
        return self.data["experiment_kind"] == "final"

    @property
    def is_grid(self):
        return len(self.data["models"]) == 2

    def effective(self, *, model, seed, device=None):
        """The run configuration: `build_model` reads `model`, `seed` and `model_name`."""
        if model not in MODELS_ALL:
            raise ConfigurationError(f"Unsupported model_name: {model!r}")
        if model not in self.data["models"]:
            raise ConfigurationError(f"Model not declared by the profile: {model!r}")
        if seed not in self.data["reproducibility"]["seeds"]:
            raise ConfigurationError("The seed is not declared by the profile")
        data = self.to_dict()
        if model in ("gru", "rnn"):
            data["model"].update(segment_size=None, gate_size=None, mc_architecture_version=None)
        data["model_name"] = model
        data["seed"] = seed
        if device is not None:
            data["runtime"]["device"] = device
        return data


def load_profile(path):
    return ProfileConfig.from_dict(read_strict_json(path))
