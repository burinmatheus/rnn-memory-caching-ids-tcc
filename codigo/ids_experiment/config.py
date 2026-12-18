"""Strict configuration contracts. Parsing never opens a dataset or contacts a server."""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from ids_experiment.errors import ExitCode, ExperimentError


class ConfigurationError(ExperimentError):
    def __init__(self, message):
        super().__init__("INVALID_CONFIGURATION", message, ExitCode.CONFIGURATION)


# Registries shared with the modules that implement each option (feature 003).
SPLIT_STRATEGIES = ("global_temporal_fraction_v1", "blocked_temporal_segments_v1")
SYNTHETIC_VARIANTS = ("delayed_bit_v1", "delayed_copy_v1", "entity_interleaved_v1")
MC_ARCHITECTURES = ("gru_mc_continuous_context_gate_v1", "gru_mc_state_key_gate_v2")
SELECTION_METRICS = ("f1", "pr_auc")
# Sequence construction (feature 004): which flows form a window and how far back the
# history may reach. `global` + `block` is the feature 003 construction, byte for byte.
SEQUENCE_KEYS = ("global", "destination_host", "source_host")
SEQUENCE_HISTORIES = ("block", "file")
SEQUENCE_DEFAULTS = {"key": "global", "history": "block"}
# Blocked split positions: the three partitions plus the embargo position (feature 004).
SPLIT_POSITIONS = ("train", "validation", "test", "gap")
# Real sources and the schemas each one may declare (feature 005 adds the corrected
# CSE-CIC-IDS2018). A schema belongs to exactly one source kind so that a profile can never
# read one dataset with another dataset's column contract.
SOURCE_KINDS = ("cicids2017", "cicids2018_improved", "synthetic")
SOURCE_VARIANTS = {
    "cicids2017": ("MachineLearningCSV", "GeneratedLabelledFlows"),
    "cicids2018_improved": ("DistriNet_CNS2022_improved",),
    "synthetic": SYNTHETIC_VARIANTS,
}
SCHEMAS_BY_KIND = {
    "cicids2017": ("cicids2017_numeric_v1", "cicids2017_numeric_v2"),
    "cicids2018_improved": ("cicids2018_improved_v1",),
    "synthetic": ("synthetic_temporal_v1",),
}
# Fields that only the corrected 2018 source declares: the versioned label map (families and
# the Attempted policy) and the official download URL that `acquire` verifies by hash.
LABEL_MAP_KINDS = ("cicids2018_improved",)


def sequence_options(sequence):
    """`key`/`history` of a `sequence` section, with the feature 003 defaults when absent."""
    return {name: sequence.get(name, default) for name, default in SEQUENCE_DEFAULTS.items()}


def _fields(obj, required, *, optional=(), name="configuration"):
    if not isinstance(obj, dict):
        raise ConfigurationError(f"{name} must be an object")
    unknown = set(obj) - set(required) - set(optional)
    if unknown:
        raise ConfigurationError(f"Unknown fields in {name}: {sorted(unknown)}")
    missing = set(required) - set(obj)
    if missing:
        raise ConfigurationError(f"Missing fields in {name}: {sorted(missing)}")


def _integer(value, name, minimum=1):
    if type(value) is not int or value < minimum:
        raise ConfigurationError(f"{name} must be an integer >= {minimum}")


def _number(value, name, minimum=None, maximum=None, *, inclusive_min=True, inclusive_max=True):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ConfigurationError(f"{name} must be a finite number")
    if minimum is not None and (value < minimum or (value == minimum and not inclusive_min)):
        raise ConfigurationError(f"{name} is below the supported range")
    if maximum is not None and (value > maximum or (value == maximum and not inclusive_max)):
        raise ConfigurationError(f"{name} is above the supported range")


def _choice(value, choices, name):
    if value not in choices:
        raise ConfigurationError(f"{name} has an unsupported value")


def _string(value, name):
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ConfigurationError(f"{name} must be a nonempty string")


