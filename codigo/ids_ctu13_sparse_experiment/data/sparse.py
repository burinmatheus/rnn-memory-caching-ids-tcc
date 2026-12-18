"""The sparse view of the host histories (specs/010-ctu13-sparse-evidence, plan R-01 to R-03).

Feature 009 keeps, for every (scenario, address) host, the admitted positions where it is either
endpoint (`history[offsets[h]:offsets[h + 1]]`). The sparse view keeps only the entries whose
class is in `KEEP[view]`:

- `sparse`: context (−1) and botnet C&C (2), so a host's own labelled flows (normal 0, botnet
  without C&C 1) are removed, the same rule for bots and normal hosts;
- `ablation`: context (−1) only, so the C&C is removed as well.

The window of a target `p` (a gate-set flow, class 0 or 1, never kept) is the `L − 1` kept
entries of its host before it in the same block, followed by the target itself. With the global
running count `C` of kept entries along `history`, those entries are `S[C[i] − L + 1 : C[i]]`,
where `S` lists the kept history entries and `i` is the target's entry. A target is eligible with
at least `max_length − 1` context entries (class −1) before it in its block, the ablation count,
which never exceeds the sparse one: the same targets for every L and both views (plan R-02).

The sparse distance of a positive target is `C[i] − q`, where `q` is the sparse index of the
latest C&C flow whose source is the host, inside the block; it fits the window of L when it is
smaller than L (plan R-03).

**Design 2, the masked views** (spec, Clarifications 2026-10-09, redesign): the removal above
leaves the C&C one or two positions before the target, so nothing is distant. The masked views
keep every history entry at its real position (the window of feature 009) and replace the
features of each entry whose class is not in `KEEP[view]` with one placeholder token:

- `masked`: context (−1) and C&C (2) keep their features; the host's own labelled flows (0, 1)
  become placeholders;
- `masked_ablation`: only context keeps its features; the C&C is a placeholder too, so both views
  have the same placeholders at the same positions and differ only in the C&C content.

**Design 3, the C&C-only views** (redesign after the design 2 ablation leaked): `cc_only`
keeps the features of the C&C flows (2) only, so context becomes the placeholder too and the
window holds placeholders, the C&C some positions back, and the target; `cc_only_ablation`
masks the C&C as well, so every entry before the target is the same placeholder.

Their targets are those of feature 009 (at least `max_length − 1` entries before the target in
its block), and the distance of a positive target is the feature 009 distance: positions back to
its host's latest C&C flow (source = host) in the block.
"""

import hashlib

import numpy as np

from ids_ctu13_experiment.data.hosts import gate_service
from ids_experiment.experiments.records import hash_json
from ids_unraveled_experiment.data.distances import summarize

KEEP = {
    "sparse": (-1, 2),
    "ablation": (-1,),
    "masked": (-1, 2),
    "masked_ablation": (-1,),
    "cc_only": (2,),
    "cc_only_ablation": (),
}
VIEWS = tuple(KEEP)
MASKED = ("masked", "masked_ablation", "cc_only", "cc_only_ablation")
DESIGN = {"masked": 2, "masked_ablation": 2, "cc_only": 3, "cc_only_ablation": 3}
# The view whose distances feed the gate, for each design.
WITH_CC = ("sparse", "masked", "cc_only")
CC = 2


def view_rule(view):
    if view not in KEEP:
        raise ValueError(f"view is one of {VIEWS}")
    if view in MASKED:
        return {
            "view": view,
            "design": DESIGN[view],
            "real_classes": list(KEEP[view]),
            "other_entries": "placeholder token at their position",
            "target": "appended as last element",
        }
    return {"view": view, "kept_classes": list(KEEP[view]), "target": "appended as last element"}


def real_entries(history, classes, view):
    """Entries whose own features enter the window (the rest are removed or masked)."""
    return np.isin(classes[history], KEEP[view])


def sparse_index(history, classes, view):
    """(keep mask over history entries, S = kept entries, C = running kept count with C[0] = 0).

    A masked view keeps every entry (its placeholders hold their positions)."""
    if view in MASKED:
        keep = np.ones(len(history), dtype=bool)
    else:
        keep = real_entries(history, classes, view)
    running = np.zeros(len(history) + 1, dtype=np.int64)
    np.cumsum(keep, out=running[1:])
    return keep, np.flatnonzero(keep), running


