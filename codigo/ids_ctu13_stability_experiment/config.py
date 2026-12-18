"""Recipes, experiment names, profiles and the feature 010 pins of feature 011 (plan R-01 to R-03).

A feature 011 profile is the feature 010 `grid010-L<L>` profile with the RNN alone and a
stabilized learning rate (spec, Clarifications 2026-10-15; plan R-02). It is validated by the
feature 010 profile class, which accepts the single-RNN model set, and a final profile must
differ from its `grid010-L<L>` only in the fields of R-02 (`ALLOWED`).

The pins are the sealed feature 010 records the feature is conditioned on (plan R-03): the
approved gate decision, the C&C-only view record and the grid summary. They are read through this
module at call time, so tests can point them at a synthetic feature 010.
"""

import re
from pathlib import Path

from ids_ctu13_experiment.config import ConfigurationError
from ids_ctu13_sparse_experiment.config import load_profile as load_profile_010
from ids_experiment.errors import ExitCode, ExperimentError
from ids_unraveled_experiment.config import read_strict_json

RECIPES = {"lr3e-4": 3e-4, "lr1e-4": 1e-4}
LENGTHS = (256, 1024, 4096)
VIEW = "cc_only"
NAME = re.compile(r"stab011-(?P<recipe>lr3e-4|lr1e-4)-L(?P<length>[1-9]\d*)")

# Sealed feature 010 records (results/ctu010/design3/, imported on 2026-10-15).
DECISION_010_SHA256 = "b5b3852da8545516ab6269f49495a6540771a8d881065288067d7aa0cacd3a4b"
VIEW_010_SHA256 = "8f4bcbc555ae20e24e94645412b4de43095b8a24d342db4514d223a655669ed7"
VIEW_HASH = "024b6b88aa4117490a42add71210e5c0a3b280d2fb6dc801301186b4a0de3609"
SUMMARY_010_RECORD_HASH = "61f6df15b6bc075f8df9b23b035f0a17990bea632fb48515525b29e29555b9b8"

CONFIGS = Path(__file__).resolve().parents[2] / "configs"
# Fields a final profile may change from its `grid010-L<L>` (plan R-02); `runtime` is operational.
ALLOWED = (
    "models",
    "model.segment_size",
    "model.gate_size",
    "model.mc_architecture_version",
    "training.learning_rate",
    "gate.decision_sha256",
)


class ReferenceMismatch(ExperimentError):
    """A feature 010 record is missing or is not the pinned one."""

    def __init__(self, message):
        super().__init__("REFERENCE_MISMATCH", message, ExitCode.ARTIFACT)


def parse_experiment_id(experiment_id):
    """`(recipe, length)` of a feature 011 experiment name; anything else is refused.

    Any L ≥ 1 is a name (development runs on the fixture use short windows); a final profile
    must be at one of `LENGTHS` (`check_profile`).
    """
    match = NAME.fullmatch(experiment_id)
    if not match or int(match["length"]) < 1:
        raise ConfigurationError(f"{experiment_id} is not stab011-(lr3e-4|lr1e-4)-L<L>")
    return match["recipe"], int(match["length"])


def _flatten(value, prefix=""):
    if not isinstance(value, dict):
        return {prefix: value}
    flat = {}
    for key, item in value.items():
        flat.update(_flatten(item, f"{prefix}.{key}" if prefix else key))
    return flat


def differences(profile, reference):
    """Dotted fields that differ between two profiles, `runtime.*` excluded."""
    left, right = _flatten(profile), _flatten(reference)
    return sorted(
        key
        for key in set(left) | set(right)
        if not key.startswith("runtime.") and left.get(key, KeyError) != right.get(key, KeyError)
    )


def check_profile(data, experiment_id, *, grid010=None):
    """The checks of feature 011 over a profile dictionary (the 010 checks run separately)."""
    recipe, length = parse_experiment_id(experiment_id)
    if data["models"] != ["rnn"]:
        raise ConfigurationError("A feature 011 profile trains the RNN alone")
    if data["model"]["length"] != length:
        raise ConfigurationError(f"{experiment_id} runs at L = {length}")
    if data["training"]["learning_rate"] != RECIPES[recipe]:
        raise ConfigurationError(f"{experiment_id} uses learning_rate {RECIPES[recipe]}")
    if data["experiment_kind"] == "final":
        if length not in LENGTHS:
            raise ConfigurationError(f"A final experiment runs at L in {LENGTHS}")
        if grid010 is None:
            grid010 = read_strict_json(CONFIGS / "ctu010" / "final" / f"grid010-L{length}.json")
        extra = [key for key in differences(data, grid010) if key not in ALLOWED]
        if extra:
            raise ConfigurationError(f"The profile differs from grid010-L{length} in {extra}")
    return recipe, length


def load_profile(path, experiment_id):
    config = load_profile_010(path)
    check_profile(config.to_dict(), experiment_id)
    return config