def _boolean(value, name):
    if type(value) is not bool:
        raise ConfigurationError(f"{name} must be boolean")


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ConfigurationError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise ConfigurationError("Configuration is not valid UTF-8 JSON") from exc


def _canonical(data):
    try:
        return json.dumps(
            data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
    except (TypeError, ValueError) as exc:
        raise ConfigurationError("Configuration contains non-JSON or nonfinite values") from exc


def _validate_embargo(pattern):
    """A pattern that declares an embargo must keep Train off every Validation/Test edge.

    The pattern is applied cyclically inside each file, so the last and the first positions
    are neighbours too (MR-303): `[..., test]` followed by `[train, ...]` would put a Test
    segment right before a Train segment of the next cycle. Patterns without `gap` are the
    feature 003 contract and are never constrained here.
    """
    if "gap" not in pattern:
        return
    for index, current in enumerate(pattern):
        following = pattern[(index + 1) % len(pattern)]
        if {current, following} & {"validation", "test"} and "train" in (current, following):
            raise ConfigurationError(
                "split.pattern declares gap segments but leaves a Train segment adjacent to "
                f"Validation/Test at positions {index}->{(index + 1) % len(pattern)} "
                "(the pattern is cyclic; end it with gap)"
            )


def _validate_real_source_fields(source, experiment_kind):
    """Label map, download URL and file selection: which real sources may declare them.

    `label_map` is mandatory for the corrected 2018 source (families and the Attempted
    policy are versioned there) and forbidden elsewhere. `download_url` never carries a
    credential. `selected_files` restricts a preparation to a subset of the inventoried
    files and is a development-only device (one-day audits, budget smokes): a final
    experiment always admits the whole source.
    """
    requires_label_map = source["kind"] in LABEL_MAP_KINDS
    if requires_label_map != ("label_map" in source):
        raise ConfigurationError(
            "source.label_map is required for cicids2018_improved and forbidden otherwise"
        )
    if "label_map" in source:
        _string(source["label_map"], "source.label_map")
    if "download_url" in source:
        _string(source["download_url"], "source.download_url")
        parsed = urlsplit(source["download_url"])
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or "@" in parsed.netloc
            or parsed.username
            or any(
                marker in source["download_url"].lower()
                for marker in ("token=", "key=", "secret=", "password=")
            )
        ):
            raise ConfigurationError(
                "source.download_url must be a plain https URL without credentials"
            )
    if "selected_files" in source:
        if experiment_kind != "development":
            raise ConfigurationError(
                "source.selected_files restricts the source to a subset: development only"
            )
        files = source["selected_files"]
        if (
            not isinstance(files, list)
            or not files
            or any(not isinstance(item, str) or not item for item in files)
            or len(set(files)) != len(files)
        ):
            raise ConfigurationError(
                "source.selected_files must be a nonempty list of distinct inventory paths"
            )


