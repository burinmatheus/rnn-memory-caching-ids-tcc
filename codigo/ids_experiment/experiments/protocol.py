"""Freezing the pair's shared controls, and gating/auditing every Test access.

Access states live on the experiment record itself: draft -> frozen -> test_opened ->
evaluated. `frozen-protocol.json`'s content and hash are immutable once written; the access
state and every access attempt are recorded separately (experiment.json's `state` plus the
append-only `test-access.jsonl`) and never rewrite that frozen content. Freeze never returns
to draft; a prior Test exposure is never erased or hidden by evaluating again with a new ID.
"""

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from ids_experiment.config import sequence_options
from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.environment import collect_environment
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    append_jsonl,
    experiment_lock,
    file_hash,
    read_json,
    read_jsonl,
    read_run,
    write_json,
)


class TestAccessError(ExperimentError):
    __test__ = False  # Not a pytest test case; named for the Test split it protects.

    def __init__(self, message):
        super().__init__("TEST_ACCESS_DENIED", message, ExitCode.ARTIFACT)


class ProtocolError(ExperimentError):
    def __init__(self, message, exit_code=ExitCode.ARTIFACT):
        super().__init__("INCOMPLETE_PROTOCOL", message, exit_code)


class InvalidProtocolError(ExperimentError):
    def __init__(self, message):
        super().__init__("INVALID_PROTOCOL", message, ExitCode.ARTIFACT)


def _new_protocol_id():
    return f"protocol-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S%fZ')}-{uuid4().hex}"


def _timestamp():
    instant = datetime.now(UTC)
    return instant.isoformat(), int(instant.timestamp() * 1000)


BENCHMARK_PROTOCOL_KEYS = (
    "batch_size",
    "warmup_batches",
    "benchmark_passes",
    "precision",
    "latency_scope",
    "quantile_min_batches",
)


def read_frozen_protocol(root):
    return _read_sealed(Path(root) / "frozen-protocol.json", "protocol_hash")


def _selected_runs(experiment, root, *, states=("selected",)):
    """Exactly one selected run per planned (model, seed); ambiguity is refused, not guessed."""
    by_pair = {}
    for run_id in experiment["run_ids"]:
        record = read_run(root / run_id)
        if record["state"] not in states:
            continue
        pair = (record["model"], record["seed"])
        by_pair.setdefault(pair, []).append(record)
    selected, missing = {}, []
    for model in experiment["models"]:
        for seed in experiment["seeds"]:
            candidates = by_pair.get((model, seed), [])
            if len(candidates) == 0:
                missing.append(f"{model}:{seed}")
                continue
            if len(candidates) > 1:
                raise ProtocolError(
                    f"Ambiguous selected runs for model={model} seed={seed}: "
                    "multiple independent attempts exist"
                )
            selected[(model, seed)] = candidates[0]
    if missing:
        # Every planned (model, seed) pair is required: with five seeds (feature 005) a
        # protocol frozen on a subset would silently change the pre-registered grid.
        raise ProtocolError(
            "No selected run for the planned pairs " + ", ".join(missing) + "; the protocol "
            f"needs all {len(experiment['seeds'])} seeds of the profile"
        )
    return selected


