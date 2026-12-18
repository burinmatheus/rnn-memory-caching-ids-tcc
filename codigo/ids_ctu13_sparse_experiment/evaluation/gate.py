"""The feature 010 gate (spec, Hypothesis handling; plan R-05).

- **H‑V (no leakage)**: in every ablation experiment (`ablation010-L<L>`), the Validation gate-set
  ROC‑AUC is at most that of `ceiling010-L1` with the same seed plus `LEAK_MARGIN`, in at least 2
  of 3 seeds: the context without the C&C adds no separation beyond the target flow itself (spec,
  Clarifications 2026-10-09, amendment before any feature 010 number: the target alone gives
  ROC‑AUC ≈ 0.70 in feature 009, so an absolute 0.60 would fail by construction);
- **H‑E (room for memory)**: `ceiling010-L1` has a Validation gate-set PR‑AUC below 0.99 in at
  least 2 of 3 seeds;
- **H‑F / H‑G**: the distance summary of the view with the C&C (`view-cc_only.json` in design 3,
  Train + Validation) has a median of at least 64 and a reach within 4096 of at least 0.5.

The ceiling must have run on the view with the C&C and the ablation on its ablation (their
`targets_hash` is the view hash), both over the same targets.

`gate-evidence.json` records; the researcher decides; `gate_decision` and
`require_gate_approved` are those of feature 008, imported unchanged.
"""

import re
from pathlib import Path

from ids_ctu13_experiment.config import Ctu13Error
from ids_experiment.experiments.records import (
    RecordError,
    _read_sealed,
    _sealed,
    file_hash,
    write_json,
)
from ids_unraveled_experiment.config import GATE_THRESHOLDS
from ids_unraveled_experiment.evaluation.gate import (
    SELECTED,
    _latest_runs,
    gate_decision,
    require_gate_approved,
)
from ids_unraveled_experiment.experiments.runs import read_experiment

__all__ = ["gate_decision", "gate_evidence", "require_gate_approved"]

LEAK_MARGIN = 0.05
ABLATION = re.compile(r"ablation010-L(?P<length>\d+)")
GATE_METRICS = "gate-metrics.json"


def _table(results_root, pattern):
    table = {}
    for path in sorted(Path(results_root).iterdir()):
        match = pattern.fullmatch(path.name)
        if match is None or not (path / "experiment.json").exists():
            continue
        experiment = read_experiment(path)
        values = {}
        for logical, record in sorted(_latest_runs(path, experiment).items()):
            if record["state"] not in SELECTED:
                values[str(record["seed"])] = None
                continue
            metrics_path = path / record["run_id"] / GATE_METRICS
            if not metrics_path.exists():
                raise RecordError(f"No gate metrics for {logical}")
            metrics = _read_sealed(metrics_path, "record_hash")
            values[str(record["seed"])] = {
                "pr_auc": metrics["pr_auc"],
                "roc_auc": metrics["roc_auc"],
            }
        table[int(match["length"])] = {
            "experiment_kind": experiment["experiment_kind"],
            "admission_identity": experiment["admission_identity"],
            "by_seed": values,
        }
    return dict(sorted(table.items()))


def _count(values, predicate):
    return sum(value is not None and predicate(value) for value in values.values())


PAIRS = {"sparse": "ablation", "masked": "masked_ablation", "cc_only": "cc_only_ablation"}


def _check_views(view, other, ablation, ceiling):
    if PAIRS.get(view["view"]) != other["view"]:
        raise RecordError("Pass the view with the C&C, then its ablation (same design)")
    if view["targets_sha256"] != other["targets_sha256"]:
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "The two views have different targets")
    for record, entries in ((view, ceiling), (other, ablation)):
        for entry in entries.values():
            identity = entry["admission_identity"]
            if (
                identity["targets_hash"] != record["view_hash"]
                or identity["admission_hash"] != record["admission_identity"]["admission_hash"]
            ):
                raise Ctu13Error(
                    "ADMISSION_IDENTITY_MISMATCH",
                    f"An experiment did not run on the {record['view']} view",
                )


