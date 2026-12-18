# Copied from src/ids_experiment/evaluation/early_detection.py at bcce942 (feature 006, option B).
# Source sha256: 811ab578f2b30dd7beb2e9db8e875dd1aaf41796a7474cd581e953ba455ec101
# Changes: listed in src/ids_rnn_experiment/COPIES.json; nothing else differs.
"""Early-detection episodes and their per-run metric (feature 005, US-028; data-model §6).

Pure functions over already-loaded arrays: no file is ever opened here, so every behaviour
is directly testable against hand-computed values. The caller (`experiments/
early_detection_records.py`, T437) owns every read (context store, `predictions.npy`,
`attempted.npy`) and every authorization check (`require_test_opened`); this module never
decides whether a read is allowed.

An episode is the maximal run of consecutive attack targets of one family and one entity
key (destination host, primary, or source host, secondary) inside one capture file, where
consecutive targets are never more than `segment_seconds` (real time) apart. `Attempted`
targets are included by construction: the caller's binary label already counts them as
attacks (spec Clarifications, option A), so this module never special-cases them beyond the
diagnostic `attempted_fraction`.
"""

import hashlib

import numpy as np


def _episode_id(key_kind, family, entity_key, first_flow_id):
    digest = hashlib.sha256(
        f"{key_kind}:{family}:{entity_key}:{first_flow_id}".encode()
    ).hexdigest()
    return digest[:32]


def derive_episodes(
    labels,
    families,
    attempted,
    keys,
    ranks,
    capture_ids,
    partitions,
    flow_ids,
    *,
    segment_seconds,
    units_per_second,
    key_kind,
):
    """Episodes over every flow the caller admits (one or several partitions at once).

    Every array is aligned by position, one row per flow, in any order (they are sorted by
    rank here). Grouped by (capture_id, family, entity key) -- files never share a day in
    either admitted dataset, so grouping by capture_id alone keeps episodes inside one file.
    A target is any flow with `labels == 1`. A new episode starts whenever, between two
    consecutive targets of the same group, either the real-time gap is strictly greater than
    `segment_seconds`, or the partition changes -- `size` only ever counts one partition's
    own targets (research R-09), so a campaign that straddles a partition boundary (most
    often a `gap` segment) becomes two adjacent episodes. `truncated_before` is true when the
    immediately preceding episode of the same group ends within `segment_seconds` of this
    one's start: it marks that continuation, as opposed to a genuinely new start.
    """
    labels = np.asarray(labels)
    families = np.asarray(families)
    attempted = np.asarray(attempted)
    keys = np.asarray(keys)
    ranks = np.asarray(ranks, dtype=np.int64)
    capture_ids = np.asarray(capture_ids)
    partitions = np.asarray(partitions)
    flow_ids = np.asarray(flow_ids)

    target_positions = np.nonzero(labels == 1)[0]
    if target_positions.size == 0:
        return []
    order = target_positions[np.argsort(ranks[target_positions], kind="stable")]

    groups = {}
    group_order = []
    for position in order:
        group_key = (str(capture_ids[position]), str(families[position]), str(keys[position]))
        if group_key not in groups:
            groups[group_key] = []
            group_order.append(group_key)
        groups[group_key].append(int(position))

    episodes = []
    for group_key in group_order:
        capture_id, family, entity_key = group_key
        positions = groups[group_key]
        chunk, chunks = [positions[0]], []
        for previous, position in zip(positions, positions[1:], strict=False):
            gap_seconds = (int(ranks[position]) - int(ranks[previous])) / units_per_second
            # `size` counts one partition's own targets (research R-09): a partition change
            # always starts a new episode too, even at zero gap, so `truncated_before` can
            # tell "this episode is a continuation cut short by the partition boundary" from
            # "this is genuinely where the attack against this entity started".
            if gap_seconds > segment_seconds or partitions[position] != partitions[previous]:
                chunks.append(chunk)
                chunk = []
            chunk.append(position)
        chunks.append(chunk)
        for chunk_positions in chunks:
            episodes.append(
                _build_episode(
                    chunk_positions,
                    key_kind=key_kind,
                    family=family,
                    entity_key=entity_key,
                    capture_id=capture_id,
                    ranks=ranks,
                    flow_ids=flow_ids,
                    partitions=partitions,
                    attempted=attempted,
                    units_per_second=units_per_second,
                )
            )

    by_group = {}
    for episode in episodes:
        group_key = (episode["capture_id"], episode["family"], episode["entity_key"])
        by_group.setdefault(group_key, []).append(episode)
    for group_episodes in by_group.values():
        group_episodes.sort(key=lambda entry: entry["start_rank"])
        previous = None
        for episode in group_episodes:
            episode["truncated_before"] = previous is not None and (
                (episode["start_rank"] - previous["end_rank"]) / units_per_second <= segment_seconds
            )
            previous = episode

    episodes.sort(key=lambda entry: (entry["capture_id"], entry["family"], entry["start_rank"]))
    return episodes