def _validate_experiment(data):
    sections = {
        "source",
        "split",
        "preprocessing",
        "sequence",
        "models",
        "model",
        "training",
        "evaluation",
        "reproducibility",
        "runtime",
        "tracking",
        "development_limits",
        "schema_version",
        "experiment_kind",
    }
    _fields(data, sections)
    _integer(data["schema_version"], "schema_version")
    _choice(data["schema_version"], [1], "schema_version")
    _choice(data["experiment_kind"], ["development", "final"], "experiment_kind")

    source = data["source"]
    _fields(
        source,
        ["kind", "variant", "root", "inventory", "temporal_evidence", "encoding"],
        optional=[
            "generation_seed",
            "num_blocks",
            "num_features",
            "block_length",
            "num_entities",
            "shortcut_by_source",
            "label_map",
            "download_url",
            "selected_files",
        ],
        name="source",
    )
    _choice(source["kind"], SOURCE_KINDS, "source.kind")
    for key in ["root", "inventory", "temporal_evidence", "encoding"]:
        _string(source[key], f"source.{key}")
    _choice(source["variant"], SOURCE_VARIANTS[source["kind"]], "source.variant")
    _validate_real_source_fields(source, data["experiment_kind"])
    synthetic_fields = {"generation_seed", "num_blocks", "num_features"}
    if source["kind"] == "synthetic":
        if data["experiment_kind"] != "development" or not synthetic_fields <= source.keys():
            raise ConfigurationError(
                "Synthetic source requires development and generation parameters"
            )
        for key in synthetic_fields:
            _integer(source[key], f"source.{key}", minimum=0 if key == "generation_seed" else 1)
        # delayed_copy_v1 and entity_interleaved_v1 blocks are longer than one window;
        # delayed_bit_v1 blocks are one window each and therefore never declare a length.
        long_blocks = source["variant"] in ("delayed_copy_v1", "entity_interleaved_v1")
        if long_blocks:
            if "block_length" not in source:
                raise ConfigurationError(f"{source['variant']} requires source.block_length")
            _integer(source["block_length"], "source.block_length")
        elif "block_length" in source:
            raise ConfigurationError("block_length is only valid for long-block variants")
        if source["variant"] == "entity_interleaved_v1":
            if "num_entities" not in source:
                raise ConfigurationError("entity_interleaved_v1 requires source.num_entities")
            _integer(source["num_entities"], "source.num_entities", minimum=2)
            if "shortcut_by_source" in source:
                _boolean(source["shortcut_by_source"], "source.shortcut_by_source")
        elif {"num_entities", "shortcut_by_source"} & source.keys():
            raise ConfigurationError("Entity parameters are only valid for entity_interleaved_v1")
    elif (synthetic_fields | {"block_length", "num_entities", "shortcut_by_source"}) & (
        source.keys()
    ):
        raise ConfigurationError("Generation parameters are only valid for synthetic sources")

    split = data["split"]
    if not isinstance(split, dict):
        raise ConfigurationError("split must be an object")
    _choice(split.get("strategy"), SPLIT_STRATEGIES, "split.strategy")
    if split["strategy"] == "global_temporal_fraction_v1":
        _fields(split, ["strategy", "fractions"], name="split")
        if not isinstance(split["fractions"], list) or len(split["fractions"]) != 3:
            raise ConfigurationError("split.fractions must contain three values")
        for fraction in split["fractions"]:
            _number(fraction, "split.fractions", 0, 1, inclusive_min=False, inclusive_max=False)
        if not math.isclose(sum(split["fractions"]), 1, abs_tol=1e-12, rel_tol=0):
            raise ConfigurationError("split.fractions must sum to one")
    else:
        _fields(split, ["strategy", "segment_seconds", "pattern"], name="split")
        _integer(split["segment_seconds"], "split.segment_seconds")
        pattern = split["pattern"]
        if (
            not isinstance(pattern, list)
            or len(pattern) < 3
            or any(entry not in SPLIT_POSITIONS for entry in pattern)
            or not {"train", "validation", "test"} <= set(pattern)
        ):
            raise ConfigurationError(
                "split.pattern must list train/validation/test segments, each at least once"
            )
        _validate_embargo(pattern)

    preprocessing = data["preprocessing"]
    _fields(
        preprocessing,
        [
            "schema",
            "drop_identifiers",
            "drop_ports",
            "invalid_to_missing",
            "drop_all_missing_train",
            "imputation",
            "drop_constant_train",
            "scaler",
            "chunk_rows",
            "output_dtype",
        ],
        name="preprocessing",
    )
    _choice(preprocessing["schema"], SCHEMAS_BY_KIND[source["kind"]], "preprocessing.schema")
    for key in [
        "drop_identifiers",
        "drop_ports",
        "invalid_to_missing",
        "drop_all_missing_train",
        "drop_constant_train",
    ]:
        if preprocessing[key] is not True:
            raise ConfigurationError(f"preprocessing.{key} must remain enabled")
    for key, value in [
        ("imputation", "train_median"),
        ("scaler", "standard"),
        ("output_dtype", "float32"),
    ]:
        _choice(preprocessing[key], [value], f"preprocessing.{key}")
    _integer(preprocessing["chunk_rows"], "preprocessing.chunk_rows")

    _fields(
        data["sequence"],
        ["length", "stride", "train_stride"],
        optional=["key", "history"],
        name="sequence",
    )
    for key, value in data["sequence"].items():
        if key in ("key", "history"):
            continue
        _integer(value, f"sequence.{key}")
    sequence = sequence_options(data["sequence"])
    _choice(sequence["key"], SEQUENCE_KEYS, "sequence.key")
    _choice(sequence["history"], SEQUENCE_HISTORIES, "sequence.history")
    if sequence["key"] == "source_host" and data["experiment_kind"] != "development":
        raise ConfigurationError(
            "sequence.key = source_host is an identity-shortcut ablation: development only"
        )
    if sequence["history"] == "block" and sequence["key"] != "global":
        raise ConfigurationError(
            "Entity-keyed sequences require sequence.history = file (block is the 003 rule)"
        )
    if data["source"]["kind"] == "synthetic" and "block_length" in data["source"]:
        if data["source"]["block_length"] <= data["sequence"]["length"]:
            raise ConfigurationError(
                f"{data['source']['variant']} blocks must be longer than one window "
                "(block_length > length)"
            )
    if not isinstance(data["models"], list) or data["models"] != ["gru", "gru_mc"]:
        raise ConfigurationError("models must declare the controlled pair [gru, gru_mc]")
    model = data["model"]
    _fields(
        model,
        [
            "hidden_size",
            "num_layers",
            "dropout",
            "segment_size",
            "gate_size",
            "mc_architecture_version",
        ],
        name="model",
    )
    for key in ["hidden_size", "num_layers", "segment_size", "gate_size"]:
        _integer(model[key], f"model.{key}")
    _number(model["dropout"], "model.dropout", 0, 1, inclusive_max=False)
    _choice(model["mc_architecture_version"], MC_ARCHITECTURES, "model.mc_architecture_version")

    train = data["training"]
    _fields(
        train,
        [
            "batch_size",
            "max_epochs",
            "optimizer",
            "learning_rate",
            "weight_decay",
            "betas",
            "eps",
            "loss",
            "class_weight",
            "gradient_clip_norm",
            "early_stopping",
            "selection",
            "checkpoint_every_epochs",
        ],
        name="training",
    )
    for key in ["batch_size", "max_epochs", "checkpoint_every_epochs"]:
        _integer(train[key], f"training.{key}")
    if train["checkpoint_every_epochs"] != 1:
        raise ConfigurationError("The resume protocol requires a checkpoint after every epoch")
    _choice(train["optimizer"], ["adamw"], "training.optimizer")
    _choice(train["loss"], ["bce_with_logits"], "training.loss")
    _choice(
        train["class_weight"], ["train_sequence_negatives_over_positives"], "training.class_weight"
    )
    for key in ["learning_rate", "eps"]:
        _number(train[key], f"training.{key}", 0, inclusive_min=False)
    _number(train["weight_decay"], "training.weight_decay", 0)
    if train["gradient_clip_norm"] is not None:
        _number(train["gradient_clip_norm"], "training.gradient_clip_norm", 0, inclusive_min=False)
    if not isinstance(train["betas"], list) or len(train["betas"]) != 2:
        raise ConfigurationError("AdamW requires two betas")
    for beta in train["betas"]:
        _number(beta, "training.betas", 0, 1, inclusive_max=False)
    stop = train["early_stopping"]
    _fields(stop, ["enabled", "patience", "min_delta"], name="early_stopping")
    _boolean(stop["enabled"], "early_stopping.enabled")
    _integer(stop["patience"], "early_stopping.patience")
    _number(stop["min_delta"], "early_stopping.min_delta", 0)
    selection = train["selection"]
    _fields(selection, ["metric", "direction", "tie"], name="selection")
    _choice(selection["metric"], SELECTION_METRICS, "selection.metric")
    for key, value in [("direction", "max"), ("tie", "earliest_epoch")]:
        _choice(selection[key], [value], f"selection.{key}")

    evaluation = data["evaluation"]
    _fields(
        evaluation,
        [
            "batch_size",
            "threshold",
            "warmup_batches",
            "benchmark_passes",
            "cache_inspection",
            "precision",
            "latency_scope",
            "quantile_min_batches",
        ],
        name="evaluation",
    )
    for key in ["batch_size", "warmup_batches", "benchmark_passes"]:
        _integer(evaluation[key], f"evaluation.{key}")
    _number(evaluation["threshold"], "evaluation.threshold", 0, 1)
    if evaluation["cache_inspection"] is not False:
        raise ConfigurationError("Cache inspection must be excluded from evaluation benchmarks")
    _choice(evaluation["precision"], ["float32"], "evaluation.precision")
    _choice(evaluation["latency_scope"], ["forward_batch"], "evaluation.latency_scope")
    _fields(evaluation["quantile_min_batches"], ["p50", "p95", "p99"], name="quantile_min_batches")
    for key, value in evaluation["quantile_min_batches"].items():
        _integer(value, f"quantile_min_batches.{key}")

    reproducibility = data["reproducibility"]
    _fields(
        reproducibility,
        ["seeds", "determinism", "num_workers", "cudnn_benchmark", "cpu_threads"],
        name="reproducibility",
    )
    seeds = reproducibility["seeds"]
    if not isinstance(seeds, list) or not seeds:
        raise ConfigurationError("At least one explicit seed is required")
    for seed in seeds:
        _integer(seed, "seed", minimum=0)
        if seed >= 2**32:
            raise ConfigurationError("Seeds must be less than 2**32")
    if len(set(seeds)) != len(seeds):
        raise ConfigurationError("Duplicate seeds")
    _choice(reproducibility["determinism"], ["strict"], "reproducibility.determinism")
    _integer(reproducibility["num_workers"], "num_workers", minimum=0)
    if reproducibility["num_workers"] != 0 or reproducibility["cudnn_benchmark"] is not False:
        raise ConfigurationError(
            "Initial deterministic protocol requires workers=0 and no autotuning"
        )
    _integer(reproducibility["cpu_threads"], "cpu_threads")

    runtime = data["runtime"]
    _fields(
        runtime,
        ["device", "results_root", "checkpoints_root"],
        optional=["context_placement"],
        name="runtime",
    )
    _choice(runtime["device"], ["auto", "cpu", "mps", "cuda"], "runtime.device")
    # Where context rows live while windows are gathered (data/sequences.py#place_context):
    # the same rows either way, so it is operational, like the rest of `runtime`.
    if "context_placement" in runtime:
        _choice(
            runtime["context_placement"],
            ["mmap", "memory", "device", "auto"],
            "runtime.context_placement",
        )
    for key in ["results_root", "checkpoints_root"]:
        _string(runtime[key], f"runtime.{key}")
    _fields(data["tracking"], ["mode", "profile"], name="tracking")
    _choice(data["tracking"]["mode"], ["online", "deferred"], "tracking.mode")
    _string(data["tracking"]["profile"], "tracking.profile")
    limits = data["development_limits"]
    _fields(
        limits,
        ["rows_per_file", "max_train_batches", "max_eval_batches"],
        name="development_limits",
    )
    for key, value in limits.items():
        if value is not None:
            _integer(value, f"development_limits.{key}")
            if data["experiment_kind"] == "final":
                raise ConfigurationError("Final experiments cannot use development limits")


