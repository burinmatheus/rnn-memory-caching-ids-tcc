"""Run and experiment records of the probe, compatible with the feature 005 state machine.

`read_run`, `transition_run`, `record_epoch` and `checkpoint_hashes` (imported unchanged)
read these records; the fields they need are the ones `ids_experiment.experiments.records.
create_run` writes, with the probe identity in place of the sequence indexes.
"""

from datetime import UTC, datetime
from pathlib import Path

from ids_experiment.experiments.environment import (
    collect_environment,
    resolve_device,
    seed_everything,
)
from ids_experiment.experiments.records import (
    RecordError,
    _identifier,
    _read_sealed,
    _sealed,
    append_jsonl,
    experiment_lock,
    file_hash,
    hash_json,
    read_run,
    write_json,
)
from ids_probe_experiment.config import comparison_configuration


def _timestamp():
    instant = datetime.now(UTC)
    return instant.isoformat(), int(instant.timestamp() * 1000)


def scientific_controls(data, identity, environment):
    return {
        "configuration": comparison_configuration(data),
        "preparation_hash": identity["preparation"]["preparation_hash"],
        "feature_names": identity["feature_names"],
        "probe_identity": identity["record_hash"],
        "code_hash": environment["code_hash"],
        "lock_hash": environment["lock_hash"],
    }


def create_run(
    config,
    identity,
    *,
    experiment_id,
    model,
    seed,
    device,
    prepared=None,
    run_id=None,
    parent_run_id=None,
):
    data = config.to_dict()
    _identifier(experiment_id)
    run_id = _identifier(run_id or f"{experiment_id}-{model}-{seed}")
    if parent_run_id is not None:
        _identifier(parent_run_id)
    device = resolve_device(device)
    effective = config.effective(model=model, seed=seed, device=device)
    seed_everything(seed, device=device, cpu_threads=data["reproducibility"]["cpu_threads"])
    environment = collect_environment(device=device, tracking_mode="disabled")
    scientific = scientific_controls(data, identity, environment)
    fingerprint = hash_json(scientific)
    configuration_hash = hash_json(data)
    root = Path(data["runtime"]["results_root"]) / experiment_id
    with experiment_lock(root):
        experiment_path = root / "experiment.json"
        if experiment_path.exists():
            experiment = _read_sealed(experiment_path, "record_hash")
            if (
                experiment["configuration_hash"] != configuration_hash
                or experiment["comparison_fingerprint"] != fingerprint
            ):
                raise RecordError(
                    "Existing experiment has different configuration or scientific controls"
                )
            if experiment["state"] != "draft":
                raise RecordError("Training cannot extend a frozen or opened experiment")
        else:
            created_at, timestamp_ms = _timestamp()
            experiment = _sealed(
                {
                    "schema_version": 1,
                    "experiment_id": experiment_id,
                    "experiment_kind": data["experiment_kind"],
                    "configuration_hash": configuration_hash,
                    "configuration": data,
                    "models": data["models"],
                    "seeds": data["reproducibility"]["seeds"],
                    "length": data["probe"]["length"],
                    "probe_identity_hash": identity["record_hash"],
                    "preparation_id": identity["preparation"]["preparation_id"],
                    "preparation_hash": identity["preparation"]["preparation_hash"],
                    "comparison_fingerprint": fingerprint,
                    "scientific_controls": scientific,
                    "created_at": created_at,
                    "timestamp_ms": timestamp_ms,
                    "state": "draft",
                    "run_ids": [],
                },
                "record_hash",
            )
            write_json(experiment_path, experiment)
        parent = None
        if parent_run_id is not None:
            parent = read_run(root / parent_run_id)
            if parent["state"] not in ("interrupted", "failed") or (
                parent["model"] != model or parent["seed"] != seed
            ):
                raise RecordError("Resume requires the same interrupted logical model/seed")
        run_root = root / run_id
        run_root.mkdir(exist_ok=False)
        created_at, timestamp_ms = _timestamp()
        write_json(run_root / "config.json", effective)
        write_json(run_root / "experiment-config.json", data)
        write_json(run_root / "environment.json", environment)
        write_json(run_root / "features.json", identity["feature_names"])
        write_json(run_root / "probe-identity.json", identity)
        artifacts = {
            path.name: file_hash(path) for path in sorted(run_root.iterdir()) if path.is_file()
        }
        record = _sealed(
            {
                "schema_version": 1,
                "experiment_id": experiment_id,
                "run_id": run_id,
                "logical_run_id": parent["logical_run_id"] if parent else run_id,
                "parent_run_id": parent_run_id,
                "experiment_kind": data["experiment_kind"],
                "model": model,
                "seed": seed,
                "sampler_seed": seed,
                "state": "created",
                "created_at": created_at,
                "timestamp_ms": timestamp_ms,
                "updated_at": created_at,
                "configuration_hash": configuration_hash,
                "effective_configuration": effective,
                "comparison_fingerprint": fingerprint,
                "preparation_ref": None if prepared is None else str(prepared),
                "preparation_id": identity["preparation"]["preparation_id"],
                "preparation_hash": identity["preparation"]["preparation_hash"],
                "feature_names": identity["feature_names"],
                "probe_identity_hash": identity["record_hash"],
                "sequence_hashes": {"probe": identity["record_hash"]},
                "environment": environment,
                "initialization_hash": None,
                "artifacts": artifacts,
                "history_ref": "history.jsonl",
                "best_ref": None,
                "last_ref": None,
                "selection_summary": None,
                "tracking_mode": "disabled",
            },
            "record_hash",
        )
        write_json(run_root / "run.json", record)
        append_jsonl(
            run_root / "states.jsonl",
            {
                "schema_version": 1,
                "sequence": 0,
                "state": "created",
                "timestamp_ms": timestamp_ms,
                "details": {},
            },
        )
        experiment.pop("record_hash")
        experiment["run_ids"].append(run_id)
        write_json(experiment_path, _sealed(experiment, "record_hash"), overwrite=True)
    return run_root


def latest_attempt(root, logical_run_id):
    """The newest attempt of a logical run: `<id>` or `<id>-r<n>` with the largest n."""
    root = Path(root)
    if not root.is_dir():
        return None
    attempts = [
        path.name
        for path in root.iterdir()
        if path.is_dir()
        and (path.name == logical_run_id or path.name.startswith(f"{logical_run_id}-r"))
        and (path / "run.json").is_file()
    ]
    return max(attempts, key=lambda name: (len(name), name)) if attempts else None
