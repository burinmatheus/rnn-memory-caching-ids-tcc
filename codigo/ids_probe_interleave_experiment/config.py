"""Profiles, experiment names and the feature 007 pins of feature 015 (plan R-01, R-02).

A feature 015 profile is the feature 007 `probe007-L256` profile with the feature 013 budget (the
GRU and the GRU + MC, 60 epochs, seeds 42-47, 4 seeds required) and a top-level `interleave` block.
The `probe` block stays the feature 007 one, which locates and checks the base probe. The feature
007 validator demands the four models and knows no `interleave` block, so `ProbeInterleaveConfig`
validates a copy without the block and with the four models, then checks the block. The pins are
read at call time, so tests can point them at a synthetic feature 007.
"""

import copy
import json
import re
from pathlib import Path

from ids_experiment.config import ConfigurationError
from ids_experiment.errors import ExitCode, ExperimentError
from ids_probe_budget_experiment.config import differences
from ids_probe_experiment.config import MODELS as MODELS_007
from ids_probe_experiment.config import ProbeConfig, _validate

MODELS = ["gru", "gru_mc"]
KS = (1, 4, 16)
BASE_LENGTH = 256
SEED = 15015
POSITIVE_RATE = 0.5
POLICY = "other_pair_avoid_same_host"
FEATURE = "is_target_host"
NAME = re.compile(r"probe015-K(?P<k>[1-9]\d*)")
CONFIGS = Path(__file__).resolve().parents[2] / "configs"
INTERLEAVE_FIELDS = ("k", "distance", "seed", "distractor_positive_rate", "distractor_policy")
ALLOWED = (
    "models",
    "training.max_epochs",
    "reproducibility.seeds",
    "learning_criterion.seeds_required",
)
FINAL_BUDGET = {
    "training.max_epochs": 60,
    "reproducibility.seeds": [42, 43, 44, 45, 46, 47],
    "learning_criterion.seeds_required": 4,
}

# Sealed feature 007 records (results/probe007/, gate 5 accepted).
PREPARATION_007_SHA256 = "a8a818329d6fa28335a95aae97f1781929d219a525d724340406a6db2f5a52f0"
PROBE_007_SHA256 = {256: "07d56d34792df5624fb89a8066ce88c999eeb20cc935c4553186a86d2464f845"}
SUMMARY_007_SHA256 = "fe3ad1dfc55647f44bfb8f4cd50602f78b12e1e0233ce8687711da0c49a1bf93"


class ReferenceMismatch(ExperimentError):
    def __init__(self, message):
        super().__init__("REFERENCE_MISMATCH", message, ExitCode.ARTIFACT)


class InterleaveMismatch(ExperimentError):
    def __init__(self, message):
        super().__init__("INTERLEAVE_MISMATCH", message, ExitCode.ARTIFACT)


def _check_interleave(block, length, segment_size, kind):
    if not isinstance(block, dict) or sorted(block) != sorted(INTERLEAVE_FIELDS):
        raise ConfigurationError(f"interleave must declare exactly {list(INTERLEAVE_FIELDS)}")
    k = block["k"]
    if type(k) is not int or k < 1 or k > 255:
        raise ConfigurationError("interleave.k must be an integer in 1..255")
    if block["distance"] != length:
        raise ConfigurationError("interleave.distance must equal probe.length")
    if type(block["seed"]) is not int or block["seed"] < 0:
        raise ConfigurationError("interleave.seed must be a non-negative integer")
    if block["distractor_positive_rate"] != POSITIVE_RATE:
        raise ConfigurationError(f"interleave.distractor_positive_rate must be {POSITIVE_RATE}")
    if block["distractor_policy"] != POLICY:
        raise ConfigurationError(f"interleave.distractor_policy must be {POLICY}")
    if (k * length) % segment_size:
        raise ConfigurationError("The window k * distance must be a multiple of the segment size")
    if kind == "final" and (k not in KS or block["seed"] != SEED or length != BASE_LENGTH):
        raise ConfigurationError(f"A final experiment uses k in {KS}, seed {SEED}, D = 256")


class ProbeInterleaveConfig(ProbeConfig):
    @classmethod
    def from_dict(cls, data):
        data = copy.deepcopy(data)
        if data.get("models") != MODELS:
            raise ConfigurationError(f"A feature 015 profile trains {MODELS}")
        if "interleave" not in data:
            raise ConfigurationError("A feature 015 profile declares an interleave block")
        base = {key: value for key, value in copy.deepcopy(data).items() if key != "interleave"}
        _validate({**base, "models": list(MODELS_007)})
        _check_interleave(
            data["interleave"],
            data["probe"]["length"],
            data["model"]["segment_size"],
            data["experiment_kind"],
        )
        return cls(data)

    @property
    def k(self):
        return self.data["interleave"]["k"]

    @property
    def window(self):
        return self.data["interleave"]["k"] * self.data["probe"]["length"]


def parse_experiment_id(experiment_id):
    match = NAME.fullmatch(experiment_id)
    if not match:
        raise ConfigurationError(f"{experiment_id} is not probe015-K<K>")
    return int(match["k"])


def check_profile(data, experiment_id):
    k = parse_experiment_id(experiment_id)
    if data["interleave"]["k"] != k:
        raise ConfigurationError(f"{experiment_id} runs at K = {k}")
    if data["experiment_kind"] == "final":
        reference = json.loads(
            (CONFIGS / "probe007" / "final" / f"probe007-L{BASE_LENGTH}.json").read_text()
        )
        profile = {key: value for key, value in data.items() if key != "interleave"}
        extra = [key for key in differences(profile, reference) if key not in ALLOWED]
        if extra:
            raise ConfigurationError(f"The profile differs from probe007-L256 in {extra}")
        flat = {
            "training.max_epochs": data["training"]["max_epochs"],
            "reproducibility.seeds": data["reproducibility"]["seeds"],
            "learning_criterion.seeds_required": data["learning_criterion"]["seeds_required"],
        }
        if flat != FINAL_BUDGET:
            raise ConfigurationError(
                f"A final experiment uses the feature 013 budget {FINAL_BUDGET}"
            )
    return k


def load_profile(path, experiment_id):
    config = ProbeInterleaveConfig.from_dict(json.loads(Path(path).read_text()))
    check_profile(config.to_dict(), experiment_id)
    return config
