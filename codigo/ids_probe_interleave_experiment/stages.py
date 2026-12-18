"""The feature 007 steps over the interleaved probe, with the feature 007 base checked (plan R-05).

- `require_reference`: the feature 007 preparation identity and summary are the pinned files.
- `install_probe`: the feature 007 L = 256 probe, built by the commit-85d4300 generator, installed
  over its arrays and checked by the feature 007 `load_probe` (the feature 013 design).
- `build_interleave`: the interleaved arrays of the profile's K and their sealed identity.
- `train_experiment`, `evaluate_experiment`: the feature 007 functions, with their modules'
  `ProbeConfig`, `load_probe`, `ProbeTensors` and `ProbeBatches` swapped for the interleaved ones
  for the duration of the call. `freeze` and `compare` read no profile and are the feature 007 ones.
"""

import contextlib
import shutil
from pathlib import Path

import ids_probe_experiment.evaluation.evaluator as _evaluator
import ids_probe_experiment.training.trainer as _trainer
from ids_experiment.experiments.records import RecordError, _read_sealed, file_hash
from ids_probe_experiment.data.probe import ProbeError, load_probe
from ids_probe_experiment.experiments.compare import compare_experiment
from ids_probe_experiment.experiments.protocol import freeze_experiment
from ids_probe_interleave_experiment import config as _config
from ids_probe_interleave_experiment import interleave as _interleave
from ids_probe_interleave_experiment.config import (
    ProbeInterleaveConfig,
    ReferenceMismatch,
    check_profile,
)
from ids_probe_interleave_experiment.loader import InterleavedBatches, InterleavedTensors

__all__ = [
    "build_interleave",
    "compare_experiment",
    "evaluate_experiment",
    "freeze_experiment",
    "install_probe",
    "require_reference",
    "train_experiment",
]

SWAPS = {
    "ProbeConfig": ProbeInterleaveConfig,
    "load_probe": _interleave.load_interleaved,
    "ProbeTensors": InterleavedTensors,
    "ProbeBatches": InterleavedBatches,
}


@contextlib.contextmanager
def swapped(*modules):
    saved = [{name: getattr(module, name) for name in SWAPS} for module in modules]
    try:
        for module in modules:
            for name, value in SWAPS.items():
                setattr(module, name, value)
        yield
    finally:
        for module, values in zip(modules, saved, strict=True):
            for name, value in values.items():
                setattr(module, name, value)


def require_reference(results_007):
    root = Path(results_007)
    for name, expected in (
        ("preparation-identity.json", _config.PREPARATION_007_SHA256),
        ("summary.json", _config.SUMMARY_007_SHA256),
    ):
        path = root / name
        if not path.is_file() or file_hash(path) != expected:
            raise ReferenceMismatch(f"The feature 007 {name} is not the pinned file")
    return {
        "preparation_sha256": _config.PREPARATION_007_SHA256,
        "summary_sha256": _config.SUMMARY_007_SHA256,
        "probe_sha256": {str(length): value for length, value in _config.PROBE_007_SHA256.items()},
    }


def install_probe(config, scratch, results_007):
    """Install the sealed feature 007 L = 256 identity over arrays already on disk."""
    data = config.to_dict()
    length = data["probe"]["length"]
    source = Path(results_007) / f"probe-identity-L{length}.json"
    expected = _config.PROBE_007_SHA256.get(length)
    if expected is None or not source.is_file() or file_hash(source) != expected:
        raise ReferenceMismatch(f"The feature 007 probe identity of L = {length} is not pinned")
    sealed = _read_sealed(source, "record_hash")
    target = Path(data["runtime"]["results_root"]) / source.name
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() or file_hash(target) != file_hash(source):
        shutil.copyfile(source, target)
    try:
        arrays = load_probe(config, scratch)
    except (ProbeError, OSError) as exc:
        target.unlink()
        raise ReferenceMismatch(
            f"The L = {length} arrays on disk are not the feature 007 probe: {exc}"
        ) from None
    return {
        "length": length,
        "record_hash": sealed["record_hash"],
        "sha256": file_hash(target),
        "pairs": {name: int(len(starts)) for name, starts in arrays.starts.items()},
    }


def build_interleave(config, prepared, scratch, *, source=None):
    data = config.to_dict()
    _interleave.require_base(data["runtime"]["results_root"], data["probe"]["length"])
    record = _interleave.build(config, scratch, prepared=prepared, source=source)
    return {
        "k": record["k"],
        "length": record["length"],
        "record_hash": record["record_hash"],
        "composition": record["composition"],
    }


def train_experiment(config, prepared, scratch, *, experiment_id, device, **options):
    data = config.to_dict()
    check_profile(data, experiment_id)
    _interleave.require_base(data["runtime"]["results_root"], data["probe"]["length"])
    _interleave.load_interleaved(config, scratch)
    with swapped(_trainer):
        return _trainer.train_experiment(
            config, prepared, scratch, experiment_id=experiment_id, device=device, **options
        )


def evaluate_experiment(root, scratch, *, device):
    experiment = _read_sealed(Path(root) / "experiment.json", "record_hash")
    if experiment["models"] != _config.MODELS or "interleave" not in experiment["configuration"]:
        raise RecordError("Not a feature 015 experiment")
    with swapped(_evaluator):
        return _evaluator.evaluate_experiment(root, scratch, device=device)
