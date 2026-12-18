"""Validated profile of the planted-dependency probe (contracts/configuration.md).

One profile per distance L; the four final profiles differ only in `probe.length`. The
validation helpers and `ConfigurationError` are those of feature 005, imported unchanged.
"""

import copy
import json
from dataclasses import dataclass

from ids_experiment.config import (
    ConfigurationError,
    _boolean,
    _canonical,
    _choice,
    _fields,
    _integer,
    _number,
    _read_json,
    _string,
)

MODELS = ("gru", "gru_mc", "rnn", "rnn_mc")
MC_MODELS = {"gru_mc": "gru", "rnn_mc": "rnn"}
MC_ARCHITECTURES = {"gru_mc": "gru_mc_state_key_gate_v2", "rnn_mc": "rnn_mc_state_key_gate_v2"}
PARTITION_RULES = ("capture_day_index_mod5_v1", "list_split_v1")
FINAL_PARTITION_RULE = "capture_day_index_mod5_v1"
PROBE_PARTITIONS = ("train", "validation", "test")
PLACEMENTS = ("auto", "device", "memory")
DEVICES = ("auto", "cpu", "mps", "cuda")

TOP_LEVEL = (
    "schema_version",
    "experiment_kind",
    "probe",
    "preparation",
    "models",
    "model",
    "training",
    "learning_criterion",
    "evaluation",
    "reproducibility",
    "development_limits",
    "runtime",
    "tracking",
)


def _validate_probe(probe, experiment_kind):
    _fields(
        probe,
        (
            "length",
            "pairs",
            "generation_seed",
            "partition_rule",
            "background",
            "triggers",
        ),
        name="probe",
    )
    _integer(probe["length"], "probe.length", minimum=2)
    _fields(probe["pairs"], PROBE_PARTITIONS, name="probe.pairs")
    for name in PROBE_PARTITIONS:
        _integer(probe["pairs"][name], f"probe.pairs.{name}")
    _integer(probe["generation_seed"], "probe.generation_seed", minimum=0)
    _choice(probe["partition_rule"], PARTITION_RULES, "probe.partition_rule")
    if experiment_kind == "final" and probe["partition_rule"] != FINAL_PARTITION_RULE:
        raise ConfigurationError("A final profile must partition the probe by capture day")
    background = probe["background"]
    _fields(background, ("source_partition", "label", "key"), name="probe.background")
    if background != {"source_partition": "train", "label": "benign", "key": "destination_host"}:
        raise ConfigurationError("The background is the benign real Train destination history")
    triggers = probe["triggers"]
    _fields(
        triggers,
        ("source_partition", "attempted", "min_family_rows", "bucket_split", "family_sampling"),
        name="probe.triggers",
    )
    if triggers["source_partition"] != "train" or triggers["attempted"] is not False:
        raise ConfigurationError("Triggers are real Train attack flows that are not Attempted")
    _integer(triggers["min_family_rows"], "probe.triggers.min_family_rows")
    split = triggers["bucket_split"]
    if (
        not isinstance(split, list)
        or len(split) != 3
        or any(type(value) not in (int, float) or value <= 0 for value in split)
        or abs(sum(split) - 1.0) > 1e-9
    ):
        raise ConfigurationError("probe.triggers.bucket_split must be three positive shares of 1")
    _choice(triggers["family_sampling"], ("uniform",), "probe.triggers.family_sampling")


def _validate_preparation(preparation, experiment_kind):
    _fields(preparation, ("portable_identity_sha256", "preparation_hash"), name="preparation")
    for name in ("portable_identity_sha256", "preparation_hash"):
        value = preparation[name]
        if value is None and experiment_kind == "final":
            raise ConfigurationError(f"A final profile must pin preparation.{name}")
        if value is not None:
            _string(value, f"preparation.{name}")


