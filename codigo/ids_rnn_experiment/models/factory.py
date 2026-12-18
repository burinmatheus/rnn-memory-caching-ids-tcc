# Copied from src/ids_experiment/models/factory.py at bcce942 (feature 006, option B).
# Source sha256: 4b5600f7512c275c6fb6fbb954259d22facde1faa69263d74c7ab23671951c1d
# Changes: listed in src/ids_rnn_experiment/COPIES.json; nothing else differs.
"""Reproducible initialization isolated from the training and sampler RNGs."""

import hashlib
from dataclasses import dataclass

import torch

from ids_rnn_experiment.config import ConfigurationError
from ids_rnn_experiment.models.rnn import RNNClassifier
from ids_rnn_experiment.models.rnn_memory_caching import RNNMemoryCachingClassifier


def state_hash(state):
    digest = hashlib.sha256()
    for name, tensor in sorted(state.items()):
        value = tensor.detach().cpu().contiguous()
        digest.update(f"{name}\0{value.dtype}\0{tuple(value.shape)}\0".encode())
        digest.update(value.numpy().tobytes())
    return digest.hexdigest()


def _backbone_state(model):
    """The RNN + classification head shared, by construction, between both architectures."""
    return {
        key: value
        for key, value in model.state_dict().items()
        if key.split(".", 1)[0] in ("rnn", "classifier")
    }


@dataclass(frozen=True)
class ModelBuild:
    model: torch.nn.Module
    initialization_hash: str
    common_backbone_hash: str
    parameter_count: int
    common_seed: int
    gate_seed: int | None


def build_model(configuration, *, input_size):
    parameters = configuration["model"]
    seed = configuration["seed"]
    model_name = configuration["model_name"]
    if model_name not in ("rnn", "rnn_mc"):
        raise ConfigurationError(f"Unsupported model_name: {model_name!r}")
    # Only the CPU default generator is changed. No accelerator RNG is consumed here.
    with torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(seed)
        backbone = RNNClassifier(
            input_size,
            hidden_size=parameters["hidden_size"],
            num_layers=parameters["num_layers"],
            dropout=parameters["dropout"],
        )
        if model_name == "rnn":
            model, gate_seed = backbone, None
        else:
            model = RNNMemoryCachingClassifier(
                input_size,
                hidden_size=parameters["hidden_size"],
                num_layers=parameters["num_layers"],
                segment_size=parameters["segment_size"],
                gate_size=parameters["gate_size"],
                dropout=parameters["dropout"],
                architecture_version=parameters["mc_architecture_version"],
            )
            # Only the initial states genuinely common to both architectures are copied;
            # the gate is not part of the baseline and gets its own, separate seeding below.
            model.rnn.load_state_dict(backbone.rnn.state_dict())
            model.classifier.load_state_dict(backbone.classifier.state_dict())
            gate_seed = seed
            with torch.random.fork_rng(devices=[]):
                torch.random.default_generator.manual_seed(gate_seed)
                model.query_projection.reset_parameters()
                model.segment_projection.reset_parameters()
    return ModelBuild(
        model,
        state_hash(model.state_dict()),
        state_hash(_backbone_state(model)),
        sum(parameter.numel() for parameter in model.parameters()),
        seed,
        gate_seed,
    )
