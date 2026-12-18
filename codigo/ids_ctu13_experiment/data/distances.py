"""Distance between the latest C&C flow of a bot and its gate targets (research.md R-10).

For every eligible gate positive (a non-C&C botnet flow on DNS, HTTP or HTTPS) of Train and
Validation, the evidence is the most recent C&C flow (class 2) of the same host — a flow of its
history whose source is the host — inside the same continuity block. A whole scenario has one
role, so every flow of a development scenario is visible. The distance is the number of history
positions back from the target; the evidence fits the window of length L when the distance is
smaller than L. Targets without evidence count as out of reach (condition iii).

The summary is the feature 008 `summarize`, imported unchanged, so the gate reads the same
statistics in both features. Per-target values go to a sidecar array file, sealed by its hash.
"""

import io
from pathlib import Path

import numpy as np

from ids_ctu13_experiment.config import Ctu13Error
from ids_ctu13_experiment.data.admission import load_array, read_admission
from ids_ctu13_experiment.data.hosts import load_targets, read_targets
from ids_ctu13_experiment.data.labels import load_labels, read_labels
from ids_ctu13_experiment.data.partition import read_partition
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    file_hash,
    write_bytes,
    write_json,
)
from ids_unraveled_experiment.data.distances import REACH, summarize

PARTITIONS = ("train", "validation")
CC = 2


def evidence_distances(history, offsets, target_index, prior, src_host, classes, targets):
    """Distance of every target in `targets` (positions) to its host's latest C&C, or -1."""
    owner = np.repeat(np.arange(len(offsets) - 1), np.diff(offsets))
    entries = np.flatnonzero((classes[history] == CC) & (src_host[history] == owner))
    index = target_index[targets]
    start = index - prior[targets]  # first history entry of the host in this block
    found = np.searchsorted(entries, index, side="left") - 1
    latest = np.where(found >= 0, entries[np.maximum(found, 0)], -1)
    return np.where(latest >= start, index - latest, -1)


def measure_distances(config, admitted, output):
    """Write the sealed `distances.json` (and its per-target sidecar)."""
    admitted, output = Path(admitted), Path(output)
    record = read_admission(admitted)
    partition = read_partition(admitted, record)
    labels = read_labels(admitted, record, partition)
    targets = read_targets(admitted, record, labels)
    if targets["gate"]["services"] != config["targets"]["gate_services"]:
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "Another gate set than the targets'")
    classes = load_labels(admitted, labels)
    arrays = load_targets(admitted, targets)
    src_host = load_array(admitted, record, "src_host", mmap=False).astype(np.int64)
    scenario = load_array(admitted, record, "scenario", mmap=False)

    def distances_of(positions):
        return evidence_distances(
            arrays["history"],
            arrays["offsets"],
            arrays["target_index"],
            arrays["prior_in_block"],
            src_host,
            classes,
            positions,
        )

    populations, sidecar, by_scenario, descriptive = {}, {}, {}, {}
    for name in PARTITIONS:
        eligible = arrays[name]
        positions = eligible[arrays[f"{name}-gate"] & (classes[eligible] == 1)]
        values = distances_of(positions)
        populations[name] = values
        sidecar[f"{name}_positions"] = positions
        sidecar[f"{name}_distances"] = values
        for number in np.unique(scenario[positions]):
            by_scenario[str(int(number))] = summarize(values[scenario[positions] == number])
        # Every eligible non-C&C botnet target, gate service or not: descriptive only.
        botnet = eligible[classes[eligible] == 1]
        descriptive[name] = summarize(distances_of(botnet))
    combined = np.concatenate([populations[name] for name in PARTITIONS])
    buffer = io.BytesIO()
    np.savez(buffer, **sidecar)
    sidecar_path = output.with_name(output.stem + "-per-target.npz")
    write_bytes(sidecar_path, buffer.getvalue(), overwrite=sidecar_path.exists())
    result = _sealed(
        {
            "schema_version": 1,
            "admission_hash": record["admission_hash"],
            "partition_hash": partition["partition_hash"],
            "labels_hash": labels["labels_hash"],
            "targets_hash": targets["targets_hash"],
            "definition": {
                "targets": "eligible gate positives (non-C&C botnet on DNS/HTTP/HTTPS), "
                "Train and Validation scenarios",
                "evidence": "most recent C&C flow whose source is the host, same block",
                "distance": "history positions back from the target (evidence fits L if < L)",
                "reach_lengths": list(REACH),
            },
            "summary": {
                **{name: summarize(populations[name]) for name in PARTITIONS},
                "train_and_validation": summarize(combined),
            },
            "by_scenario": by_scenario,
            "descriptive_all_botnet_targets": descriptive,
            "per_target": {"path": sidecar_path.name, "sha256": file_hash(sidecar_path)},
            "test_labels_read": False,
        },
        "distances_hash",
    )
    write_json(output, result, overwrite=output.exists())
    return result


def read_distances(path):
    return _read_sealed(Path(path), "distances_hash")
