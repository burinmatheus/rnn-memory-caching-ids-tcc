"""Names and the pre-registered constants of feature 017 (plan R-01, R-02, R-05, R-07).

The feature 007 and 013 pins are those of feature 016, read at call time from its config module so
tests can point them at a synthetic chain.
"""

from ids_cache_intervention_experiment.config import RecordMismatch, ReferenceMismatch
from ids_experiment.errors import ExitCode, ExperimentError

__all__ = ["RecordMismatch", "ReferenceMismatch"]

LENGTHS = (1024, 4096)
SEEDS = (42, 43, 44, 45, 46, 47)
MODELS = ("gru", "gru_mc")
POSITIONS = ("final", "segment_0")

PROBE_SETTINGS = {"C": 1.0, "solver": "lbfgs", "max_iter": 2000, "tol": 1e-6}
SCALE_FLOOR = 1e-8
THRESHOLD = 0.01
RESAMPLES = 2000
BOOTSTRAP_SEED = 17017
INTERVAL = (0.025, 0.975)
REPRODUCTION_TOLERANCE = 1e-4
SEEDS_REQUIRED = 4


def experiment_id(length):
    if length not in LENGTHS:
        raise ExperimentError(
            "INVALID_CONFIGURATION", f"Feature 017 probes L in {LENGTHS}", ExitCode.CONFIGURATION
        )
    return f"stateprobe017-L{length}"
