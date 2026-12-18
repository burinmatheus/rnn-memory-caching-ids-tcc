# Copied from src/ids_experiment/experiments/early_detection_records.py at bcce942 (feature 006, option B).
# Source sha256: 00d9a0ca33937558539b2e86f448d029fc6d79e5eea525441cd79d9f5ce755e4
# Changes: listed in src/ids_rnn_experiment/COPIES.json; nothing else differs.
"""The `early-detection` command: episodes and their per-run metric, sealed (feature 005,
US-028; data-model §6). Reconstructs the frozen protocol's own Test index, verifies every
run's persisted `predictions.npy` against it, derives episodes for both entity keys from
the preparation's context store, and computes `episode_metrics`/`aggregate` from
`evaluation/early_detection.py` -- itself never touching a file.

Episodes are derived from Train, Validation and Test's own `families.npy`/`attempted.npy`
(each split writes its own); `gap` flows have a real label in the context store but no
persisted family, so they never start or extend an episode here, and `truncated_before` can
only see continuations across Train/Validation/Test boundaries, not through a `gap` segment
specifically -- a documented limitation of this implementation, not of the definition in
data-model.md.
"""

import hashlib
import io
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from ids_experiment.data.context import PARTITION_CODES, load_context_store, open_context_index
from ids_experiment.data.sequences import TestInputs
from ids_experiment.data.split import PARTITIONS
from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.environment import collect_environment
from ids_experiment.experiments.protocol import (
    TestAccessError,
    read_frozen_protocol,
    require_test_opened,
)
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    hash_json,
    read_json,
    write_json,
)
from ids_rnn_experiment.config import sequence_options
from ids_rnn_experiment.evaluation.early_detection import (
    aggregate,
    derive_episodes,
    episode_metrics,
)
from ids_rnn_experiment.experiments.compare import latest_comparison

KEY_KINDS = ("destination_host", "source_host")
DEFAULT_KS = (1, 10, 100)


class EarlyDetectionError(ExperimentError):
    def __init__(self, message, exit_code=ExitCode.ARTIFACT):
        super().__init__("INCOMPLETE_EARLY_DETECTION", message, exit_code)


def _sigmoid(logits):
    return 1.0 / (1.0 + np.exp(-np.asarray(logits, dtype=np.float64)))


def _merged_arrays(prepared_root, *, splits=PARTITIONS):
    """labels/families/attempted/keys/ranks/capture_ids/partitions/flow_ids of the attack
    targets of Train, Validation and Test, in position order (see module docstring re: `gap`).

    Only `labels == 1` rows ever reach `derive_episodes`, which sorts them stably by rank:
    selecting them first, in position order, keeps exactly its rows and their order. Built for
    every flow instead, the flow ids, captures and both keys of the 63 M-flow CSE-CIC-IDS2018
    took the process past the L4 runtime's 51 GB of RAM, and it was killed (2026-09-30).
    """
    prepared_root = Path(prepared_root)
    store = load_context_store(prepared_root)
    labels = np.load(prepared_root / "context/labels.npy", allow_pickle=False).copy()
    per_split = {}
    for split in splits:
        split_dir = prepared_root / split
        split_labels = np.load(split_dir / "labels.npy", allow_pickle=False)
        attempted_path = split_dir / "attempted.npy"
        per_split[split] = (
            read_json(split_dir / "families.json")["codes"],
            np.load(split_dir / "families.npy", allow_pickle=False),
            np.load(attempted_path, allow_pickle=False)
            if attempted_path.exists()
            else np.full(len(split_labels), -1, dtype=np.int8),
        )
        mask = store.partition == PARTITION_CODES[split]
        labels[mask] = split_labels[store.partition_position[mask]]

    keep = np.isin(store.partition, [PARTITION_CODES[name] for name in splits])
    chosen = np.flatnonzero(keep & (labels == 1))
    families = np.empty(len(chosen), dtype=object)
    attempted = np.full(len(chosen), -1, dtype=np.int8)
    for split, (registry, codes, split_attempted) in per_split.items():
        in_split = store.partition[chosen] == PARTITION_CODES[split]
        target_positions = store.partition_position[chosen[in_split]]
        families[in_split] = np.array(
            [registry[code] for code in codes[target_positions]], dtype=object
        )
        attempted[in_split] = split_attempted[target_positions]

    slot = np.full(store.num_flows, -1, dtype=np.int64)
    slot[chosen] = np.arange(len(chosen))
    flow_ids = np.empty(len(chosen), dtype=object)
    capture_ids = np.empty(len(chosen), dtype=object)
    destination_keys = np.empty(len(chosen), dtype=object)
    source_keys = np.empty(len(chosen), dtype=object)
    with open_context_index(prepared_root) as connection:
        cursor = connection.execute(
            "SELECT position, flow_id, capture_id, destination_key, source_key "
            "FROM context ORDER BY position"
        )
        for batch in iter(lambda: cursor.fetchmany(200000), []):
            positions = np.fromiter((row[0] for row in batch), dtype=np.int64, count=len(batch))
            for row in np.flatnonzero(slot[positions] >= 0):
                position, flow_id, capture_id, destination_key, source_key = batch[row]
                target = slot[position]
                flow_ids[target] = flow_id
                capture_ids[target] = capture_id
                destination_keys[target] = destination_key
                source_keys[target] = source_key

    return {
        "labels": labels[chosen],
        "families": families,
        "attempted": attempted,
        "keys": {"destination_host": destination_keys, "source_host": source_keys},
        "ranks": store.rank[chosen],
        "capture_ids": capture_ids,
        "partitions": np.array(
            [PARTITIONS[code] for code in store.partition[chosen]], dtype=object
        ),
        "flow_ids": flow_ids,
    }


