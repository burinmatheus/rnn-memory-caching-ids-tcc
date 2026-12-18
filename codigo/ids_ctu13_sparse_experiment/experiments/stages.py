"""Training, gate metrics, Test evaluation and summary of feature 010 (plan R-04).

Every step is the feature 009 one, imported unchanged, run over the sparse tensors object:
- `train_experiment`: the feature 009 wrapper (gate decision required for a two-model profile,
  feature 007 model dispatcher) with `SparseTensors` of the chosen view;
- `gate_metrics`: the feature 009 function, with the feature 010 profile class (it accepts
  the single-RNN profiles of the ablation and the ceiling);
- `evaluate_experiment`: the feature 009 evaluator, whose tensors factory places the sparse view
  with the Test targets (the eligible Test gate-set flows) and whose profile class is this one;
- `summarize_grid`: the feature 009 summary over `grid010-L<L>`, with the RNN ceiling
  (`ceiling010-L<L>`) recorded as `ceiling_rnn` and the ablation table added.

The grid, the ceiling and the ablation run on the C&C-only views (design 3).

The module attributes of feature 009 are swapped only for the duration of each call.
"""

import contextlib
import re
from datetime import UTC, datetime
from pathlib import Path

import ids_ctu13_experiment.evaluation.evaluator as _evaluator
import ids_ctu13_experiment.evaluation.gate as _gate
import ids_ctu13_experiment.experiments.summary as _summary
from ids_ctu13_experiment.config import ConfigurationError
from ids_ctu13_experiment.training.trainer import train_experiment as _train
from ids_ctu13_sparse_experiment.config import ProfileConfig
from ids_ctu13_sparse_experiment.data.tensors import SparseTensors
from ids_ctu13_sparse_experiment.data.views import check_view
from ids_experiment.experiments.environment import resolve_device, seed_everything
from ids_experiment.experiments.records import _sealed, write_json

GRID = re.compile(r"grid010-L(?P<length>\d+)")
CEILING = re.compile(r"ceiling010-L(?P<length>\d+)")
ABLATION = re.compile(r"ablation010-L(?P<length>\d+)")


@contextlib.contextmanager
def _swapped(module, **attributes):
    saved = {name: getattr(module, name) for name in attributes}
    try:
        for name, value in attributes.items():
            setattr(module, name, value)
        yield
    finally:
        for name, value in saved.items():
            setattr(module, name, value)


GRID_VIEW = "cc_only"


class _SparseFactory:
    """`HostTensors.place` of the evaluator: the grid's view (design 3, C&C only)."""

    @staticmethod
    def place(admitted, *, device, placement="auto", test_classes=None):
        return SparseTensors.place(
            admitted, device=device, view=GRID_VIEW, placement=placement, test_classes=test_classes
        )


def place(config, admitted, *, view, device):
    data = config.to_dict()
    # Deterministic cuBLAS must be configured before the features initialize CUDA.
    seed_everything(
        data["reproducibility"]["seeds"][0],
        device=device,
        cpu_threads=data["reproducibility"]["cpu_threads"],
    )
    return SparseTensors.place(
        Path(admitted), device=device, view=view, placement=data["runtime"]["context_placement"]
    )


def train_experiment(config, admitted, *, experiment_id, view, device, seeds=None, tensors=None):
    check_view(experiment_id, view)
    device = resolve_device(device)
    if tensors is None:
        tensors = place(config, admitted, view=view, device=device)
    if tensors.view != view:
        raise ConfigurationError("The tensors are of another view")
    return _train(
        config, admitted, experiment_id=experiment_id, device=device, seeds=seeds, tensors=tensors
    )


def gate_metrics(results_root, experiment_id, admitted, *, view, device="auto", tensors=None):
    check_view(experiment_id, view)
    device = resolve_device(device)
    with _swapped(_gate, ProfileConfig=ProfileConfig):
        if tensors is None:
            experiment = _gate.read_experiment(Path(results_root) / experiment_id)
            config = ProfileConfig.from_dict(experiment["configuration"])
            tensors = place(config, admitted, view=view, device=device)
        return _gate.gate_metrics(
            results_root, experiment_id, admitted, device=device, tensors=tensors
        )


def evaluate_experiment(root, admitted, source, admission_config, *, device):
    check_view(Path(root).name, GRID_VIEW)
    with _swapped(_evaluator, ProfileConfig=ProfileConfig, HostTensors=_SparseFactory):
        return _evaluator.evaluate_experiment(
            root, admitted, source, admission_config, device=device
        )


def summarize_grid(results_root, output):
    output = Path(output)
    with _swapped(_summary, GRID=GRID, CEILING=CEILING):
        summary = _summary.summarize_grid(results_root, output)
        ablation = _summary._keys(_summary._table(Path(results_root), ABLATION))
    summary.pop("record_hash")
    summary["ceiling_rnn"] = summary.pop("ceiling_gru")
    summary.pop("l_star_ceiling_gru")
    summary["l_star_ceiling_rnn"] = _summary._l_star(
        {int(k): v for k, v in summary["ceiling_rnn"].get("rnn", {}).items()}
    )
    summary["ablation_rnn"] = ablation
    summary["view"] = GRID_VIEW
    summary["created_at"] = datetime.now(UTC).isoformat()
    summary = _sealed(summary, "record_hash")
    write_json(output, summary, overwrite=True)
    return summary
