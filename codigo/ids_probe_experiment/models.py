"""The four probe models, built by the feature 005 and 006 factories imported unchanged."""

from ids_experiment.config import ConfigurationError
from ids_experiment.models.factory import build_model as build_gated
from ids_rnn_experiment.models.factory import build_model as build_gateless

FACTORIES = {
    "gru": build_gated,
    "gru_mc": build_gated,
    "rnn": build_gateless,
    "rnn_mc": build_gateless,
}


def build(effective, *, input_size):
    """`effective` is `ProbeConfig.effective(...)`; returns the factory's `ModelBuild`."""
    name = effective.get("model_name")
    if name not in FACTORIES:
        raise ConfigurationError(f"Unsupported model_name: {name!r}")
    return FACTORIES[name](effective, input_size=input_size)