def sparse_prior(running, target_index, prior_in_block, positions):
    """Kept entries of the target's host before it, in its block."""
    entry = target_index[positions]
    start = entry - prior_in_block[positions]
    return running[entry] - running[start]


def sparse_distances(
    history, offsets, classes, src_host, running, keep, target_index, prior, positions
):
    """Sparse positions back to the host's latest C&C (source = host) in the block, or −1."""
    owner = np.repeat(np.arange(len(offsets) - 1), np.diff(offsets))
    kept = np.flatnonzero(keep)
    cc_sparse = np.flatnonzero(
        (classes[history[kept]] == CC) & (src_host[history[kept]] == owner[kept])
    )
    entry = target_index[positions]
    count = running[entry]
    start = running[entry - prior[positions]]
    found = np.searchsorted(cc_sparse, count, side="left") - 1
    latest = np.where(found >= 0, cc_sparse[np.maximum(found, 0)], -1)
    return np.where((latest >= 0) & (latest >= start), count - latest, -1)


def build_view(
    arrays,
    classes,
    src_host,
    numeric,
    categorical,
    dictionaries,
    services,
    *,
    view,
    max_length,
    partitions,
):
    """Positions of the eligible gate-set targets per partition, and the distances (sparse view)."""
    history, offsets = arrays["history"], arrays["offsets"]
    keep, kept, running = sparse_index(history, classes, view)
    _, _, context = sparse_index(history, classes, "masked" if view in MASKED else "ablation")
    result = {"positions": {}, "prior": {}, "coverage": {}, "distances": {}}
    for name in partitions:
        candidates = arrays[name]
        gate = gate_service(numeric[candidates], categorical[candidates], dictionaries, services)
        gate &= np.isin(classes[candidates], (0, 1))
        candidates = candidates[gate]
        prior = sparse_prior(context, arrays["target_index"], arrays["prior_in_block"], candidates)
        eligible = prior >= max_length - 1
        positions = candidates[eligible]
        result["positions"][name] = positions
        result["prior"][name] = prior[eligible]
        labels = classes[positions]
        result["coverage"][name] = {
            "gate_candidates": int(len(candidates)),
            "eligible": int(len(positions)),
            "positive": int((labels == 1).sum()),
            "negative": int((labels == 0).sum()),
            "positive_hosts": int(len(np.unique(src_host[positions[labels == 1]]))),
            "negative_hosts": int(len(np.unique(src_host[positions[labels == 0]]))),
            "discarded_fraction": None
            if not len(candidates)
            else float(1 - len(positions) / len(candidates)),
        }
        if view in WITH_CC:
            positive = positions[labels == 1]
            result["distances"][name] = summarize(
                sparse_distances(
                    history,
                    offsets,
                    classes,
                    src_host,
                    running,
                    keep,
                    arrays["target_index"],
                    arrays["prior_in_block"],
                    positive,
                )
            )
    if view in WITH_CC and {"train", "validation"} <= set(partitions):
        both = np.concatenate(
            [
                result["positions"][n][classes[result["positions"][n]] == 1]
                for n in ("train", "validation")
            ]
        )
        result["distances"]["train_and_validation"] = summarize(
            sparse_distances(
                history,
                offsets,
                classes,
                src_host,
                running,
                keep,
                arrays["target_index"],
                arrays["prior_in_block"],
                both,
            )
        )
    # Train and Validation only, so placing the Test targets keeps the identity of training.
    result["targets_sha256"] = {
        name: hashlib.sha256(np.ascontiguousarray(values, np.int64).tobytes()).hexdigest()
        for name, values in result["positions"].items()
        if name in ("train", "validation")
    }
    result["kept"] = kept
    result["real"] = real_entries(history, classes, view)[kept]
    result["running"] = running
    result["view_hash"] = hash_json(
        {
            **view_rule(view),
            "eligibility": "history entries before the target in its block"
            if view in MASKED
            else "context entries (class -1) before the target in its block",
            "max_length": max_length,
            "positions": result["targets_sha256"],
        }
    )
    return result
