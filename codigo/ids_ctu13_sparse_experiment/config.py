"""Profiles of feature 010: the feature 009 profiles, plus a single gateless model (`["rnn"]`).

The ablation and the ceiling train the RNN alone (spec, Clarifications 2026-10-09), a model set
the feature 009 validator does not list. A `["rnn"]` profile is validated as the single-model
GRU profile it mirrors (no Memory Caching parameters), and its runs build the RNN through the
feature 007 dispatcher. Every feature 009 profile is still accepted.
"""

import copy
from dataclasses import dataclass

from ids_ctu13_experiment.config import ProfileConfig as Profile009
from ids_ctu13_experiment.config import _validate_profile
from ids_unraveled_experiment.config import read_strict_json


@dataclass(frozen=True)
class ProfileConfig(Profile009):
    @classmethod
    def from_dict(cls, data):
        data = copy.deepcopy(data)
        if data.get("models") == ["rnn"]:
            _validate_profile({**copy.deepcopy(data), "models": ["gru"]})
        else:
            _validate_profile(data)
        return cls(data)


def load_profile(path):
    return ProfileConfig.from_dict(read_strict_json(path))
