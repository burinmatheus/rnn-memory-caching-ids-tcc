"""Synchronized cost benchmark: throughput, forward latency, and memory, per model.

Everything here runs strictly outside any tracking I/O: publication, sync, queue writes,
and the destination lock's own wait are never part of a timed interval. The tracking
exclusion is acquired once, before warm-up, and released only after every pass and memory
measurement is done; proving the absence of a previously active mutation is itself part of
that untimed setup. A cost that cannot be safely or completely measured is reported as
`available=False` with an explicit reason -- it never invents a number, and it never erases
the IDS metrics an evaluation already produced.
"""

import multiprocessing
import sys
import time
from contextlib import contextmanager
from importlib.metadata import version

import numpy as np
import torch

from ids_experiment.experiments.tracking import (
    PendingPublication,
    destination_lock,
    proven_terminated_boot,
)
from ids_experiment.experiments.tracking_records import TrackingDestination

QUANTILES = ("p50", "p95", "p99")
_QUANTILE_VALUE = {"p50": 0.5, "p95": 0.95, "p99": 0.99}


def synchronize(device):
    kind = torch.device(device).type
    if kind == "cuda":
        torch.cuda.synchronize(device)
    elif kind == "mps":
        torch.mps.synchronize()


def _service_state(destination):
    if destination is None:
        return {"service_state": "not_present", "destination_id": None, "server_boot_id": None}
    server = destination.record.get("server")
    running = bool(server and server.get("status") == "running")
    return {
        "service_state": "idle" if running else "stopped",
        "destination_id": destination.destination_id,
        "server_boot_id": server["server_boot_id"] if running else None,
    }


def _active_mutation_risk(destination):
    """True if a journal entry could still be in flight on the server, unproven otherwise."""
    latest = {}
    for entry in destination.journal():
        latest[entry["operation_id"]] = entry
    return any(
        entry["status"] in ("in_flight", "uncertain")
        and not proven_terminated_boot(destination, entry.get("server_boot_id"))
        for entry in latest.values()
    )


@contextmanager
def _tracking_exclusion(tracking_profile, tracking_mode):
    """Yield (tracking_context, blocked_reason). Never raises for an unavailable service."""
    versions = {"mlflow": version("mlflow")}
    if tracking_profile is None:
        yield (
            {
                "mode": tracking_mode,
                "service_state_before": "not_present",
                "service_state_after": "not_present",
                "destination_id": None,
                "server_boot_id": None,
                "versions": versions,
            },
            None,
        )
        return
    destination = TrackingDestination.load(tracking_profile)
    if destination is None:
        yield (
            {
                "mode": tracking_mode,
                "service_state_before": "not_present",
                "service_state_after": "not_present",
                "destination_id": None,
                "server_boot_id": None,
                "versions": versions,
            },
            None,
        )
        return
    try:
        with destination_lock(destination):
            before = _service_state(destination)
            if _active_mutation_risk(destination):
                yield (
                    {
                        "mode": tracking_mode,
                        "service_state_before": before["service_state"],
                        "service_state_after": before["service_state"],
                        "destination_id": before["destination_id"],
                        "server_boot_id": before["server_boot_id"],
                        "versions": versions,
                    },
                    "unproven_previously_active_mutation",
                )
                return
            context = {
                "mode": tracking_mode,
                "versions": versions,
                "service_state_before": before["service_state"],
                "service_state_after": before["service_state"],
                "destination_id": before["destination_id"],
                "server_boot_id": before["server_boot_id"],
            }
            yield context, None
            after = _service_state(destination)
            context["service_state_after"] = after["service_state"]
    except PendingPublication:
        yield (
            {
                "mode": tracking_mode,
                "service_state_before": "unknown",
                "service_state_after": "unknown",
                "destination_id": destination.destination_id,
                "server_boot_id": None,
                "versions": versions,
            },
            "tracking_destination_busy",
        )


def _percentiles(values, minimums):
    result, reasons = {}, {}
    for name in QUANTILES:
        if len(values) < minimums[name]:
            result[name] = None
            reasons[name] = "insufficient_batches"
        else:
            result[name] = float(np.percentile(values, _QUANTILE_VALUE[name] * 100))
    return result, reasons


def _run_pass(model, loader, *, device, pass_index):
    synchronize(device)
    started = time.perf_counter()
    num_sequences, batch_sizes, forward_latencies = 0, [], []
    with torch.inference_mode():
        for features, targets in loader:
            x = features.to(device)
            synchronize(device)
            forward_started = time.perf_counter()
            model(x)
            synchronize(device)
            forward_latencies.append(time.perf_counter() - forward_started)
            num_sequences += len(targets)
            batch_sizes.append(len(targets))
    synchronize(device)
    elapsed = time.perf_counter() - started
    return {
        "pass_index": pass_index,
        "num_sequences": num_sequences,
        "evaluation_seconds": elapsed,
        "throughput_sequences_per_second": num_sequences / elapsed if elapsed > 0 else None,
        "batch_sizes": batch_sizes,
    }, forward_latencies


