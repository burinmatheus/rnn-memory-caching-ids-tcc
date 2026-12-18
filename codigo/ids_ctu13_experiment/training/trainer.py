"""Fixed-budget training of the ceiling and of stage 2 (research.md R-11, R-13).

`train_experiment`, `train_run` and `resume_run` of feature 008 are imported unchanged: they
read the run's effective configuration, build the batches with the feature 008 classes over a
tensors object, and keep the selection, checkpoints, resume and numeric-failure rules of the
earlier grids. This module places the CTU-13 tensors first (after the deterministic setup, so
cuBLAS is configured before CUDA starts) and hands them over, so every model trains under one
protocol. The run records carry `split_hash` = `partition_hash`.

**Model factory.** The feature 008 trainer builds models with the feature 005 factory, which
knows only `gru` and `gru_mc`. Stage 2 trains the gateless pair (spec, Clarifications
2026-10-08), so the trainer module's `build_model` is pointed at the feature 007 dispatcher,
which returns the same feature 005 builds for the GRU pair and the feature 006 builds for
`rnn` and `rnn_mc`. Nothing else in the trainer changes.

**Stage 2 is gated.** A two-model profile trains only with the researcher's approved
`gate-decision.json` next to the ceiling results, pinned by the profile's `gate.decision_sha256`.
"""

from pathlib import Path

import ids_unraveled_experiment.training.trainer as _base
from ids_ctu13_experiment.config import ConfigurationError
from ids_ctu13_experiment.data.tensors import HostTensors
from ids_ctu13_experiment.models import build
from ids_experiment.experiments.environment import resolve_device, seed_everything
from ids_unraveled_experiment.evaluation.gate import require_gate_approved

_base.build_model = build

GATE_DECISION = "gate-decision.json"


def train_experiment(config, admitted, *, experiment_id, device, seeds=None, tensors=None):
    """Train every (seed, model) run of one experiment in one process, idempotently."""
    data = config.to_dict()
    if config.is_grid:
        require_gate_approved(
            Path(data["runtime"]["results_root"]) / GATE_DECISION,
            expected_sha256=data["gate"]["decision_sha256"],
            final=config.is_final,
        )
    device = resolve_device(device)
    chosen = list(seeds or data["reproducibility"]["seeds"])
    if set(chosen) - set(data["reproducibility"]["seeds"]):
        raise ConfigurationError("Seeds must be those of the profile")
    seed_everything(chosen[0], device=device, cpu_threads=data["reproducibility"]["cpu_threads"])
    if tensors is None:
        tensors = HostTensors.place(
            Path(admitted), device=device, placement=data["runtime"]["context_placement"]
        )
    return _base.train_experiment(
        config,
        admitted,
        experiment_id=experiment_id,
        device=device,
        seeds=chosen,
        tensors=tensors,
    )