@dataclass(frozen=True)
class ExperimentConfig:
    """Immutable canonical payload; callers receive independent effective copies."""

    payload: str

    def __post_init__(self):
        _validate_experiment(json.loads(self.payload))
        _canonical(json.loads(self.payload))

    @classmethod
    def from_dict(cls, data):
        return cls(_canonical(data))

    def to_dict(self):
        return json.loads(self.payload)

    def effective(self, *, model, seed, device=None):
        data = self.to_dict()
        if model not in data["models"] or seed not in data["reproducibility"]["seeds"]:
            raise ConfigurationError("Model and seed must belong to the declared experiment")
        _integer(seed, "seed", minimum=0)
        data["model_name"], data["seed"] = model, seed
        data["sequence"].update(sequence_options(data["sequence"]))
        data["model"]["recurrent_dropout"] = (
            data["model"]["dropout"] if data["model"]["num_layers"] > 1 else 0.0
        )
        if model == "gru":
            data["model"]["segment_size"] = None
            data["model"]["gate_size"] = None
            data["model"]["mc_architecture_version"] = None
        if device is not None:
            _choice(device, ["auto", "cpu", "mps", "cuda"], "device")
            data["runtime"]["device"] = device
        return data


@dataclass(frozen=True)
class TrackingProfile:
    """A static local-only transport profile, not a server connection."""

    payload: str

    def __post_init__(self):
        data = json.loads(self.payload)
        _fields(
            data,
            [
                "schema_version",
                "tracking_uri",
                "storage_root",
                "backend",
                "database_filename",
                "artifacts_directory",
                "workers",
                "http_timeout_seconds",
                "http_max_retries",
                "reconciliation_max_attempts",
                "sync_deadline_seconds",
                "max_events_per_sync",
                "max_artifact_bytes",
            ],
            name="tracking profile",
        )
        for key in ["schema_version", "workers"]:
            _integer(data[key], key)
            _choice(data[key], [1], key)
        _choice(data["backend"], ["sqlite"], "backend")
        _integer(data["http_max_retries"], "http_max_retries", minimum=0)
        if data["http_max_retries"] != 0:
            raise ConfigurationError("Automatic HTTP retries must be disabled")
        for key in ["reconciliation_max_attempts", "max_events_per_sync", "max_artifact_bytes"]:
            _integer(data[key], key)
        for key in ["http_timeout_seconds", "sync_deadline_seconds"]:
            _number(data[key], key, 0, inclusive_min=False)
        uri = data["tracking_uri"]
        _string(uri, "tracking_uri")
        try:
            parsed = urlsplit(uri)
            port = parsed.port
            valid = (
                parsed.scheme == "http"
                and parsed.hostname in ("127.0.0.1", "localhost")
                and parsed.username is None
                and parsed.password is None
                and parsed.path in ("", "/")
                and "?" not in uri
                and "#" not in uri
                and (port is None or 1 <= port <= 65535)
            )
        except ValueError as exc:
            raise ConfigurationError("Malformed local tracking URI") from exc
        if not valid:
            raise ConfigurationError(
                "Tracking URI must be an HTTP loopback endpoint without secrets"
            )
        _string(data["storage_root"], "storage_root")
        if "://" in data["storage_root"]:
            raise ConfigurationError("Tracking storage must be local")
        for key in ["database_filename", "artifacts_directory"]:
            _string(data[key], key)
            path = Path(data[key])
            if path.is_absolute() or ".." in path.parts or path == Path("."):
                raise ConfigurationError(f"{key} must stay within storage_root")
        if len(Path(data["database_filename"]).parts) != 1:
            raise ConfigurationError("database_filename must be a filename")
        if data["database_filename"] == data["artifacts_directory"]:
            raise ConfigurationError("Database and artifact paths must differ")

    @classmethod
    def from_dict(cls, data):
        return cls(_canonical(data))

    def to_dict(self):
        return json.loads(self.payload)


def load_config(path) -> ExperimentConfig:
    return ExperimentConfig.from_dict(_read_json(path))


def load_tracking_profile(path) -> TrackingProfile:
    return TrackingProfile.from_dict(_read_json(path))
