"""The sealed record of one view (`sparse-<view>.json`; plan R-01 to R-03).

Reads Train and Validation labels only. It records the rule, the coverage of the gate-set targets
per partition (eligible, positives, negatives, hosts, discarded fraction), the hash of the
target positions (the same for both views, R-02), the view hash that the runs carry as
`targets_hash`, and, for a view with the C&C (`sparse`, `masked`, `cc_only`), the distances that feed
H-F and H-G.
"""

from pathlib import Path

from ids_ctu13_experiment.config import ConfigurationError, Ctu13Error
from ids_ctu13_sparse_experiment.data.sparse import view_rule
from ids_ctu13_sparse_experiment.data.tensors import load_view
from ids_experiment.experiments.records import _read_sealed, _sealed, write_json

# Design 3 (spec, Clarifications 2026-10-09, second redesign): the final experiments run on the
# C&C-only views, under their own results root; the views of designs 1 and 2 stay available to
# reproduce their recorded stop and leak.
VIEW_EXPERIMENTS = {
    "ablation010": "cc_only_ablation",
    "ceiling010": "cc_only",
    "grid010": "cc_only",
}


def check_view(experiment_id, view):
    """The final experiments name their view; any other identifier takes the one passed."""
    for prefix, expected in VIEW_EXPERIMENTS.items():
        if experiment_id.startswith(f"{prefix}-") and view != expected:
            raise ConfigurationError(f"{experiment_id} runs on the {expected} view")
    return view


def record_view(admitted, view, output):
    output = Path(output)
    loaded = load_view(admitted, view=view)
    built = loaded["view"]
    coverage = built["coverage"]
    for name in ("train", "validation"):
        if not coverage[name]["positive"] or not coverage[name]["negative"]:
            raise Ctu13Error(
                "INSUFFICIENT_TARGETS", f"The {name} gate set of the view lacks a class"
            )
    record = _sealed(
        {
            "schema_version": 1,
            "view": view,
            "rule": view_rule(view),
            "max_length": loaded["targets"]["max_length"],
            "admission_identity": {
                "admission_hash": loaded["record"]["admission_hash"],
                "partition_hash": loaded["partition"]["partition_hash"],
                "labels_hash": loaded["labels"]["labels_hash"],
                "targets_hash_009": loaded["targets"]["targets_hash"],
                "preprocessor_hash": loaded["targets"]["preprocessor_hash"],
            },
            "view_hash": built["view_hash"],
            "targets_sha256": built["targets_sha256"],
            "kept_entries": int(len(built["kept"])),
            "coverage": coverage,
            "distances": built["distances"] or None,
            "test_read": False,
        },
        "record_hash",
    )
    write_json(output, record, overwrite=output.exists())
    return record


def read_view(path):
    return _read_sealed(Path(path), "record_hash")
