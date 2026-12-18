"""Fixed-budget training of the four probe models (research.md R-07, R-08).

The epoch step is the imported `run_epoch` of feature 005, so the optimization step, the
gradient clipping and the metrics are exactly those of the real-data grids; this module only
adds the outer loop over the probe batches, the selection without early stopping, the
learning criterion and the per-experiment process that loads the probe once.
"""

import sys
import time
from dataclasses import asdict
from pathlib import Path

import torch

from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.environment import (
    capture_rng_state,
    resolve_device,
    restore_rng_state,
    seed_everything,
)
from ids_experiment.experiments.records import (
    read_jsonl,
    read_run,
    record_epoch,
    transition_run,
)
from ids_experiment.training.checkpoint import (
    CheckpointError,
    checkpoint_hashes,
    load_checkpoint,
    save_checkpoint,
)
from ids_experiment.training.trainer import Selection, TrainingError, run_epoch
from ids_probe_experiment.config import ConfigurationError, ProbeConfig
from ids_probe_experiment.data.loader import ProbeBatches, ProbeTensors
from ids_probe_experiment.data.probe import load_probe
from ids_probe_experiment.experiments.runs import create_run, latest_attempt
from ids_probe_experiment.models import build

FINISHED = ("selected", "evaluating", "completed")
NUMERIC_MARKERS = ("nonfinite", "non-finite", "finite logits")


def is_numeric_failure(exc):
    """Loss, logits or gradients that are not finite (the `run_epoch` and clip messages)."""
    text = str(exc).lower()
    return isinstance(exc, (TrainingError, RuntimeError)) and any(
        marker in text for marker in NUMERIC_MARKERS
    )


def learned_epoch(history, threshold):
    """First epoch whose Validation PR-AUC exceeds the learning threshold, else None."""
    for entry in history:
        value = entry["validation"].get("pr_auc")
        if value is not None and value > threshold:
            return entry["epoch"]
    return None


def _payload(
    record, model, optimizer, selection, epoch, global_step, history, weight, best_ref, rng, sampler
):
    return {
        "schema_version": 1,
        "model_name": record["model"],
        "architecture_version": getattr(model, "architecture_version", None),
        "model_state_dict": {
            key: value.detach().cpu().clone() for key, value in model.state_dict().items()
        },
        "optimizer_state_dict": optimizer.state_dict(),
        "completed_epoch": epoch,
        "global_step": global_step,
        "budget_max_epochs": record["effective_configuration"]["training"]["max_epochs"],
        "best_epoch": selection.best_epoch,
        "best_validation_value": selection.best_value,
        "selection_metric": selection.metric,
        "validation_threshold": selection.best_threshold,
        "selection": asdict(selection),
        "best_ref": best_ref,
        "configuration": record["effective_configuration"],
        "hashes": checkpoint_hashes(record),
        "seed": record["seed"],
        "environment": record["environment"],
        "history": history,
        "class_weight": weight,
        "run_id": record["run_id"],
        "experiment_id": record["experiment_id"],
        "logical_run_id": record["logical_run_id"],
        "preparation_ref": record["preparation_ref"],
        "rng_state": rng,
        "sampler_state": sampler,
    }


