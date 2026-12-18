"""Runtime identity and reproducibility, without dataset or tracking-server access."""

import hashlib
import os
import platform
import random
import subprocess
import sys
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

import numpy as np
import torch

from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.records import file_hash


class BackendUnavailable(ExperimentError):
    def __init__(self, message):
        super().__init__("DEVICE_UNAVAILABLE", message, ExitCode.BACKEND)


def resolve_device(requested):
    if requested not in ("auto", "cpu", "mps", "cuda"):
        raise BackendUnavailable("Unknown computational backend")
    if requested == "auto":
        if torch.cuda.is_available():
            return "cuda"
        if torch.backends.mps.is_available():
            return "mps"
        return "cpu"
    if requested == "cuda" and not torch.cuda.is_available():
        raise BackendUnavailable("CUDA was requested but is unavailable")
    if requested == "mps" and not torch.backends.mps.is_available():
        raise BackendUnavailable("MPS was requested but is unavailable")
    return requested


def seed_everything(seed, *, device, cpu_threads=1):
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Seed must be an integer in [0, 2**32)")
    if type(cpu_threads) is not int or cpu_threads < 1:
        raise ValueError("cpu_threads must be a positive integer")
    resolved = resolve_device(device)
    if resolved == "cuda":
        if torch.cuda.is_initialized() and os.environ.get("CUBLAS_WORKSPACE_CONFIG") not in (
            ":4096:8",
            ":16:8",
        ):
            raise BackendUnavailable(
                "Set deterministic cuBLAS configuration before CUDA initialization"
            )
        os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if resolved == "cuda":
        torch.cuda.manual_seed_all(seed)
    elif resolved == "mps":
        torch.mps.manual_seed(seed)
    torch.set_num_threads(cpu_threads)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    torch.use_deterministic_algorithms(True)
    return torch.Generator(device="cpu").manual_seed(seed)


def capture_rng_state(device):
    """Snapshot Python/NumPy/torch RNGs; JSON/tensor-safe for checkpoint persistence."""
    resolved = resolve_device(device)
    version, internal, gauss = random.getstate()
    kind, array, pos, has_gauss, cached = np.random.get_state()
    return {
        "python": [version, list(internal), gauss],
        "numpy": [kind, array.tolist(), pos, has_gauss, cached],
        "torch_cpu": torch.get_rng_state(),
        "torch_cuda": torch.cuda.get_rng_state_all() if resolved == "cuda" else None,
        "torch_mps": torch.mps.get_rng_state() if resolved == "mps" else None,
    }


def restore_rng_state(state, device):
    """Restore a captured snapshot; accelerator state applies only on a matching device."""
    resolved = resolve_device(device)
    version, internal, gauss = state["python"]
    random.setstate((version, tuple(internal), gauss))
    kind, array, pos, has_gauss, cached = state["numpy"]
    np.random.set_state((kind, np.array(array, dtype=np.uint32), pos, has_gauss, cached))
    torch.set_rng_state(state["torch_cpu"])
    if resolved == "cuda" and state["torch_cuda"] is not None:
        torch.cuda.set_rng_state_all(state["torch_cuda"])
    elif resolved == "mps" and state["torch_mps"] is not None:
        torch.mps.set_rng_state(state["torch_mps"])


def _git(root, *args):
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True, timeout=5, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _code_hash(root):
    digest = hashlib.sha256()
    paths = [root / "pyproject.toml"]
    for directory in ("src", "scripts", "configs"):
        paths.extend(
            path
            for path in (root / directory).rglob("*")
            if path.is_file() and path.suffix in (".py", ".sh", ".json")
        )
    for path in sorted(paths):
        if path.exists():
            digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
            digest.update(bytes.fromhex(file_hash(path)))
    return digest.hexdigest()


def collect_environment(*, device, tracking_mode="online", root=None):
    """Record origin identity; no connection to MLflow and no scientific input loading."""
    root = Path.cwd() if root is None else Path(root)
    resolved = resolve_device(device)
    versions = {}
    for package in ("torch", "numpy", "pandas", "scikit-learn", "joblib", "mlflow"):
        try:
            versions[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            versions[package] = None
    git_status = _git(root, "status", "--porcelain")
    result = {
        "schema_version": 1,
        "recorded_at": datetime.now(UTC).isoformat(),
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "architecture": platform.machine(),
        "cpu": platform.processor() or platform.machine(),
        "device": resolved,
        "requested_device": device,
        "versions": versions,
        "torch_build": torch.__version__,
        "cuda_runtime": torch.version.cuda,
        "cpu_threads": torch.get_num_threads(),
        "deterministic_algorithms": torch.are_deterministic_algorithms_enabled(),
        "cudnn_benchmark": torch.backends.cudnn.benchmark,
        "git_commit": _git(root, "rev-parse", "HEAD"),
        "dirty": None if git_status is None else bool(git_status),
        "code_hash": _code_hash(root),
        "lock_hash": file_hash(root / "uv.lock") if (root / "uv.lock").is_file() else None,
        "tracking": {"mode": tracking_mode, "service_state": "not_queried"},
        "python_executable_name": Path(sys.executable).name,
    }
    if resolved == "cuda":
        result["accelerator"] = torch.cuda.get_device_name()
        result["accelerator_total_memory_bytes"] = torch.cuda.get_device_properties(0).total_memory
    return result