def _positions_in_index(index):
    target_positions = index.partition_positions()
    flow_ids = np.asarray(index.flow_ids)[target_positions]
    return {fid.decode("ascii"): row for row, fid in enumerate(flow_ids)}


def _predictions(root, run_id, evaluation_id):
    directory = root / run_id / "evaluations" / evaluation_id
    descriptor = read_json(directory / "predictions.json")
    payload = (directory / "predictions.npy").read_bytes()
    if hashlib.sha256(payload).hexdigest() != descriptor["predictions_sha256"]:
        raise EarlyDetectionError(f"{run_id}: predictions.npy differs from its descriptor")
    logits = np.load(io.BytesIO(payload), allow_pickle=False)
    return logits.astype(np.float64), descriptor


def _stringify_int_keys(aggregated):
    """`aggregate()` keys `recall_at_k` by the integer `k` and `per_seed` by the integer
    seed (its own, directly-tested API); JSON records require string keys, so the
    persistence boundary converts them here."""
    for families in aggregated["by_group"].values():
        for models in families.values():
            for entry in models.values():
                entry["recall_at_k"] = {str(k): v for k, v in entry["recall_at_k"].items()}
    for families in aggregated["mc_minus_rnn"].values():
        for metrics in families.values():
            for entry in metrics.values():
                entry["per_seed"] = {str(seed): value for seed, value in entry["per_seed"].items()}
    return aggregated


