"""The feature 007 steps with the two-model profile, and the probe checked against feature 007 (R-03).

- `require_reference`: the feature 007 preparation identity and summary are the pinned files.
- `prepare_probe`: builds the probe of one L with the feature 007 generator into `scratch`, writing
  its identity to a temporary root; the probe content (`probe`, the preparation hash, the array
  hashes, the partitions) must equal the sealed feature 007 `probe-identity-L<L>.json`, whose bytes
  (sha256 pinned) are then copied to the feature 013 results root. The feature 007 `load_probe`
  checks every array on disk against that record before any training or evaluation.
- `install_probe`: for the final grid. The feature 007 probe reproduces only with the generator of
  commit 85d4300 (the trigger-family draw fixed later; feature 007 declared deviation), so its
  arrays are built with that commit's own CLI and installed here: the sealed feature 007 identity
  (sha256 pinned) is copied to the feature 013 results root and the feature 007 `load_probe` checks
  every array on disk against its hashes; any other array is refused (spec, Clarifications).
- `train_experiment`, `evaluate_experiment`, `inspect_run`: the feature 007 functions, with their
  modules' `ProbeConfig` swapped for `ProbeBudgetConfig` for the duration of the call; `freeze` and
  `compare` read no profile and are the feature 007 ones.
"""

import contextlib
import shutil
import tempfile
from pathlib import Path

import ids_probe_experiment.evaluation.evaluator as _evaluator
import ids_probe_experiment.evaluation.inspection as _inspection
import ids_probe_experiment.training.trainer as _trainer
from ids_experiment.experiments.records import RecordError, _read_sealed, file_hash
from ids_probe_budget_experiment import config as _config
from ids_probe_budget_experiment.config import ProbeBudgetConfig, ReferenceMismatch, check_profile
from ids_probe_experiment.data.probe import ProbeError, build_probe, load_probe
from ids_probe_experiment.experiments.compare import compare_experiment
from ids_probe_experiment.experiments.protocol import freeze_experiment

__all__ = [
    "compare_experiment",
    "evaluate_experiment",
    "freeze_experiment",
    "inspect_run",
    "install_probe",
    "prepare_probe",
    "require_reference",
    "train_experiment",
]

CONTENT = (
    "kind",
    "length",
    "probe",
    "feature_names",
    "eligible_trigger_families",
    "partitions",
    "arrays",
)


@contextlib.contextmanager
def _swapped():
    modules = (_trainer, _evaluator, _inspection)
    saved = [module.ProbeConfig for module in modules]
    try:
        for module in modules:
            module.ProbeConfig = ProbeBudgetConfig
        yield
    finally:
        for module, value in zip(modules, saved, strict=True):
            module.ProbeConfig = value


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


def _probe_007(results_007, length):
    path = Path(results_007) / f"probe-identity-L{length}.json"
    expected = _config.PROBE_007_SHA256.get(length)
    if expected is None or not path.is_file() or file_hash(path) != expected:
        raise ReferenceMismatch(
            f"The feature 007 probe identity of L = {length} is not the pinned file"
        )
    return path, _read_sealed(path, "record_hash")


def _content(record):
    content = {key: record.get(key) for key in CONTENT}
    content["preparation_hash"] = record["preparation"]["preparation_hash"]
    return content


def prepare_probe(config, prepared, scratch, results_007):
    """Build the probe of the profile's L and install the sealed feature 007 identity record."""
    data = config.to_dict()
    length = data["probe"]["length"]
    source_path, sealed = _probe_007(results_007, length)
    with tempfile.TemporaryDirectory() as temporary:
        built = build_probe(config, prepared, scratch, temporary)
    if _content(built) != _content(sealed):
        raise ReferenceMismatch(f"The rebuilt L = {length} probe is not the feature 007 probe")
    target = Path(data["runtime"]["results_root"]) / f"probe-identity-L{length}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() or file_hash(target) != file_hash(source_path):
        shutil.copyfile(source_path, target)
    return {"length": length, "record_hash": sealed["record_hash"], "sha256": file_hash(target)}


def install_probe(config, scratch, results_007):
    """Install the sealed feature 007 identity of the profile's L over arrays already on disk."""
    data = config.to_dict()
    length = data["probe"]["length"]
    source_path, sealed = _probe_007(results_007, length)
    target = Path(data["runtime"]["results_root"]) / f"probe-identity-L{length}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() or file_hash(target) != file_hash(source_path):
        shutil.copyfile(source_path, target)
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


def _require_installed(data):
    length = data["probe"]["length"]
    path = Path(data["runtime"]["results_root"]) / f"probe-identity-L{length}.json"
    if not path.is_file() or file_hash(path) != _config.PROBE_007_SHA256.get(length):
        raise ReferenceMismatch(f"Run prepare-probe first: no feature 007 probe of L = {length}")


def train_experiment(config, prepared, scratch, *, experiment_id, device, **options):
    check_profile(config.to_dict(), experiment_id)
    _require_installed(config.to_dict())
    with _swapped():
        return _trainer.train_experiment(
            config, prepared, scratch, experiment_id=experiment_id, device=device, **options
        )


def evaluate_experiment(root, scratch, *, device):
    experiment = _read_sealed(Path(root) / "experiment.json", "record_hash")
    if experiment["models"] != _config.MODELS:
        raise RecordError("Not a feature 013 experiment")
    _require_installed(experiment["configuration"])
    with _swapped():
        return _evaluator.evaluate_experiment(root, scratch, device=device)


def inspect_run(root, scratch, **options):
    with _swapped():
        return _inspection.inspect_run(root, scratch, **options)
