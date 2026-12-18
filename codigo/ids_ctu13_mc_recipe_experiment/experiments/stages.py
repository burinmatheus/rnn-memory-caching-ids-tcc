"""Gate metrics and Test evaluation of feature 018 with its profile class (plan R-05).

The two feature 010 functions (`ids_ctu13_sparse_experiment.experiments.stages`), with one
difference: the feature 009 gate and evaluator modules rebuild the profile from
`experiment.json`, and the feature 010 class refuses `["rnn_mc"]`, so the feature 018 class is
swapped in for the duration of each call, as feature 010 swaps its own. Training needs no swap:
the feature 010 `train_experiment` takes the already validated profile object.
"""

from pathlib import Path

import ids_ctu13_experiment.evaluation.evaluator as _evaluator
import ids_ctu13_experiment.evaluation.gate as _gate
from ids_ctu13_mc_recipe_experiment.config import VIEW, ProfileConfig
from ids_ctu13_sparse_experiment.data.views import check_view
from ids_ctu13_sparse_experiment.experiments.stages import _SparseFactory, _swapped, place
from ids_experiment.experiments.environment import resolve_device


def gate_metrics(results_root, experiment_id, admitted, *, device="auto", tensors=None):
    check_view(experiment_id, VIEW)
    device = resolve_device(device)
    with _swapped(_gate, ProfileConfig=ProfileConfig):
        if tensors is None:
            experiment = _gate.read_experiment(Path(results_root) / experiment_id)
            config = ProfileConfig.from_dict(experiment["configuration"])
            tensors = place(config, admitted, view=VIEW, device=device)
        return _gate.gate_metrics(
            results_root, experiment_id, admitted, device=device, tensors=tensors
        )


def evaluate_experiment(root, admitted, source, admission_config, *, device):
    check_view(Path(root).name, VIEW)
    with _swapped(_evaluator, ProfileConfig=ProfileConfig, HostTensors=_SparseFactory):
        return _evaluator.evaluate_experiment(
            root, admitted, source, admission_config, device=device
        )
