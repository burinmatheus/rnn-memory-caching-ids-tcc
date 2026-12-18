"""Names, pins and the pre-registered constants of feature 016 (plan R-01, R-02).

The feature 007 pins are those of feature 013, read at call time from its config module so tests
can point them at a synthetic feature 007; the feature 013 pin is the sha256 of its sealed
`summary.json`, read the same way.
"""

import re

from ids_experiment.errors import ExitCode, ExperimentError

LENGTHS = (1024, 4096)
SEEDS = (42, 43, 44, 45, 46, 47)
MODEL = "gru_mc"
ARCHITECTURE = "gru_mc_state_key_gate_v2"
SEGMENT_SIZE = 64
NAME = re.compile(r"intervention016-L(?P<length>1024|4096)")

CONDITIONS = ("original", "swap_final", "swap_cache")
INTERVENTIONS = ("swap_final", "swap_cache")
THRESHOLD = 0.01
RESAMPLES = 2000
BOOTSTRAP_SEED = 16016
INTERVAL = (0.025, 0.975)
REPRODUCTION_TOLERANCE = 1e-4
SWAP_ALL_TOLERANCE = 1e-6
SEEDS_REQUIRED = 4

# Sealed feature 013 records (results/probe013/summary.json).
SUMMARY_013_SHA256 = "b6aacb496e5ab69cc216d02e08a9f627e32b3012f5bdab2ebd457bc0b901f855"

# The class of a run from (swap_final changes, swap_cache changes) (spec, Hypothesis handling).
CLASSES = {(True, False): "R", (False, True): "C", (True, True): "A", (False, False): "Q"}


class ReferenceMismatch(ExperimentError):
    def __init__(self, message):
        super().__init__("REFERENCE_MISMATCH", message, ExitCode.ARTIFACT)


class RecordMismatch(ExperimentError):
    def __init__(self, message):
        super().__init__("RECORD_MISMATCH", message, ExitCode.ARTIFACT)


class PairingMismatch(ExperimentError):
    def __init__(self, message):
        super().__init__("PAIRING_MISMATCH", message, ExitCode.DATA)


def experiment_id(length):
    if length not in LENGTHS:
        raise ExperimentError(
            "INVALID_CONFIGURATION", f"Feature 016 scores L in {LENGTHS}", ExitCode.CONFIGURATION
        )
    return f"intervention016-L{length}"
