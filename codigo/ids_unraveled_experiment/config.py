"""Profiles of feature 008 (contracts/configuration.md) and the fixed Unraveled schema.

The admission profile pins the source revision, the captures, the excluded columns and the
label map of contracts/admission.md; the model profiles (ceiling and grid) pin training,
evaluation and the gate. Both are strict JSON: duplicate keys and non-finite numbers are
refused, as in features 005-007.
"""

import copy
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from ids_experiment.errors import ExitCode, ExperimentError

# --- The Unraveled flow files (header verified on the published CSVs, 2026-10-06) -------

FEATURE_COLUMNS = (
    "id",
    "expiration_id",
    "src_ip",
    "src_mac",
    "src_oui",
    "src_port",
    "dst_ip",
    "dst_mac",
    "dst_oui",
    "dst_port",
    "protocol",
    "ip_version",
    "vlan_id",
    "tunnel_id",
    "bidirectional_first_seen_ms",
    "bidirectional_last_seen_ms",
    "bidirectional_duration_ms",
    "bidirectional_packets",
    "bidirectional_bytes",
    "src2dst_first_seen_ms",
    "src2dst_last_seen_ms",
    "src2dst_duration_ms",
    "src2dst_packets",
    "src2dst_bytes",
    "dst2src_first_seen_ms",
    "dst2src_last_seen_ms",
    "dst2src_duration_ms",
    "dst2src_packets",
    "dst2src_bytes",
    "bidirectional_min_ps",
    "bidirectional_mean_ps",
    "bidirectional_stddev_ps",
    "bidirectional_max_ps",
    "src2dst_min_ps",
    "src2dst_mean_ps",
    "src2dst_stddev_ps",
    "src2dst_max_ps",
    "dst2src_min_ps",
    "dst2src_mean_ps",
    "dst2src_stddev_ps",
    "dst2src_max_ps",
    "bidirectional_min_piat_ms",
    "bidirectional_mean_piat_ms",
    "bidirectional_stddev_piat_ms",
    "bidirectional_max_piat_ms",
    "src2dst_min_piat_ms",
    "src2dst_mean_piat_ms",
    "src2dst_stddev_piat_ms",
    "src2dst_max_piat_ms",
    "dst2src_min_piat_ms",
    "dst2src_mean_piat_ms",
    "dst2src_stddev_piat_ms",
    "dst2src_max_piat_ms",
    "bidirectional_syn_packets",
    "bidirectional_cwr_packets",
    "bidirectional_ece_packets",
    "bidirectional_urg_packets",
    "bidirectional_ack_packets",
    "bidirectional_psh_packets",
    "bidirectional_rst_packets",
    "bidirectional_fin_packets",
    "src2dst_syn_packets",
    "src2dst_cwr_packets",
    "src2dst_ece_packets",
    "src2dst_urg_packets",
    "src2dst_ack_packets",
    "src2dst_psh_packets",
    "src2dst_rst_packets",
    "src2dst_fin_packets",
    "dst2src_syn_packets",
    "dst2src_cwr_packets",
    "dst2src_ece_packets",
    "dst2src_urg_packets",
    "dst2src_ack_packets",
    "dst2src_psh_packets",
    "dst2src_rst_packets",
    "dst2src_fin_packets",
    "application_name",
    "application_category_name",
    "application_is_guessed",
    "requested_server_name",
    "client_fingerprint",
    "server_fingerprint",
    "user_agent",
    "content_type",
)
LABEL_COLUMNS = ("Activity", "Stage", "DefenderResponse", "Signature")
HEADER = FEATURE_COLUMNS + LABEL_COLUMNS
EXCLUDED_COLUMNS = (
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
    "bidirectional_first_seen_ms",
    "bidirectional_last_seen_ms",
    "src2dst_first_seen_ms",
    "src2dst_last_seen_ms",
    "dst2src_first_seen_ms",
    "dst2src_last_seen_ms",
    "application_name",
    "application_category_name",
    "application_is_guessed",
    "requested_server_name",
    "client_fingerprint",
    "server_fingerprint",
    "user_agent",
    "content_type",
)
RETAINED_COLUMNS = tuple(name for name in FEATURE_COLUMNS if name not in EXCLUDED_COLUMNS)
# Read during admission only (hosts, five-tuple, order, continuity); never model inputs.
IDENTITY_COLUMNS = (
    "src_ip",
    "dst_ip",
    "src_port",
    "dst_port",
    "protocol",
    "bidirectional_first_seen_ms",
    "bidirectional_last_seen_ms",
)