def freeze_experiment(root):
    """Idempotent: repeating this call on an already-frozen experiment changes nothing."""
    root = Path(root)
    with experiment_lock(root):
        experiment = _read_sealed(root / "experiment.json", "record_hash")
        if experiment["state"] != "draft":
            if not (root / "frozen-protocol.json").is_file():
                raise ProtocolError("Experiment state disagrees with the missing frozen protocol")
            return read_frozen_protocol(root)
        selected = _selected_runs(experiment, root)
        records = list(selected.values())
        fingerprints = {record["comparison_fingerprint"] for record in records}
        preparation_hashes = {record["preparation_hash"] for record in records}
        feature_sets = {tuple(record["feature_names"]) for record in records}
        sequence_hash_sets = {
            (info["train"], info["validation"]) for info in (r["sequence_hashes"] for r in records)
        }
        if (
            len(fingerprints) != 1
            or len(preparation_hashes) != 1
            or len(feature_sets) != 1
            or len(sequence_hash_sets) != 1
        ):
            raise ProtocolError("Selected runs do not share identical scientific controls")
        config = records[0]["effective_configuration"]
        sequence = sequence_options(config["sequence"])
        if sequence["key"] == "source_host":
            raise InvalidProtocolError(
                "sequence.key = source_host is an identity-shortcut ablation: Validation only; "
                "it is never frozen, evaluated or compared on Test"
            )
        current_environment = collect_environment(
            device=config["runtime"]["device"], tracking_mode=config["tracking"]["mode"]
        )
        for record in records:
            if (
                record["environment"]["code_hash"] != current_environment["code_hash"]
                or record["environment"]["lock_hash"] != current_environment["lock_hash"]
            ):
                raise ProtocolError(
                    f"Run {record['run_id']} was trained under different code/lock than "
                    "the code freezing this protocol; retrain under one matching commit"
                )
        preparation_ref = records[0]["preparation_ref"]
        test_recipe_path = Path(preparation_ref) / "test/recipe.json"
        checkpoints = {}
        for (model, seed), record in selected.items():
            summary = record.get("selection_summary")
            if not isinstance(summary, dict) or summary.get("best_epoch") is None:
                raise ProtocolError(f"Run {record['run_id']} has no recorded selection summary")
            # The Validation-chosen operating point is fixed here, before Test is opened.
            checkpoints[f"{model}:{seed}"] = {
                "run_id": record["run_id"],
                "model": model,
                "seed": seed,
                "checkpoint_path": record["best_ref"]["path"],
                "checkpoint_sha256": record["best_ref"]["sha256"],
                "selection_metric": summary["metric"],
                "best_epoch": summary["best_epoch"],
                "best_validation_value": summary["best_value"],
                "validation_threshold": summary["validation_threshold"],
            }
        created_at, timestamp_ms = _timestamp()
        # Feature 004 (FR-312): the construction, the embargo pattern and the loss from
        # incomplete windows are part of what the protocol pins before Test is opened.
        construction = _construction_record(config, preparation_ref, root / records[0]["run_id"])
        protocol = _sealed(
            {
                "schema_version": 1,
                "protocol_id": _new_protocol_id(),
                "experiment_id": experiment["experiment_id"],
                "experiment_kind": experiment["experiment_kind"],
                "configuration_hash": records[0]["configuration_hash"],
                "comparison_fingerprint": records[0]["comparison_fingerprint"],
                "preparation_id": records[0]["preparation_id"],
                "preparation_hash": records[0]["preparation_hash"],
                "preparation_ref": str(preparation_ref),
                "test_recipe_hash": file_hash(test_recipe_path),
                "feature_names": records[0]["feature_names"],
                "sequence_hashes": records[0]["sequence_hashes"],
                "threshold": config["evaluation"]["threshold"],
                "benchmark_protocol": {
                    key: config["evaluation"][key] for key in BENCHMARK_PROTOCOL_KEYS
                },
                "code_hash": current_environment["code_hash"],
                "lock_hash": current_environment["lock_hash"],
                "checkpoints": checkpoints,
                **construction,
                "created_at": created_at,
                "timestamp_ms": timestamp_ms,
            },
            "protocol_hash",
        )
        write_json(root / "frozen-protocol.json", protocol)
        experiment.pop("record_hash")
        experiment["state"] = "frozen"
        write_json(root / "experiment.json", _sealed(experiment, "record_hash"), overwrite=True)
        return protocol


def _construction_record(config, preparation_ref, run_root):
    """`sequence`, `split` (with embargo discards) and `coverage` of the selected runs."""
    sequence = {
        **sequence_options(config["sequence"]),
        **{name: config["sequence"][name] for name in ("length", "stride", "train_stride")},
    }
    split_section = config["split"]
    embargo = None
    split_manifest_path = Path(preparation_ref) / "split.json"
    if split_manifest_path.is_file():
        manifest = read_json(split_manifest_path)
        if manifest.get("embargo") is not None:
            embargo = {
                "gap_segments": manifest["embargo"]["gap_segments"],
                "gap_flows": manifest["embargo"]["gap_flows"],
            }
    split = {
        "strategy": split_section["strategy"],
        "pattern": split_section.get("pattern"),
        "segment_seconds": split_section.get("segment_seconds"),
        "fractions": split_section.get("fractions"),
        "embargo": embargo,
    }
    coverage = {}
    for name in ("train", "validation"):
        index = read_json(Path(run_root) / f"sequence-{name}.json")
        coverage[name] = index.get("coverage")
    # Feature 005 (FR-408): the label map, the Attempted policy, the inventory identity and
    # the rank unit are pinned with the protocol; null for preparations that predate them.
    prepared_path = Path(preparation_ref) / "prepared.json"
    prepared = read_json(prepared_path) if prepared_path.is_file() else {}
    provenance = {
        "inventory_hash": prepared.get("inventory_hash"),
        "label_map_hash": prepared.get("label_map_hash"),
        "attempted_policy": prepared.get("attempted_policy"),
        "rank_unit_seconds": prepared.get("rank_unit_seconds", 1 if prepared else None),
    }
    return {"sequence": sequence, "split": split, "coverage": coverage, **provenance}