def _validate_model(model, length):
    _fields(
        model,
        (
            "hidden_size",
            "num_layers",
            "dropout",
            "segment_size",
            "gate_size",
            "mc_architecture_versions",
        ),
        name="model",
    )
    for name in ("hidden_size", "num_layers", "segment_size", "gate_size"):
        _integer(model[name], f"model.{name}")
    _number(model["dropout"], "model.dropout", 0, 1, inclusive_max=False)
    if model["mc_architecture_versions"] != MC_ARCHITECTURES:
        raise ConfigurationError("Each cache model uses its versioned state-key gate v2")
    if length % model["segment_size"]:
        raise ConfigurationError("probe.length must be a multiple of model.segment_size")


def _validate_training(training, experiment_kind):
    _fields(
        training,
        (
            "optimizer",
            "learning_rate",
            "betas",
            "eps",
            "weight_decay",
            "loss",
            "class_weight",
            "gradient_clip_norm",
            "batch_size",
            "max_epochs",
            "checkpoint_every_epochs",
            "selection",
            "early_stopping",
        ),
        name="training",
    )
    _choice(training["optimizer"], ("adamw",), "training.optimizer")
    _number(training["learning_rate"], "training.learning_rate", 0, inclusive_min=False)
    betas = training["betas"]
    if not isinstance(betas, list) or len(betas) != 2:
        raise ConfigurationError("training.betas must be two numbers")
    for value in betas:
        _number(value, "training.betas", 0, 1, inclusive_max=False)
    _number(training["eps"], "training.eps", 0, inclusive_min=False)
    _number(training["weight_decay"], "training.weight_decay", 0)
    _choice(training["loss"], ("bce_with_logits",), "training.loss")
    _choice(training["class_weight"], ("train_negatives_over_positives",), "training.class_weight")
    _number(training["gradient_clip_norm"], "training.gradient_clip_norm", 0, inclusive_min=False)
    _integer(training["batch_size"], "training.batch_size")
    _integer(training["max_epochs"], "training.max_epochs")
    _integer(training["checkpoint_every_epochs"], "training.checkpoint_every_epochs")
    if training["checkpoint_every_epochs"] != 1:
        raise ConfigurationError("Every epoch is checkpointed (resume from the last epoch)")
    if training["selection"] != {"metric": "pr_auc", "direction": "max", "tie": "earliest_epoch"}:
        raise ConfigurationError("Selection is the earliest best Validation PR-AUC")
    _fields(training["early_stopping"], ("enabled",), name="training.early_stopping")
    _boolean(training["early_stopping"]["enabled"], "training.early_stopping.enabled")
    if training["early_stopping"]["enabled"]:
        raise ConfigurationError("The probe trains a fixed budget without early stopping")


def _validate_learning_criterion(criterion, seeds):
    _fields(criterion, ("metric", "threshold", "seeds_required"), name="learning_criterion")
    _choice(criterion["metric"], ("validation_pr_auc",), "learning_criterion.metric")
    _number(criterion["threshold"], "learning_criterion.threshold", 0, 1, inclusive_min=False)
    _integer(criterion["seeds_required"], "learning_criterion.seeds_required")
    if criterion["seeds_required"] > len(seeds):
        raise ConfigurationError("learning_criterion.seeds_required exceeds the seeds")


def _validate_evaluation(evaluation):
    _fields(
        evaluation,
        (
            "batch_size",
            "threshold",
            "benchmark_passes",
            "warmup_batches",
            "latency_scope",
            "precision",
            "quantile_min_batches",
        ),
        name="evaluation",
    )
    _integer(evaluation["batch_size"], "evaluation.batch_size")
    _number(evaluation["threshold"], "evaluation.threshold", 0, 1)
    _integer(evaluation["benchmark_passes"], "evaluation.benchmark_passes")
    _integer(evaluation["warmup_batches"], "evaluation.warmup_batches", minimum=0)
    _choice(evaluation["latency_scope"], ("forward_batch",), "evaluation.latency_scope")
    _choice(evaluation["precision"], ("float32",), "evaluation.precision")
    quantiles = evaluation["quantile_min_batches"]
    _fields(quantiles, ("p50", "p95", "p99"), name="evaluation.quantile_min_batches")
    for name in ("p50", "p95", "p99"):
        _integer(quantiles[name], f"evaluation.quantile_min_batches.{name}")