PINNED_COMMIT = "d2ea90055d82fa448ab20588a13e3ec8bfd74816"
CAPTURES = ("net1011x", "net1012x", "net1013x", "net1014x", "net1015x")
EXCLUDED_CAPTURES = ("netgw",)
# Each subnet capture is the gateway's interface for one /24 (data/README.md of the source).
SUBNET_OF_CAPTURE = {
    "net1011x": "10.1.1.",
    "net1012x": "10.1.2.",
    "net1013x": "10.1.3.",
    "net1014x": "10.1.4.",
    "net1015x": "10.1.5.",
}
INTERNAL_PREFIX = "10.1."
FINAL_PATTERN = (
    "train",
    "train",
    "train",
    "train",
    "train",
    "gap",
    "validation",
    "gap",
    "test",
    "gap",
)
BENIGN_TOKENS = ("", "nan", "benign", "normal", "none", "na")
SIGNATURES = {"aa": 1, "sh": 2, "apt": 3}
STAGES = {
    "reconnaissance": 1,
    "establishfoothold": 2,
    "footholdestablishment": 2,
    "maintainaccess": 3,
    "lateralmovement": 4,
    "dataexfiltration": 5,
    "exfiltration": 5,
    "coverup": 6,
}
LABEL_MAP = {
    "signature": {"attack": dict(SIGNATURES), "benign": list(BENIGN_TOKENS)},
    "stage": {"order": dict(STAGES), "benign": list(BENIGN_TOKENS)},
}

CEILING_LENGTHS = (1, 64, 256, 1024, 4096)
MODELS = ("gru", "gru_mc")
MC_ARCHITECTURE = "gru_mc_state_key_gate_v2"
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")


class ConfigurationError(ExperimentError):
    def __init__(self, message):
        super().__init__("INVALID_CONFIGURATION", message, ExitCode.CONFIGURATION)


class UnraveledError(ExperimentError):
    """Data and protocol failures of feature 008 (codes listed in tasks.md T702)."""

    CODES = {
        "SOURCE_MISMATCH": ExitCode.DATA,
        "SCHEMA_MISMATCH": ExitCode.DATA,
        "LABELS_BEFORE_SEAL": ExitCode.DATA,
        "UNKNOWN_LABEL": ExitCode.DATA,
        "INSUFFICIENT_TARGETS": ExitCode.DATA,
        "GATE_NOT_APPROVED": ExitCode.CONFIGURATION,
        "ADMISSION_IDENTITY_MISMATCH": ExitCode.ARTIFACT,
    }

    def __init__(self, code, message):
        if code not in self.CODES:
            raise ValueError(f"Unknown feature 008 error code: {code}")
        super().__init__(code, message, self.CODES[code])


# --- Strict JSON --------------------------------------------------------------------------


def _pairs(pairs):
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ConfigurationError("Duplicate keys in a profile")
    return dict(pairs)


def _constant(name):
    raise ConfigurationError(f"Non-finite number in a profile: {name}")


