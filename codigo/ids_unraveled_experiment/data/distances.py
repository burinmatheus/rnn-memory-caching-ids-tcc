"""Distance between the evidence and the gate targets (research.md R-10; FR-710).

For every eligible gate target (APT, stage >= 2) of Train and Validation, the evidence is the
most recent earlier-stage APT flow in the target host's history, inside the same continuity
block. Test flows are never evidence: their labels are not read in stage 1, so a distance can
only be an upper bound when the nearest evidence lies in Test. The distance is the number of
history positions back from the target; the evidence fits the window of length L when the
distance is smaller than L.

The search is vectorized: for every earlier stage, the most recent visible candidate before the
target is one `searchsorted`, and the host-and-block run start bounds it.
"""

from pathlib import Path

import numpy as np

from ids_experiment.experiments.records import _read_sealed, _sealed, write_json
from ids_unraveled_experiment.config import SIGNATURES, UnraveledError
from ids_unraveled_experiment.data.admission import read_admission
from ids_unraveled_experiment.data.hosts import load_targets, read_targets
from ids_unraveled_experiment.data.labels import load_labels, read_labels
from ids_unraveled_experiment.data.splitting import CODES, load_partition, read_assignment

REACH = (64, 256, 1024, 4096)
PARTITIONS = ("train", "validation")


def evidence_distances(history, target_index, prior, partition, signature, stage, targets):
    """Distance of every target in `targets` (positions), or -1 without visible evidence."""
    apt = SIGNATURES["apt"]
    flows = history  # history entry -> admitted position
    visible = (partition[flows] != CODES["test"]) & (signature[flows] == apt)
    candidates = {value: np.flatnonzero(visible & (stage[flows] == value)) for value in range(1, 7)}
    index = target_index[targets]
    start = index - prior[targets]  # first history entry of the host in this block
    best = np.full(len(targets), -1, dtype=np.int64)
    target_stage = stage[targets]
    for value, entries in candidates.items():
        if not len(entries):
            continue
        earlier = target_stage > value
        found = np.searchsorted(entries, index, side="left") - 1
        usable = earlier & (found >= 0)
        latest = np.where(usable, entries[np.maximum(found, 0)], -1)
        best = np.maximum(best, np.where(latest >= start, latest, -1))
    return np.where(best >= 0, index - best, -1)


def summarize(distances):
    """Median, quartiles, reach fractions and the no-evidence fraction of one population."""
    total = len(distances)
    found = distances[distances >= 0]
    summary = {
        "targets": int(total),
        "with_evidence": int(len(found)),
        "without_evidence": int(total - len(found)),
        "without_evidence_fraction": (total - len(found)) / total if total else None,
        "median": float(np.median(found)) if len(found) else None,
        "quartiles": [float(q) for q in np.quantile(found, [0.25, 0.5, 0.75])]
        if len(found)
        else None,
        "minimum": int(found.min()) if len(found) else None,
        "maximum": int(found.max()) if len(found) else None,
        # Fractions of all targets (no evidence counts as out of reach, R-10).
        "within": {
            str(length): float((found < length).sum() / total) if total else None
            for length in REACH
        },
    }
    return summary


def measure_distances(config, admitted, output):
    """Write the sealed `distances.json` of the eligible gate targets of Train and Validation."""
    admitted, output = Path(admitted), Path(output)
    record = read_admission(admitted)
    assignment = read_assignment(admitted, record)
    labels = read_labels(admitted, record, assignment)
    targets = read_targets(admitted, record, labels)
    partition = load_partition(admitted, assignment)
    values = load_labels(admitted, labels)
    arrays = load_targets(admitted, targets)
    signature, stage = values["signature"], values["stage"]
    gate = config["targets"]
    if (gate["gate_signature"], gate["gate_min_stage"]) != (
        targets["gate"]["signature"],
        targets["gate"]["min_stage"],
    ):
        raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "Another gate set than the targets'")
    populations, per_target = {}, {}
    for name in PARTITIONS:
        positions = arrays[name][arrays[f"{name}-gate"]]
        positive = (signature[positions] == SIGNATURES[gate["gate_signature"]]) & (
            stage[positions] >= gate["gate_min_stage"]
        )
        positions = positions[positive]
        distances = evidence_distances(
            arrays["history"],
            arrays["target_index"],
            arrays["prior_in_block"],
            partition,
            signature,
            stage,
            positions,
        )
        populations[name] = distances
        per_target[name] = {
            "positions": positions.tolist(),
            "stages": stage[positions].astype(int).tolist(),
            "distances": [None if value < 0 else int(value) for value in distances],
        }
    combined = np.concatenate([populations[name] for name in PARTITIONS])
    result = _sealed(
        {
            "schema_version": 1,
            "admission_hash": record["admission_hash"],
            "split_hash": assignment["split_hash"],
            "labels_hash": labels["labels_hash"],
            "targets_hash": targets["targets_hash"],
            "definition": {
                "targets": "eligible gate targets (APT, stage >= 2) of Train and Validation",
                "evidence": "most recent earlier-stage APT flow of the host, same block",
                "visible_evidence_partitions": ["train", "validation", "gap"],
                "distance": "history positions back from the target (evidence fits L if < L)",
                "reach_lengths": list(REACH),
            },
            "summary": {
                **{name: summarize(populations[name]) for name in PARTITIONS},
                "train_and_validation": summarize(combined),
            },
            "per_target": per_target,
            "test_labels_read": False,
        },
        "distances_hash",
    )
    write_json(output, result, overwrite=output.exists())
    return result


def read_distances(path):
    return _read_sealed(Path(path), "distances_hash")