def open_test_access(root, *, evaluation_id):
    """Append the access-intent event and, on first opening, move frozen -> test_opened.

    Must be called, and must succeed, strictly before any Test byte is read. A failure here
    (I/O error, wrong access state) leaves Test unread.
    """
    root = Path(root)
    with experiment_lock(root):
        experiment = _read_sealed(root / "experiment.json", "record_hash")
        if experiment["state"] == "draft":
            raise TestAccessError("Test access requires a frozen protocol; this one is a draft")
        if experiment["state"] not in ("frozen", "test_opened", "evaluated"):
            raise TestAccessError(f"Unknown protocol access state: {experiment['state']!r}")
        prior_test_access = experiment["state"] in ("test_opened", "evaluated")
        log_path = root / "test-access.jsonl"
        sequence = len(read_jsonl(log_path)) if log_path.exists() else 0
        append_jsonl(
            log_path,
            {
                "schema_version": 1,
                "sequence": sequence,
                "timestamp_ms": _timestamp()[1],
                "evaluation_id": evaluation_id,
                "event": "access_intent",
                "prior_test_access": prior_test_access,
            },
        )
        if experiment["state"] == "frozen":
            experiment.pop("record_hash")
            experiment["state"] = "test_opened"
            write_json(root / "experiment.json", _sealed(experiment, "record_hash"), overwrite=True)
        return {"prior_test_access": prior_test_access}


def require_test_opened(root, *, purpose):
    """Read-only gate for non-evaluation Test access (e.g. inspection).

    Unlike `open_test_access`, this never opens Test on its own -- Test must already have
    been opened by a real `evaluate` invocation -- and it never changes the access state.
    It still appends an informational, append-only log entry for audit purposes.
    """
    root = Path(root)
    with experiment_lock(root):
        experiment = _read_sealed(root / "experiment.json", "record_hash")
        if experiment["state"] not in ("test_opened", "evaluated"):
            raise TestAccessError(
                "Test has not yet been opened by an authorized evaluation for this protocol"
            )
        log_path = root / "test-access.jsonl"
        sequence = len(read_jsonl(log_path)) if log_path.exists() else 0
        event = {
            "schema_version": 1,
            "sequence": sequence,
            "timestamp_ms": _timestamp()[1],
            "evaluation_id": None,
            "event": "inspection_access",
            "purpose": purpose,
        }
        append_jsonl(log_path, event)
        return {"state": experiment["state"], "event": event}


def close_test_access(root, *, evaluation_id, outcomes):
    """Log each run's outcome; promote to `evaluated` only if this invocation fully succeeded.

    A failure never erases a previously successful `evaluated` state, and never regresses it.
    `outcomes`: iterable of {"run_id", "model", "seed", "success", "reason"}.
    """
    root = Path(root)
    with experiment_lock(root):
        experiment = _read_sealed(root / "experiment.json", "record_hash")
        log_path = root / "test-access.jsonl"
        sequence = len(read_jsonl(log_path)) if log_path.exists() else 0
        outcomes = list(outcomes)
        for offset, outcome in enumerate(outcomes):
            append_jsonl(
                log_path,
                {
                    "schema_version": 1,
                    "sequence": sequence + offset,
                    "timestamp_ms": _timestamp()[1],
                    "evaluation_id": evaluation_id,
                    "event": "access_outcome",
                    "run_id": outcome["run_id"],
                    "model": outcome["model"],
                    "seed": outcome["seed"],
                    "success": outcome["success"],
                    "reason": outcome.get("reason"),
                },
            )
        protocol = read_frozen_protocol(root)
        fully_valid = bool(outcomes) and all(o["success"] for o in outcomes)
        covers_all_pairs = {(o["model"], o["seed"]) for o in outcomes} == {
            (entry["model"], entry["seed"]) for entry in protocol["checkpoints"].values()
        }
        if experiment["state"] == "test_opened" and fully_valid and covers_all_pairs:
            experiment.pop("record_hash")
            experiment["state"] = "evaluated"
            write_json(root / "experiment.json", _sealed(experiment, "record_hash"), overwrite=True)
        return {"state": read_json(root / "experiment.json")["state"]}