def _build_episode(
    positions,
    *,
    key_kind,
    family,
    entity_key,
    capture_id,
    ranks,
    flow_ids,
    partitions,
    attempted,
    units_per_second,
):
    start_rank = int(ranks[positions[0]])
    end_rank = int(ranks[positions[-1]])
    flow_id_list = [str(flow_ids[p]) for p in positions]
    attempted_values = attempted[positions]
    seconds_since_midnight = int(start_rank // units_per_second) % 86400
    return {
        "episode_id": _episode_id(key_kind, family, entity_key, flow_id_list[0]),
        "key_kind": key_kind,
        "family": family,
        "entity_key": entity_key,
        "partition": str(partitions[positions[0]]),
        "capture_id": capture_id,
        "start_rank": start_rank,
        "end_rank": end_rank,
        "start_seconds_in_day": seconds_since_midnight,
        "size": len(positions),
        "attempted_fraction": float((attempted_values >= 0).mean()),
        "truncated_before": False,  # overwritten by `derive_episodes` once all episodes exist
        # Internal, used by `episode_metrics` to join with a sequence index; not part of the
        # data-model's public episode fields, but never written verbatim to a record either.
        "flow_ids": flow_id_list,
        "seconds_offsets": [(int(ranks[p]) - start_rank) / units_per_second for p in positions],
    }


def episode_metrics(episode, positions_in_index, probabilities, threshold, ks):
    """Per-run outcome of one episode: first alarm, `recall_at_k`, and how much of it the
    evaluated construction could even index (`size_indexed`).

    `positions_in_index` maps a flow_id to its position in `probabilities` (already a
    probability in [0, 1], not a logit); a target absent from it has no valid window in the
    construction being evaluated and is excluded from `size_indexed`.
    """
    probabilities = np.asarray(probabilities)
    indices, offsets = [], []
    for flow_id, offset in zip(episode["flow_ids"], episode["seconds_offsets"], strict=True):
        if flow_id in positions_in_index:
            indices.append(positions_in_index[flow_id])
            offsets.append(offset)
    size_indexed = len(indices)
    if size_indexed == 0:
        return {
            "detected": False,
            "targets_until_first_alarm": None,
            "seconds_until_first_alarm": None,
            "recall_at_k": dict.fromkeys(ks),
            "size_indexed": 0,
        }
    alarms = probabilities[indices] >= threshold
    first = int(np.argmax(alarms)) if alarms.any() else None
    detected = first is not None
    recall_at_k = {}
    for k in ks:
        window = alarms[: min(k, size_indexed)]
        recall_at_k[k] = float(window.mean()) if window.size else None
    return {
        "detected": detected,
        "targets_until_first_alarm": first if detected else None,
        "seconds_until_first_alarm": offsets[first] if detected else None,
        "recall_at_k": recall_at_k,
        "size_indexed": size_indexed,
    }


def _mean_std(values):
    present = [value for value in values if value is not None]
    if not present:
        return {"mean": None, "stdev": None, "n": 0}
    mean = sum(present) / len(present)
    if len(present) < 2:
        return {"mean": mean, "stdev": None, "n": len(present)}
    variance = sum((value - mean) ** 2 for value in present) / (len(present) - 1)
    return {"mean": mean, "stdev": variance**0.5, "n": len(present)}


def aggregate(per_run_rows, *, ks):
    """By (key_kind, family, model): detected fraction, targets-until-alarm, recall_at_k.
    By (key_kind, family): the MC - RNN paired difference of each of those metrics, paired
    by (episode, seed) then averaged with dispersion across seeds. `significance` is always
    `None`: mean and dispersion alone prove nothing (the convention this project uses
    everywhere else a paired difference is reported).

    `per_run_rows`: one dict per (run, episode) with `key_kind`, `family`, `model`, `seed`,
    `episode_id` and the fields `episode_metrics` returns (`detected`,
    `targets_until_first_alarm`, `recall_at_k`).
    """
    by_group = {}
    for row in per_run_rows:
        by_group.setdefault(row["key_kind"], {}).setdefault(row["family"], {}).setdefault(
            row["model"], []
        ).append(row)

    by_group_summary = {}
    for key_kind, families in by_group.items():
        by_group_summary[key_kind] = {}
        for family, models in families.items():
            by_group_summary[key_kind][family] = {}
            for model, rows in models.items():
                detected = [row["detected"] for row in rows]
                until_first = [row["targets_until_first_alarm"] for row in rows if row["detected"]]
                by_group_summary[key_kind][family][model] = {
                    "episodes": len(rows),
                    "detected_fraction": (sum(detected) / len(detected)) if detected else None,
                    "targets_until_first_alarm": {
                        "median": float(np.median(until_first)) if until_first else None,
                        "p90": float(np.percentile(until_first, 90)) if until_first else None,
                    },
                    "recall_at_k": {
                        k: _mean_std([row["recall_at_k"].get(k) for row in rows])["mean"]
                        for k in ks
                    },
                }

    by_seed = {}
    for row in per_run_rows:
        by_seed.setdefault((row["key_kind"], row["family"], row["model"], row["seed"]), []).append(
            row
        )
    per_seed_metric = {}
    for (key_kind, family, model, seed), rows in by_seed.items():
        detected_fraction = sum(row["detected"] for row in rows) / len(rows) if rows else None
        entry = {"detected_fraction": detected_fraction}
        for k in ks:
            entry[f"recall_at_{k}"] = _mean_std([row["recall_at_k"].get(k) for row in rows])["mean"]
        per_seed_metric.setdefault((key_kind, family, seed), {})[model] = entry

    per_seed_differences = {}
    for (key_kind, family, seed), by_model in per_seed_metric.items():
        if "rnn" not in by_model or "rnn_mc" not in by_model:
            continue
        for metric, rnn_value in by_model["rnn"].items():
            mc_value = by_model["rnn_mc"][metric]
            if rnn_value is None or mc_value is None:
                continue
            per_seed_differences.setdefault((key_kind, family), {}).setdefault(metric, {})[seed] = (
                mc_value - rnn_value
            )

    mc_minus_rnn = {}
    for (key_kind, family), metrics in per_seed_differences.items():
        mc_minus_rnn.setdefault(key_kind, {})[family] = {
            metric: {**_mean_std(list(per_seed.values())), "per_seed": per_seed}
            for metric, per_seed in metrics.items()
        }

    return {
        "by_group": by_group_summary,
        "mc_minus_rnn": mc_minus_rnn,
        "significance": None,
        "significance_reason": (
            "no_prior_statistical_protocol; mean and dispersion alone prove nothing"
        ),
    }