def early_detection_test(results_root, experiment_id, *, prepared=None, ks=DEFAULT_KS):
    root = Path(results_root) / experiment_id
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    if experiment["state"] not in ("test_opened", "evaluated"):
        raise TestAccessError(
            f"{experiment_id}: Test has not been opened by an authorized evaluation "
            f"(state {experiment['state']!r})"
        )
    protocol = read_frozen_protocol(root)
    comparison = latest_comparison(root)
    if comparison["protocol_id"] != protocol["protocol_id"]:
        raise EarlyDetectionError(f"{experiment_id}: comparison and frozen protocol disagree")
    # `rank_unit_seconds` is seconds per rank unit (1e-6 for the microsecond ranks of
    # CSE-CIC-IDS2018); `derive_episodes` divides rank differences by units per second, its
    # reciprocal. Passed as is, it turned every 2018 gap into ~1e12 times its length and
    # every target into an episode of its own (2026-10-01); 2017 ranks (1) never showed it.
    units_per_second = 1.0 / (protocol.get("rank_unit_seconds") or 1)
    segment_seconds = protocol["split"]["segment_seconds"]
    # `--prepared` overrides the frozen protocol's own (possibly foreign-machine) absolute
    # path, the same location-only convention `inspect` uses.
    prepared_root = Path(prepared) if prepared else Path(protocol["preparation_ref"])

    # MR-307-style logged access: nothing below reads a Test byte before this succeeds.
    access = require_test_opened(root, purpose="early-detection")["event"]

    construction = sequence_options(protocol["sequence"])
    test_inputs = TestInputs.load(
        prepared_root,
        length=protocol["sequence"]["length"],
        stride=protocol["sequence"]["stride"],
        **construction,
    )
    index = test_inputs.test.index
    positions_in_index = _positions_in_index(index)

    arrays = _merged_arrays(prepared_root)
    episodes_by_key = {
        key_kind: derive_episodes(
            arrays["labels"],
            arrays["families"],
            arrays["attempted"],
            arrays["keys"][key_kind],
            arrays["ranks"],
            arrays["capture_ids"],
            arrays["partitions"],
            arrays["flow_ids"],
            segment_seconds=segment_seconds,
            units_per_second=units_per_second,
            key_kind=key_kind,
        )
        for key_kind in KEY_KINDS
    }

    # Episodes are derived over Train, Validation and Test so that `truncated_before` can see
    # a campaign that began in an earlier partition; only Test's own episodes have alarms (the
    # predictions are Test's), so only they are measured, aggregated and listed. Counted
    # among them, the others could never be detected and only diluted every fraction.
    test_episodes = {
        key_kind: [episode for episode in episodes if episode["partition"] == "test"]
        for key_kind, episodes in episodes_by_key.items()
    }
    per_run_rows = []
    per_run_by_pair = {}
    for pair, checkpoint in sorted(protocol["checkpoints"].items()):
        model, seed = checkpoint["model"], checkpoint["seed"]
        run_id = checkpoint["run_id"]
        logits, descriptor = _predictions(root, run_id, comparison["evaluation_id"])
        if descriptor["sequence_index_hash"] != index.index_hash:
            raise EarlyDetectionError(
                f"{run_id}: persisted predictions do not match the reconstructed Test index"
            )
        if descriptor["targets_flow_ids_hash"] != index.targets_flow_ids_hash:
            raise EarlyDetectionError(f"{run_id}: predictions target a different set of flows")
        probabilities = _sigmoid(logits)
        threshold = checkpoint["validation_threshold"]
        rows_for_pair = []
        for key_kind in KEY_KINDS:
            for episode in test_episodes[key_kind]:
                metrics = episode_metrics(episode, positions_in_index, probabilities, threshold, ks)
                row = {
                    "key_kind": key_kind,
                    "family": episode["family"],
                    "model": model,
                    "seed": seed,
                    "run_id": run_id,
                    "episode_id": episode["episode_id"],
                    "size": episode["size"],
                    **metrics,
                }
                per_run_rows.append(row)
                rows_for_pair.append(row)
        per_run_by_pair[pair] = rows_for_pair

    aggregated = _stringify_int_keys(aggregate(per_run_rows, ks=list(ks)))
    episodes_public = {
        key_kind: [
            {k: v for k, v in episode.items() if k not in ("flow_ids", "seconds_offsets")}
            for episode in episodes
        ]
        for key_kind, episodes in test_episodes.items()
    }
    content = {
        "schema_version": 1,
        "kind": "early_detection",
        "experiment_id": experiment_id,
        "experiment_kind": experiment["experiment_kind"],
        "protocol_id": protocol["protocol_id"],
        "protocol_hash": protocol["protocol_hash"],
        "evaluation_id": comparison["evaluation_id"],
        "segment_seconds": segment_seconds,
        "units_per_second": units_per_second,
        "ks": list(ks),
        "primary_key_kind": "destination_host",
        "episodes": episodes_public,
        "aggregate": aggregated,
        "test_access_refs": {"event": access},
    }
    record_id = (
        "early-detection-"
        + hash_json({k: v for k, v in content.items() if k != "test_access_refs"})[:32]
    )
    record_path = root / "early-detection" / f"{record_id}.json"
    if record_path.is_file():
        record = _read_sealed(record_path, "record_hash")
        _publish_summary(root, record)
        return record
    created_at = datetime.now(UTC)
    record = _sealed(
        {
            **content,
            "record_id": record_id,
            "environment": collect_environment(device="cpu", tracking_mode="disabled"),
            "created_at": created_at.isoformat(),
            "timestamp_ms": int(created_at.timestamp() * 1000),
        },
        "record_hash",
    )
    write_json(record_path, record)
    _publish_summary(root, record)
    return record


def _publish_summary(root, record):
    write_json(
        Path(root) / "early-detection.json",
        {
            "schema_version": 1,
            "record_id": record["record_id"],
            "experiment_id": record["experiment_id"],
            "primary_key_kind": record["primary_key_kind"],
            "reference": f"early-detection/{record['record_id']}.json",
            "record_hash": record["record_hash"],
        },
        overwrite=(Path(root) / "early-detection.json").exists(),
    )


def early_detection_validation(results_root, experiment_id):
    """Development-only: `--partition validation` never reevaluates and never opens Test.

    Nothing in this codebase persists per-epoch Validation logits anywhere a later command
    could read them, so this always refuses -- honestly, rather than silently reevaluating a
    checkpoint (which `early-detection` must never do)."""
    root = Path(results_root) / experiment_id
    if not (root / "experiment.json").is_file():
        raise EarlyDetectionError(f"{experiment_id}: no local experiment record")
    raise EarlyDetectionError(
        f"{experiment_id}: no persisted Validation predictions are available; "
        "early-detection on Validation requires an artifact this codebase does not "
        "currently write, and never reevaluates a checkpoint to produce one"
    )