def train_run(root, tensors, *, resume=None):
    """Train one attempt over the placed probe; numeric failures end it as `failed`."""
    root = Path(root)
    record = read_run(root)
    if record["state"] != "created":
        raise TrainingError("Only a new attempt can start training", ExitCode.ARTIFACT)
    if (resume is not None) != (record["parent_run_id"] is not None):
        raise TrainingError("Resume state must match the run's declared lineage")
    config = record["effective_configuration"]
    training = config["training"]
    device = config["runtime"]["device"]
    best_ref = resume["best_ref"] if resume else None
    last_ref = resume["last_ref"] if resume else None
    current_epoch = resume["checkpoint"]["completed_epoch"] if resume else 0
    try:
        sampler = seed_everything(
            record["seed"], device=device, cpu_threads=config["reproducibility"]["cpu_threads"]
        )
        train_loader = ProbeBatches(
            tensors, "train", batch_size=training["batch_size"], generator=sampler
        )
        validation_loader = ProbeBatches(
            tensors, "validation", batch_size=config["evaluation"]["batch_size"]
        )
        counts = train_loader.target_counts()
        weight = counts["negative"] / counts["positive"]
        built = build(config, input_size=len(record["feature_names"]))
        model = built.model.to(device)
        optimizer = torch.optim.AdamW(
            model.parameters(),
            lr=training["learning_rate"],
            weight_decay=training["weight_decay"],
            betas=tuple(training["betas"]),
            eps=training["eps"],
        )
        criterion = torch.nn.BCEWithLogitsLoss(
            pos_weight=torch.tensor(weight, dtype=torch.float32, device=device)
        )
        selection = Selection(0, False, metric=training["selection"]["metric"])
        global_step = 0
        if resume is not None:
            checkpoint = resume["checkpoint"]
            if checkpoint["hashes"] != checkpoint_hashes(record):
                raise CheckpointError("Checkpoint controls differ from this run's lineage")
            if current_epoch >= training["max_epochs"]:
                raise TrainingError("The parent attempt already completed the budget")
            model.load_state_dict(checkpoint["model_state_dict"])
            optimizer.load_state_dict(checkpoint["optimizer_state_dict"])
            restore_rng_state(checkpoint["rng_state"], device)
            sampler.set_state(checkpoint["sampler_state"])
            for name in (
                "best_epoch",
                "best_value",
                "best_threshold",
                "epochs_without_improvement",
            ):
                setattr(selection, name, checkpoint["selection"][name])
            global_step = checkpoint["global_step"]
        directory = Path(config["runtime"]["checkpoints_root"]) / record["run_id"]
        directory.mkdir(parents=True, exist_ok=False)
        lineage = {"best_ref": best_ref, "last_ref": last_ref} if resume else {}
        record = transition_run(
            root,
            "training",
            updates={"initialization_hash": built.initialization_hash, **lineage},
            details={
                "parameter_count": built.parameter_count,
                "class_weight": weight,
                "common_initialization_seed": built.common_seed,
                "gate_initialization_seed": built.gate_seed,
                "common_backbone_hash": built.common_backbone_hash,
                "resumed_from_epoch": current_epoch if resume else None,
                "context_placement": tensors.placement,
            },
        )
        history = list(resume["checkpoint"]["history"]) if resume else []
        limit = config["development_limits"]["max_train_batches"]
        first_epoch = current_epoch + 1
        for current_epoch in range(first_epoch, training["max_epochs"] + 1):
            trained = run_epoch(
                model,
                train_loader,
                criterion,
                device=device,
                optimizer=optimizer,
                gradient_clip_norm=training["gradient_clip_norm"],
                max_batches=limit,
            )
            validated = run_epoch(model, validation_loader, criterion, device=device)
            improved = selection.update(
                current_epoch, validated[selection.metric], validated["f1_optimal_threshold"]
            )
            global_step += trained["num_batches"]
            entry = {
                "schema_version": 1,
                "epoch": current_epoch,
                "timestamp_ms": int(time.time() * 1000),
                "train": trained,
                "validation": validated,
                "class_weight": weight,
                "selection": asdict(selection),
            }
            history.append(entry)
            payload = _payload(
                record,
                model,
                optimizer,
                selection,
                current_epoch,
                global_step,
                history,
                weight,
                best_ref,
                capture_rng_state(device),
                sampler.get_state(),
            )
            if improved:
                best_ref = save_checkpoint(directory, {**payload, "best_ref": None}, kind="best")
            last_ref = save_checkpoint(directory, {**payload, "best_ref": best_ref}, kind="last")
            record_epoch(root, entry)
            record = transition_run(
                root,
                "training",
                updates={"best_ref": best_ref, "last_ref": last_ref},
                details={"completed_epoch": current_epoch},
            )
            print(
                f"{record['run_id']} epoch={current_epoch} "
                f"validation_pr_auc={validated['pr_auc']:.6f}",
                file=sys.stderr,
                flush=True,
            )
        threshold = config["learning_criterion"]["threshold"]
        summary = {**selection.summary(), "learned_epoch": learned_epoch(history, threshold)}
        record = transition_run(
            root,
            "selected",
            updates={"best_ref": best_ref, "last_ref": last_ref, "selection_summary": summary},
            details={
                "best_epoch": selection.best_epoch,
                "selection_metric": selection.metric,
                "best_validation_value": selection.best_value,
                "validation_threshold": selection.best_threshold,
                "learned_epoch": summary["learned_epoch"],
            },
        )
    except KeyboardInterrupt:
        record = transition_run(
            root,
            "interrupted",
            updates={"best_ref": best_ref, "last_ref": last_ref},
            details={
                "in_progress_epoch": current_epoch,
                "reason": "work_after_last_checkpoint_not_saved",
            },
        )
    except Exception as exc:
        current = read_run(root)
        numeric = is_numeric_failure(exc)
        if current["state"] in ("created", "training"):
            record = transition_run(
                root,
                "failed",
                updates={"best_ref": best_ref, "last_ref": last_ref},
                details={
                    "reason": "non_finite" if numeric else type(exc).__name__,
                    "message": str(exc)[:200],
                    "in_progress_epoch": current_epoch,
                },
            )
        if not numeric:
            if isinstance(exc, ExperimentError):
                raise
            raise TrainingError("Training failed; inspect the persisted attempt state") from exc
    return {
        "status": record["state"],
        "experiment_id": record["experiment_id"],
        "run_id": record["run_id"],
        "best_ref": best_ref,
        "last_ref": last_ref,
        "selection_summary": record.get("selection_summary"),
    }