def _validate_reproducibility(reproducibility, experiment_kind):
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
    if experiment_kind == "final" and len(seeds) < 3:
        raise ConfigurationError("A final profile declares at least three seeds")
    _choice(reproducibility["determinism"], ("strict",), "reproducibility.determinism")
    if reproducibility["cudnn_benchmark"] is not False:
        raise ConfigurationError("cudnn_benchmark must be false under strict determinism")
    _integer(reproducibility["cpu_threads"], "reproducibility.cpu_threads")
    if reproducibility["num_workers"] != 0:
        raise ConfigurationError("Batches are assembled in-process (num_workers = 0)")


def _validate(data):
    _fields(data, TOP_LEVEL)
    if data["schema_version"] != 1:
        raise ConfigurationError("Unsupported schema_version")
    kind = data["experiment_kind"]
    _choice(kind, ("final", "development"), "experiment_kind")
    _validate_probe(data["probe"], kind)
    _validate_preparation(data["preparation"], kind)
    if data["models"] != list(MODELS):
        raise ConfigurationError("models must declare [gru, gru_mc, rnn, rnn_mc] in this order")
    _validate_model(data["model"], data["probe"]["length"])
    _validate_training(data["training"], kind)
    _validate_reproducibility(data["reproducibility"], kind)
    _validate_learning_criterion(data["learning_criterion"], data["reproducibility"]["seeds"])
    _validate_evaluation(data["evaluation"])
    limits = data["development_limits"]
    _fields(limits, ("max_train_batches",), name="development_limits")
    if limits["max_train_batches"] is not None:
        _integer(limits["max_train_batches"], "development_limits.max_train_batches")
        if kind == "final":
            raise ConfigurationError("A final profile has no development limits")
    runtime = data["runtime"]
    _fields(
        runtime,
        ("results_root", "checkpoints_root", "scratch_root", "context_placement", "device"),
        name="runtime",
    )
    for name in ("results_root", "checkpoints_root", "scratch_root"):
        _string(runtime[name], f"runtime.{name}")
    _choice(runtime["context_placement"], PLACEMENTS, "runtime.context_placement")
    _choice(runtime["device"], DEVICES, "runtime.device")
    if data["tracking"] != {"mode": "disabled"}:
        raise ConfigurationError("Training never publishes: tracking.mode is 'disabled'")
    _canonical(data)


@dataclass(frozen=True)
class ProbeConfig:
    data: dict

    @classmethod
    def from_dict(cls, data):
        data = copy.deepcopy(data)
        _validate(data)
        return cls(data)

    def to_dict(self):
        return copy.deepcopy(self.data)

    def __getitem__(self, key):
        return copy.deepcopy(self.data[key])

    @property
    def length(self):
        return self.data["probe"]["length"]

    def effective(self, *, model, seed, device=None):
        """The run configuration: the factories read `model`, `seed` and `model_name`."""
        if model not in MODELS:
            raise ConfigurationError(f"Unsupported model_name: {model!r}")
        if seed not in self.data["reproducibility"]["seeds"]:
            raise ConfigurationError("The seed is not declared by the profile")
        data = self.to_dict()
        parameters = {
            key: value for key, value in data["model"].items() if key != "mc_architecture_versions"
        }
        if model in MC_MODELS:
            parameters["mc_architecture_version"] = MC_ARCHITECTURES[model]
        else:
            parameters.update(segment_size=None, gate_size=None, mc_architecture_version=None)
        data["model"] = parameters
        data["model_name"] = model
        data["seed"] = seed
        if device is not None:
            data["runtime"]["device"] = device
        return data


def comparison_configuration(data):
    """Scientific controls of a profile: everything but operational paths and run identity."""
    result = json.loads(_canonical(data))
    for name in ("runtime", "tracking", "model_name", "seed"):
        result.pop(name, None)
    return result


def load_config(path) -> ProbeConfig:
    return ProbeConfig.from_dict(_read_json(path))