def read_strict_json(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigurationError(f"Cannot read profile {path}") from exc
    try:
        return json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
    except json.JSONDecodeError as exc:
        raise ConfigurationError(f"Malformed profile {path}") from exc


# --- Field helpers -------------------------------------------------------------------------


def _fields(value, names, *, name):
    if not isinstance(value, dict):
        raise ConfigurationError(f"{name} must be an object")
    missing = [key for key in names if key not in value]
    extra = [key for key in value if key not in names]
    if missing or extra:
        raise ConfigurationError(f"{name}: missing {missing}, unknown {extra}")


def _integer(value, name, *, minimum=1):
    if type(value) is not int or value < minimum:
        raise ConfigurationError(f"{name} must be an integer >= {minimum}")


def _number(value, name, *, low=None, high=None, strict_low=False):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ConfigurationError(f"{name} must be a finite number")
    if low is not None and (value <= low if strict_low else value < low):
        raise ConfigurationError(f"{name} is below its range")
    if high is not None and value > high:
        raise ConfigurationError(f"{name} is above its range")


def _string(value, name):
    if not isinstance(value, str) or not value:
        raise ConfigurationError(f"{name} must be a non-empty string")


def _choice(value, choices, name):
    if value not in choices:
        raise ConfigurationError(f"{name} must be one of {list(choices)}")


# --- Admission profile ---------------------------------------------------------------------

ADMISSION_TOP = ("schema_version", "kind", "source", "admission", "split", "targets", "runtime")


def _validate_admission(data):
    _fields(data, ADMISSION_TOP, name="admission profile")
    if data["schema_version"] != 1:
        raise ConfigurationError("Unsupported schema_version")
    kind = data["kind"]
    _choice(kind, ("final", "development"), "kind")
    final = kind == "final"
    source = data["source"]
    _fields(
        source,
        ("repository", "project", "commit", "flows_directory", "captures", "excluded_captures"),
        name="source",
    )
    for key in ("repository", "project", "flows_directory"):
        _string(source[key], f"source.{key}")
    if not isinstance(source["commit"], str) or not HEX40.fullmatch(source["commit"]):
        raise ConfigurationError("source.commit must be a 40-hex commit")
    captures = source["captures"]
    if (
        not isinstance(captures, list)
        or not captures
        or len(set(captures)) != len(captures)
        or any(capture not in CAPTURES for capture in captures)
    ):
        raise ConfigurationError("source.captures must be distinct subnet captures")
    if source["excluded_captures"] != list(EXCLUDED_CAPTURES):
        raise ConfigurationError("source.excluded_captures must be ['netgw'] (research.md R-03)")
    if final and (
        source["commit"] != PINNED_COMMIT
        or captures != list(CAPTURES)
        or source["repository"] != "https://gitlab.com/asu22/unraveled"
        or source["project"] != "asu22/unraveled"
        or source["flows_directory"] != "data/network-flows"
    ):
        raise ConfigurationError("A final admission pins the source of contracts/admission.md")
    admission = data["admission"]
    _fields(
        admission,
        (
            "internal_prefix",
            "dedup_tolerance_ms",
            "continuity_gap_seconds",
            "excluded_columns",
            "label_map",
            "chunk_rows",
        ),
        name="admission",
    )
    if admission["internal_prefix"] != "10.1.0.0/16":
        raise ConfigurationError("admission.internal_prefix is 10.1.0.0/16")
    _integer(admission["dedup_tolerance_ms"], "admission.dedup_tolerance_ms", minimum=0)
    _integer(admission["continuity_gap_seconds"], "admission.continuity_gap_seconds")
    _integer(admission["chunk_rows"], "admission.chunk_rows")
    if admission["excluded_columns"] != list(EXCLUDED_COLUMNS):
        raise ConfigurationError("admission.excluded_columns must be those of the contract")
    if admission["label_map"] != LABEL_MAP:
        raise ConfigurationError("admission.label_map must be the pre-registered map")
    if final and (
        admission["dedup_tolerance_ms"] != 1000 or admission["continuity_gap_seconds"] != 3600
    ):
        raise ConfigurationError("A final admission uses 1000 ms and 3600 s")
    split = data["split"]
    _fields(split, ("strategy", "pattern", "segment_seconds", "units_per_second"), name="split")
    if split["strategy"] != "blocked_temporal_segments_v1":
        raise ConfigurationError("split.strategy is blocked_temporal_segments_v1")
    _integer(split["segment_seconds"], "split.segment_seconds")
    if split["units_per_second"] != 1000:
        raise ConfigurationError("split.units_per_second is 1000 (millisecond ranks)")
    if not isinstance(split["pattern"], list) or not split["pattern"]:
        raise ConfigurationError("split.pattern must be a list")
    if final and (split["pattern"] != list(FINAL_PATTERN) or split["segment_seconds"] != 3600):
        raise ConfigurationError("A final split uses the 005 pattern and 3600 s segments")
    targets = data["targets"]
    _fields(targets, ("max_length", "gate_signature", "gate_min_stage"), name="targets")
    _integer(targets["max_length"], "targets.max_length", minimum=2)
    if targets["gate_signature"] != "apt" or targets["gate_min_stage"] != 2:
        raise ConfigurationError("The gate set is APT flows after reconnaissance (FR-707)")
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
    def captures(self):
        return tuple(self.data["source"]["captures"])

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
MODEL_FIELDS = (
    "length",
    "hidden_size",
    "num_layers",
    "dropout",
    "segment_size",
    "gate_size",
    "mc_architecture_version",
)
TRAINING_FIELDS = (
    "optimizer",
    "learning_rate",
    "betas",
    "eps",
    "weight_decay",
    "loss",
    "class_weight",
    "gradient_clip_norm",
    "batch_size",
    "batches_per_epoch",
    "sampling",
    "max_epochs",
    "checkpoint_every_epochs",
    "selection",
    "early_stopping",
)
EVALUATION_FIELDS = (
    "batch_size",
    "threshold",
    "benchmark_passes",
    "warmup_batches",
    "latency_scope",
    "precision",
    "quantile_min_batches",
)
GATE_FIELDS = (
    "ceiling_pr_auc",
    "seeds_required",
    "min_median_distance",
    "reach_length",
    "min_reach_fraction",
    "decision_sha256",
)
# The pre-registered gate (spec.md, Clarifications 2026-10-06, Q3 and condition iii).
GATE_THRESHOLDS = {
    "ceiling_pr_auc": 0.99,
    "seeds_required": 2,
    "min_median_distance": 64,
    "reach_length": 4096,
    "min_reach_fraction": 0.5,
}


def _validate_model(model, *, grid, final):
    _fields(model, MODEL_FIELDS, name="model")
    _integer(model["length"], "model.length")
    if final and model["length"] not in CEILING_LENGTHS:
        raise ConfigurationError(f"model.length must be one of {list(CEILING_LENGTHS)}")
    for key in ("hidden_size", "num_layers"):
        _integer(model[key], f"model.{key}")
    _number(model["dropout"], "model.dropout", low=0, high=0.99)
    memory = (model["segment_size"], model["gate_size"], model["mc_architecture_version"])
    if not grid:
        if memory != (None, None, None):
            raise ConfigurationError("The ceiling test has no Memory Caching parameters")
        return
    _integer(model["segment_size"], "model.segment_size")
    _integer(model["gate_size"], "model.gate_size")
    if model["mc_architecture_version"] != MC_ARCHITECTURE:
        raise ConfigurationError(f"model.mc_architecture_version is {MC_ARCHITECTURE}")
    if model["length"] % model["segment_size"]:
        raise ConfigurationError("A grid length must be a multiple of the segment size")


def _validate_training(training):
    _fields(training, TRAINING_FIELDS, name="training")
    _choice(training["optimizer"], ("adamw",), "training.optimizer")
    _number(training["learning_rate"], "training.learning_rate", low=0, strict_low=True)
    betas = training["betas"]
    if (
        not isinstance(betas, list)
        or len(betas) != 2
        or any(type(b) not in (int, float) or not 0 <= b < 1 for b in betas)
    ):
        raise ConfigurationError("training.betas must be two numbers in [0, 1)")
    _number(training["eps"], "training.eps", low=0, strict_low=True)
    _number(training["weight_decay"], "training.weight_decay", low=0)
    _choice(training["loss"], ("bce_with_logits",), "training.loss")
    # Balanced sampling (R-11) already equalizes the classes in every batch.
    if training["class_weight"] != 1.0:
        raise ConfigurationError("training.class_weight is 1.0 under balanced sampling")
    _number(training["gradient_clip_norm"], "training.gradient_clip_norm", low=0, strict_low=True)
    for key in ("batch_size", "batches_per_epoch", "max_epochs", "checkpoint_every_epochs"):
        _integer(training[key], f"training.{key}")
    if training["batch_size"] % 2:
        raise ConfigurationError("training.batch_size must be even (half attack, half benign)")
    _choice(training["sampling"], ("balanced_with_replacement",), "training.sampling")
    selection = training["selection"]
    _fields(
        selection, ("metric", "direction", "tie", "validation_sample"), name="training.selection"
    )
    if (selection["metric"], selection["direction"], selection["tie"]) != (
        "pr_auc",
        "max",
        "earliest_epoch",
    ):
        raise ConfigurationError("Selection is the maximum Validation PR-AUC, earliest epoch")
    sample = selection["validation_sample"]
    _fields(sample, ("benign", "seed"), name="training.selection.validation_sample")
    _integer(sample["benign"], "training.selection.validation_sample.benign")
    _integer(sample["seed"], "training.selection.validation_sample.seed", minimum=0)
    # Fixed budget (R-11): every run trains exactly max_epochs, final or development.
    if training["early_stopping"] != {"enabled": False}:
        raise ConfigurationError("training.early_stopping must be {'enabled': false}")


def _validate_evaluation(evaluation):
    _fields(evaluation, EVALUATION_FIELDS, name="evaluation")
    _integer(evaluation["batch_size"], "evaluation.batch_size")
    _number(evaluation["threshold"], "evaluation.threshold", low=0, high=1)
    _integer(evaluation["benchmark_passes"], "evaluation.benchmark_passes")
    _integer(evaluation["warmup_batches"], "evaluation.warmup_batches", minimum=0)
    _choice(evaluation["latency_scope"], ("forward_batch",), "evaluation.latency_scope")
    _choice(evaluation["precision"], ("float32",), "evaluation.precision")
    quantiles = evaluation["quantile_min_batches"]
    _fields(quantiles, ("p50", "p95", "p99"), name="evaluation.quantile_min_batches")
    for key, value in quantiles.items():
        _integer(value, f"evaluation.quantile_min_batches.{key}")


def _validate_reproducibility(reproducibility, *, final):
    _fields(
        reproducibility,
        ("seeds", "determinism", "cudnn_benchmark", "cpu_threads", "num_workers"),
        name="reproducibility",
    )
    seeds = reproducibility["seeds"]
    if not isinstance(seeds, list) or not seeds or len(set(seeds)) != len(seeds):
        raise ConfigurationError("reproducibility.seeds must be distinct integers")
    for seed in seeds:
        _integer(seed, "reproducibility.seeds", minimum=0)
    if final and len(seeds) < 3:
        raise ConfigurationError("A final profile declares at least three seeds")
    if (
        reproducibility["determinism"] != "strict"
        or reproducibility["cudnn_benchmark"] is not False
    ):
        raise ConfigurationError("Strict determinism without cudnn benchmark")
    _integer(reproducibility["cpu_threads"], "reproducibility.cpu_threads")
    if reproducibility["num_workers"] != 0:
        raise ConfigurationError("Batches are assembled in-process (num_workers = 0)")


def _validate_gate(gate, *, grid):
    _fields(gate, GATE_FIELDS, name="gate")
    if {key: gate[key] for key in GATE_THRESHOLDS} != GATE_THRESHOLDS:
        raise ConfigurationError("The gate thresholds are the pre-registered ones (FR-711)")
    decision = gate["decision_sha256"]
    if grid and (not isinstance(decision, str) or not HEX64.fullmatch(decision)):
        raise ConfigurationError("A stage-2 profile requires gate.decision_sha256")
    if not grid and decision is not None:
        raise ConfigurationError("A ceiling profile has no gate decision")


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
    if data["models"] not in (["gru"], ["gru", "gru_mc"]):
        raise ConfigurationError("models is ['gru'] (ceiling) or ['gru', 'gru_mc'] (stage 2)")
    grid = data["models"] == ["gru", "gru_mc"]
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


IDENTITY_FIELDS = ("admission_hash", "split_hash", "preprocessor_hash")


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

    def effective(self, *, model, seed, device=None):
        """The run configuration: `build_model` reads `model`, `seed` and `model_name`."""
        if model not in MODELS:
            raise ConfigurationError(f"Unsupported model_name: {model!r}")
        if model not in self.data["models"]:
            raise ConfigurationError(f"Model not declared by the profile: {model!r}")
        if seed not in self.data["reproducibility"]["seeds"]:
            raise ConfigurationError("The seed is not declared by the profile")
        data = self.to_dict()
        if model == "gru":
            data["model"].update(segment_size=None, gate_size=None, mc_architecture_version=None)
        data["model_name"] = model
        data["seed"] = seed
        if device is not None:
            data["runtime"]["device"] = device
        return data


def comparison_configuration(data):
    """Scientific controls of a profile: everything but operational paths and run identity."""
    result = copy.deepcopy(data)
    for name in ("runtime", "tracking", "model_name", "seed"):
        result.pop(name, None)
    return result


def load_profile(path):
    return ProfileConfig.from_dict(read_strict_json(path))
