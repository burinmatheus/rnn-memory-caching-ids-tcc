"""The sealed feature 010 records feature 011 is conditioned on (plan R-03).

`require_reference` reads the feature 010 design-3 root (`results/ctu010/design3/`) and checks,
before any training, freeze or comparison:
- the gate decision is approved, untampered and the pinned file (`DECISION_010_SHA256`);
- the C&C-only view record is the pinned file, of view `cc_only`, with the pinned view hash;
- the grid summary has an intact seal and is the pinned record.

`require_view` checks that the placed tensors are the C&C-only view with that same hash, so the
targets and windows are those of feature 010; `require_admitted_view` checks the same on the
admitted directory alone (no tensors, no device), for the `reference` command.
"""

from pathlib import Path

from ids_ctu13_stability_experiment import config as _config
from ids_ctu13_stability_experiment.config import ReferenceMismatch
from ids_experiment.experiments.records import RecordError, _read_sealed, file_hash
from ids_unraveled_experiment.evaluation.gate import require_gate_approved

DECISION = "gate-decision.json"
VIEW_RECORD = Path("views") / "view-cc_only.json"
SUMMARY = "summary.json"


def require_reference(results_010, *, final=True):
    root = Path(results_010)
    decision = require_gate_approved(
        root / DECISION, expected_sha256=_config.DECISION_010_SHA256, final=final
    )
    view_path = root / VIEW_RECORD
    if not view_path.is_file() or file_hash(view_path) != _config.VIEW_010_SHA256:
        raise ReferenceMismatch("The feature 010 C&C-only view record is not the pinned one")
    try:
        view = _read_sealed(view_path, "record_hash")
    except RecordError:
        raise ReferenceMismatch("The feature 010 view record failed its seal") from None
    if view["view"] != _config.VIEW or view["view_hash"] != _config.VIEW_HASH:
        raise ReferenceMismatch("The feature 010 view record is not the pinned C&C-only view")
    summary_path = root / SUMMARY
    if not summary_path.is_file():
        raise ReferenceMismatch("No feature 010 summary.json")
    try:
        summary = _read_sealed(summary_path, "record_hash")
    except RecordError:
        raise ReferenceMismatch("The feature 010 summary failed its seal") from None
    if summary["record_hash"] != _config.SUMMARY_010_RECORD_HASH:
        raise ReferenceMismatch("The feature 010 summary is not the pinned record")
    return {
        "decision": decision,
        "decision_sha256": _config.DECISION_010_SHA256,
        "view_sha256": _config.VIEW_010_SHA256,
        "view_hash": _config.VIEW_HASH,
        "summary": summary,
    }


def require_admitted_view(admitted):
    from ids_ctu13_sparse_experiment.data.tensors import load_view

    view_hash = load_view(admitted, view=_config.VIEW)["view"]["view_hash"]
    if view_hash != _config.VIEW_HASH:
        raise ReferenceMismatch("The admitted directory does not rebuild the pinned view")
    return view_hash


def require_view(tensors):
    if tensors.view != _config.VIEW or tensors.identity["targets_hash"] != _config.VIEW_HASH:
        raise ReferenceMismatch("The placed tensors are not the pinned feature 010 C&C-only view")
    return tensors
