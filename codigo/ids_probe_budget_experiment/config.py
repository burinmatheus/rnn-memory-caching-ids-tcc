"""Profiles, experiment names and the feature 007 pins of feature 013 (plan R-01, R-02).

A feature 013 profile is a feature 007 `probe007-L<L>` profile with the GRU and the GRU + MC only,
60 epochs, seeds 42-47 and 4 seeds required. The feature 007 validator demands the four models, so
`ProbeBudgetConfig` validates a copy with the four models (every other feature 007 rule applies
unchanged) and then requires the two. A final profile may differ from its `probe007-L<L>` only in
those fields (`ALLOWED`) and in the runtime roots. The pins are read at call time, so tests can point
them at a synthetic feature 007.
"""

import copy
import json
import re
from pathlib import Path

from ids_experiment.config import ConfigurationError
from ids_experiment.errors import ExitCode, ExperimentError
from ids_probe_experiment.config import MODELS as MODELS_007
from ids_probe_experiment.config import ProbeConfig, _validate

MODELS = ["gru", "gru_mc"]
LENGTHS = (1024, 4096)
NAME = re.compile(r"probe013-L(?P<length>[1-9]\d*)")
CONFIGS = Path(__file__).resolve().parents[2] / "configs"
ALLOWED = (
    "models",
    "training.max_epochs",
    "reproducibility.seeds",
    "learning_criterion.seeds_required",
)

# Sealed feature 007 records (results/probe007/, gate 5 accepted).
PREPARATION_007_SHA256 = "a8a818329d6fa28335a95aae97f1781929d219a525d724340406a6db2f5a52f0"
PROBE_007_SHA256 = {
    1024: "dd65096b008d9715fbde1c515832fbc486f4562b759c56a4bef183d5be9f2602",
    4096: "8045dfa06e7ce659e24ce9c0a229ffbbf466538a159e4d6b8c13a49667e06623",
}
SUMMARY_007_SHA256 = "fe3ad1dfc55647f44bfb8f4cd50602f78b12e1e0233ce8687711da0c49a1bf93"
L_STAR_007 = {"gru": 256, "gru_mc": 4096}


class ReferenceMismatch(ExperimentError):
    def __init__(self, message):
        super().__init__("REFERENCE_MISMATCH", message, ExitCode.ARTIFACT)


class ProbeBudgetConfig(ProbeConfig):
    @classmethod
    def from_dict(cls, data):
        data = copy.deepcopy(data)
        if data.get("models") != MODELS:
            raise ConfigurationError(f"A feature 013 profile trains {MODELS}")
        _validate({**copy.deepcopy(data), "models": list(MODELS_007)})
        return cls(data)


def parse_experiment_id(experiment_id):
    match = NAME.fullmatch(experiment_id)
    if not match:
        raise ConfigurationError(f"{experiment_id} is not probe013-L<L>")
    return int(match["length"])


def _flatten(value, prefix=""):
    if not isinstance(value, dict):
        return {prefix: value}
    flat = {}
    for key, item in value.items():
        flat.update(_flatten(item, f"{prefix}.{key}" if prefix else key))
    return flat


def differences(profile, reference):
    left, right = _flatten(profile), _flatten(reference)
    return sorted(
        key
        for key in set(left) | set(right)
        if not key.startswith("runtime.") and left.get(key, KeyError) != right.get(key, KeyError)
    )


def check_profile(data, experiment_id):
    length = parse_experiment_id(experiment_id)
    if data["probe"]["length"] != length:
        raise ConfigurationError(f"{experiment_id} runs at L = {length}")
    if data["experiment_kind"] == "final":
        if length not in LENGTHS:
            raise ConfigurationError(f"A final experiment runs at L in {LENGTHS}")
        reference = json.loads(
            (CONFIGS / "probe007" / "final" / f"probe007-L{length}.json").read_text()
        )
        extra = [key for key in differences(data, reference) if key not in ALLOWED]
        if extra:
            raise ConfigurationError(f"The profile differs from probe007-L{length} in {extra}")
    return length


def load_profile(path, experiment_id):
    config = ProbeBudgetConfig.from_dict(json.loads(Path(path).read_text()))
    check_profile(config.to_dict(), experiment_id)
    return config