def gate_evidence(results_root, view_record, ablation_record, output):
    """Evaluate H-V, H-E, H-F and H-G and seal `gate-evidence.json`."""
    results_root, output = Path(results_root), Path(output)
    ablation = _table(results_root, ABLATION)
    ceiling = _table(results_root, re.compile(r"ceiling010-L(?P<length>1)"))
    if not ablation or 1 not in ceiling:
        raise RecordError("The ablation experiments and ceiling010-L1 must exist")
    view = _read_sealed(Path(view_record), "record_hash")
    other = _read_sealed(Path(ablation_record), "record_hash")
    _check_views(view, other, ablation, ceiling)
    thresholds = dict(GATE_THRESHOLDS)
    required = thresholds["seeds_required"]
    l1 = ceiling[1]["by_seed"]

    def _leak(seed, value):
        reference = l1.get(seed)
        if value is None or reference is None:
            return None
        if value["roc_auc"] is None or reference["roc_auc"] is None:
            return None
        return value["roc_auc"] - reference["roc_auc"]

    leakage = {}
    for length, entry in ablation.items():
        excess = {seed: _leak(seed, value) for seed, value in entry["by_seed"].items()}
        leakage[str(length)] = {
            "roc_auc_by_seed": {s: (v or {}).get("roc_auc") for s, v in entry["by_seed"].items()},
            "excess_over_l1_by_seed": excess,
            "seeds_within_margin": sum(
                value is not None and value <= LEAK_MARGIN for value in excess.values()
            ),
        }
    h_v = all(item["seeds_within_margin"] >= required for item in leakage.values())
    reached = _count(
        l1, lambda v: v["pr_auc"] is not None and v["pr_auc"] >= thresholds["ceiling_pr_auc"]
    )
    summary = view["distances"]["train_and_validation"]
    median, reach = summary["median"], summary["within"][str(thresholds["reach_length"])]
    conditions = {
        "v_leakage": {
            "value": leakage,
            "fails_gate": not h_v,
            "reference_roc_auc_l1_by_seed": {s: (v or {}).get("roc_auc") for s, v in l1.items()},
            "rule": f"ablation ROC-AUC <= L = 1 ROC-AUC (same seed) + {LEAK_MARGIN} in >= 2 seeds"
            " at every ablation L",
        },
        "i_ceiling": {
            "value": {s: (v or {}).get("pr_auc") for s, v in l1.items()},
            "fails_gate": reached >= required,
            "rule": "sparse L = 1 PR-AUC >= 0.99 in >= 2 seeds fails",
        },
        "ii_distance": {
            "value": median,
            "fails_gate": median is None or median < thresholds["min_median_distance"],
            "rule": "median sparse distance < 64 fails",
        },
        "iii_reach": {
            "value": reach,
            "fails_gate": reach is None or reach < thresholds["min_reach_fraction"],
            "rule": "fewer than half of the positive targets with the C&C within 4096 fails",
        },
    }
    kinds = {entry["experiment_kind"] for entry in (*ablation.values(), *ceiling.values())}
    identity = next(iter(ceiling.values()))["admission_identity"]
    evidence = _sealed(
        {
            "schema_version": 1,
            "evidence_scope": "full",
            "evidence_kind": "final" if kinds == {"final"} else "development",
            "thresholds": {**thresholds, "leak_margin_over_l1_roc_auc": LEAK_MARGIN},
            "admission_identity": identity,
            "view_record_hash": view["record_hash"],
            "view_record_sha256": file_hash(view_record),
            "ablation_record_hash": other["record_hash"],
            "ablation_record_sha256": file_hash(ablation_record),
            "coverage": {view["view"]: view["coverage"], other["view"]: other["coverage"]},
            "distance_summary": summary,
            "conditions": conditions,
            "outcome": "fails"
            if any(condition["fails_gate"] for condition in conditions.values())
            else "passes",
            "decided": False,
            "test_read": False,
        },
        "evidence_hash",
    )
    write_json(output, evidence, overwrite=output.exists())
    return evidence
