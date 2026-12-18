"""Names, the single-RNN+MC profile class, profile checks and the feature 011 pins (plan R-01 to R-03).

A feature 018 profile is the feature 010 `grid010-L<L>` profile with the RNN + Memory Caching
alone and a feature 011 learning rate (spec, Clarifications 2026-10-26; plan R-02). The feature
009 validator knows no `["rnn_mc"]` model set, so `ProfileConfig` validates it as the feature 010
pair `["rnn", "rnn_mc"]` (which requires the cache fields and the gate decision); every other
model set is validated as in feature 010. A final profile must differ from its `grid010-L<L>` only
in `ALLOWED_010`, and from the feature 011 `stab011-<recipe>-L<L>` of the same recipe only in
`ALLOWED_011` (the model and the cache fields), so the cache is the only difference of the pair.

The feature 011 pins are the sealed summary the outcome rule reads; the feature 010 pins are
those of feature 011 (`ids_ctu13_stability_experiment.config`). Both are read at call time, so
tests can point them at synthetic records.
"""

import copy
import re
from dataclasses import dataclass
from pathlib import Path

from ids_ctu13_experiment.config import ConfigurationError
from ids_ctu13_experiment.config import _validate_profile as _validate_009
from ids_ctu13_sparse_experiment.config import ProfileConfig as Profile010
from ids_ctu13_stability_experiment.config import LENGTHS, RECIPES, VIEW, differences
from ids_unraveled_experiment.config import read_strict_json

__all__ = [
    "ALLOWED_010",
    "ALLOWED_011",
    "LENGTHS",
    "RECIPES",
    "VIEW",
    "ConfigurationError",
    "ProfileConfig",
    "check_profile",
    "differences",
    "load_profile",
    "parse_experiment_id",
]

MODELS = ["rnn_mc"]
NAME = re.compile(r"rec018-(?P<recipe>lr3e-4|lr1e-4)-L(?P<length>[1-9]\d*)")

# Sealed feature 011 summary (results/ctu011/summary.json, imported on 2026-10-15).
SUMMARY_011_SHA256 = "b4516f48317bdaed586efcfa4779f61566eb7bd4ccdd22ccbd8f85014f1c0eda"
SUMMARY_011_RECORD_HASH = "29bf3323615c0b7504e91523e1013563d4d0cc2c44326eff5148499accc0ba10"

CONFIGS = Path(__file__).resolve().parents[2] / "configs"
# Fields a final profile may change from its `grid010-L<L>` (plan R-02); `runtime` is operational.
ALLOWED_010 = ("models", "training.learning_rate")
# Fields in which it differs from the feature 011 `stab011-<recipe>-L<L>`: the model and the cache.
ALLOWED_011 = (
    "gate.decision_sha256",
    "model.gate_size",
    "model.mc_architecture_version",
    "model.segment_size",
    "models",
)


@dataclass(frozen=True)
class ProfileConfig(Profile010):
    @classmethod
    def from_dict(cls, data):
        data = copy.deepcopy(data)
        if data.get("models") == MODELS:
            _validate_009({**copy.deepcopy(data), "models": ["rnn", "rnn_mc"]})
            return cls(data)
        return super().from_dict(data)


def parse_experiment_id(experiment_id):
    """`(recipe, length)` of a feature 018 experiment name; anything else is refused.

    Any L ≥ 1 is a name (development runs on the fixture use short windows); a final profile
    must be at one of `LENGTHS` (`check_profile`).
    """
    match = NAME.fullmatch(experiment_id)
    if not match:
        raise ConfigurationError(f"{experiment_id} is not rec018-(lr3e-4|lr1e-4)-L<L>")
    return match["recipe"], int(match["length"])


def check_profile(data, experiment_id, *, grid010=None, stab011=None):
    """The checks of feature 018 over a profile dictionary (the 010 checks run separately)."""
    recipe, length = parse_experiment_id(experiment_id)
    if data["models"] != MODELS:
        raise ConfigurationError("A feature 018 profile trains the RNN + Memory Caching alone")
    if data["model"]["length"] != length:
        raise ConfigurationError(f"{experiment_id} runs at L = {length}")
    if data["training"]["learning_rate"] != RECIPES[recipe]:
        raise ConfigurationError(f"{experiment_id} uses learning_rate {RECIPES[recipe]}")
    if data["experiment_kind"] == "final":
        if length not in LENGTHS:
            raise ConfigurationError(f"A final experiment runs at L in {LENGTHS}")
        if grid010 is None:
            grid010 = read_strict_json(CONFIGS / "ctu010" / "final" / f"grid010-L{length}.json")
        if stab011 is None:
            stab011 = read_strict_json(
                CONFIGS / "ctu011" / "final" / f"stab011-{recipe}-L{length}.json"
            )
        extra = [key for key in differences(data, grid010) if key not in ALLOWED_010]
        if extra:
            raise ConfigurationError(f"The profile differs from grid010-L{length} in {extra}")
        extra = [key for key in differences(data, stab011) if key not in ALLOWED_011]
        if extra:
            raise ConfigurationError(
                f"The profile differs from stab011-{recipe}-L{length} in {extra}"
            )
    return recipe, length


def load_profile(path, experiment_id):
    config = ProfileConfig.from_dict(read_strict_json(path))
    check_profile(config.to_dict(), experiment_id)
    return config