def resume_run(parent_root, config, identity, tensors, *, device, prepared=None):
    """Continue an attempt as a child run: from its last checkpoint, or afresh without one.

    A parent left `training` by a lost runtime is first declared `interrupted`. A parent that
    failed numerically is a recorded result and is never resumed.
    """
    parent_root = Path(parent_root)
    parent = read_run(parent_root)
    if parent["state"] == "training":
        parent = transition_run(
            parent_root,
            "interrupted",
            details={"reason": "runtime_lost", "in_progress_epoch": None},
        )
    if (
        parent["state"] not in ("interrupted", "failed")
        or failure_reason(parent_root) == "non_finite"
    ):
        raise TrainingError("Only an interrupted or non-numerically failed attempt can resume")
    attempt = 1
    while (parent_root.parent / f"{parent['logical_run_id']}-r{attempt}").exists():
        attempt += 1
    lineage = parent.get("last_ref") is not None
    child = create_run(
        config,
        identity,
        experiment_id=parent["experiment_id"],
        model=parent["model"],
        seed=parent["seed"],
        device=device,
        prepared=prepared,
        run_id=f"{parent['logical_run_id']}-r{attempt}",
        parent_run_id=parent["run_id"] if lineage else None,
    )
    if not lineage:
        return train_run(child, tensors)
    checkpoint = load_checkpoint(
        parent["last_ref"]["path"], expected_sha256=parent["last_ref"]["sha256"]
    )
    return train_run(
        child,
        tensors,
        resume={
            "checkpoint": checkpoint,
            "best_ref": parent.get("best_ref"),
            "last_ref": parent["last_ref"],
        },
    )


def failure_reason(run_root):
    events = read_jsonl(Path(run_root) / "states.jsonl")
    return events[-1].get("details", {}).get("reason") if events else None


def train_experiment(
    config,
    prepared,
    scratch,
    *,
    experiment_id,
    device,
    models=None,
    seeds=None,
    max_train_batches=None,
):
    """Train every (seed, model) run of one experiment in one process (R-08), idempotently.

    Finished runs and numeric failures are kept; an attempt left `training`, `interrupted` or
    failed for another reason is resumed; one stuck in `created` is abandoned for a new one.
    `max_train_batches` overrides the development limit of a development profile only.
    """
    if max_train_batches is not None:
        data = config.to_dict()
        if data["experiment_kind"] != "development":
            raise ConfigurationError("--max-train-batches requires a development profile")
        data["development_limits"]["max_train_batches"] = max_train_batches
        config = ProbeConfig.from_dict(data)
    data = config.to_dict()
    device = resolve_device(device)
    models = list(models or data["models"])
    seeds = list(seeds or data["reproducibility"]["seeds"])
    if set(models) - set(data["models"]) or set(seeds) - set(data["reproducibility"]["seeds"]):
        raise ConfigurationError("Models and seeds must be those of the profile")
    # Deterministic cuBLAS must be configured before the probe initializes CUDA.
    seed_everything(seeds[0], device=device, cpu_threads=data["reproducibility"]["cpu_threads"])
    arrays = load_probe(config, scratch)
    tensors = ProbeTensors.place(
        arrays, device=device, placement=data["runtime"]["context_placement"]
    )
    root = Path(data["runtime"]["results_root"]) / experiment_id
    outcomes = {}
    for seed in seeds:
        for model in models:
            logical = f"{experiment_id}-{model}-{seed}"
            attempt = latest_attempt(root, logical)
            record = read_run(root / attempt) if attempt else None
            state = None if record is None else record["state"]
            if state in FINISHED or (
                state == "failed" and failure_reason(root / attempt) == "non_finite"
            ):
                outcomes[logical] = state
                continue
            if state in ("training", "interrupted", "failed"):
                result = resume_run(
                    root / attempt,
                    config,
                    arrays.identity,
                    tensors,
                    device=device,
                    prepared=prepared,
                )
            else:
                if state == "created":
                    transition_run(
                        root / attempt, "failed", details={"reason": "abandoned_before_training"}
                    )
                    suffix = 1
                    while (root / f"{logical}-r{suffix}").exists():
                        suffix += 1
                    run_id = f"{logical}-r{suffix}"
                else:
                    run_id = logical
                run_root = create_run(
                    config,
                    arrays.identity,
                    experiment_id=experiment_id,
                    model=model,
                    seed=seed,
                    device=device,
                    prepared=prepared,
                    run_id=run_id,
                )
                result = train_run(run_root, tensors)
            outcomes[logical] = result["status"]
    return {"experiment_id": experiment_id, "placement": tensors.placement, "runs": outcomes}