def _cuda_memory(device):
    torch.cuda.reset_peak_memory_stats(device)
    return lambda: {
        "method": "torch.cuda.max_memory_allocated/reserved",
        "unit": "bytes",
        "peak_allocated_bytes": torch.cuda.max_memory_allocated(device),
        "peak_reserved_bytes": torch.cuda.max_memory_reserved(device),
        "available": True,
    }


def _mps_memory():
    before = torch.mps.current_allocated_memory()
    return lambda: {
        "method": "torch.mps.current_allocated_memory",
        "unit": "bytes",
        "current_before_bytes": before,
        "current_after_bytes": torch.mps.current_allocated_memory(),
        "peak_available": False,
        "reason": "mps_peak_unsupported",
        "available": True,
    }


def _cpu_rss_worker(connection, state_dict_path, model_config, feature_count, features_path):
    """Isolated process: forward one representative batch, report only its own peak RSS."""
    import resource

    from ids_experiment.models.factory import build_model

    try:
        built = build_model(model_config, input_size=feature_count)
        state_dict = torch.load(state_dict_path, map_location="cpu", weights_only=True)
        built.model.load_state_dict(state_dict)
        built.model.eval()
        features = torch.from_numpy(np.load(features_path))
        with torch.inference_mode():
            built.model(features)
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # macOS reports bytes; Linux reports kibibytes. Normalize to bytes.
        peak_bytes = peak if sys.platform == "darwin" else peak * 1024
        connection.send({"available": True, "peak_rss_bytes": peak_bytes, "method": "ru_maxrss"})
    except Exception as exc:  # noqa: BLE001 - reported, never raised across the process boundary
        connection.send({"available": False, "reason": type(exc).__name__})
    finally:
        connection.close()


def _cpu_rss(model_state_dict, model_config, feature_count, sample_features):
    """Spawn an isolated subprocess so the model's own RSS excludes ours (MLflow included)."""
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory(prefix="ids-cpu-rss-") as directory:
        state_path = Path(directory) / "state.pt"
        torch.save(model_state_dict, state_path)
        features_path = Path(directory) / "features.npy"
        np.save(features_path, sample_features.detach().cpu().numpy())
        context = multiprocessing.get_context("spawn")
        receiver, sender = context.Pipe(duplex=False)
        process = context.Process(
            target=_cpu_rss_worker,
            args=(sender, str(state_path), model_config, feature_count, str(features_path)),
        )
        process.start()
        sender.close()
        result = receiver.recv() if receiver.poll(60) else None
        process.join(timeout=5)
        if process.is_alive():
            process.kill()
            process.join(timeout=5)
        receiver.close()
        if result is None:
            return {"available": False, "reason": "cpu_rss_subprocess_timeout"}
        return result


def run_benchmark(
    model,
    *,
    warmup_loader,
    test_loader,
    device,
    warmup_batches,
    benchmark_passes,
    quantile_min_batches,
    tracking_profile,
    tracking_mode,
    model_state_dict=None,
    model_config=None,
    feature_count=None,
):
    """Warm up on `warmup_loader` (Train), then time `benchmark_passes` over `test_loader`.

    Returns a dict with `available`; when False, `reason` explains why, and no timing or
    memory numbers are reported -- callers must never publish a fabricated throughput.
    """
    with _tracking_exclusion(tracking_profile, tracking_mode) as (tracking_context, blocked):
        if blocked is not None:
            return {"available": False, "reason": blocked, "tracking_context": tracking_context}
        model.eval()
        with torch.inference_mode():
            consumed = 0
            sample_features = None
            for features, _ in warmup_loader:
                if sample_features is None:
                    sample_features = features
                model(features.to(device))
                synchronize(device)
                consumed += 1
                if consumed >= warmup_batches:
                    break
        kind = torch.device(device).type
        accelerator_memory_reader = None
        if kind == "cuda":
            accelerator_memory_reader = _cuda_memory(device)
        elif kind == "mps":
            accelerator_memory_reader = _mps_memory()

        passes, all_forward_latencies = [], []
        for index in range(benchmark_passes):
            result, forward_latencies = _run_pass(
                model, test_loader, device=device, pass_index=index
            )
            passes.append(result)
            all_forward_latencies.extend(forward_latencies)
        percentiles, percentile_reasons = _percentiles(all_forward_latencies, quantile_min_batches)

        memory = {"cuda": None, "mps": None, "cpu_rss": None}
        if kind == "cuda":
            memory["cuda"] = accelerator_memory_reader()
        elif kind == "mps":
            memory["mps"] = accelerator_memory_reader()
        if kind == "cpu" and model_state_dict is not None and sample_features is not None:
            memory["cpu_rss"] = _cpu_rss(
                model_state_dict, model_config, feature_count, sample_features
            )
        elif kind == "cpu":
            memory["cpu_rss"] = {"available": False, "reason": "insufficient_context"}
    return {
        "available": True,
        "warmup_batches": warmup_batches,
        "passes": passes,
        "forward_latency": {
            "unit": "seconds",
            "scope": "forward_batch",
            "count": len(all_forward_latencies),
            **percentiles,
            "unavailable_reasons": percentile_reasons,
        },
        "memory": memory,
        "tracking_context": tracking_context,
    }
