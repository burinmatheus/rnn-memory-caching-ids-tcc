"""Shared Train/Validation-only loop. No Test loader is accepted or constructed."""

import math
import sys
import time
from dataclasses import asdict, dataclass
from itertools import islice
from pathlib import Path

import numpy as np
import torch

from ids_experiment.config import ExperimentConfig, load_tracking_profile, sequence_options
from ids_experiment.data.sequences import TrainingInputs
from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.evaluation.metrics import BinaryCounts, from_logits, ranking_metrics
from ids_experiment.experiments.environment import (
    capture_rng_state,
    resolve_device,
    restore_rng_state,
    seed_everything,
)
from ids_experiment.experiments.records import (
    append_jsonl,
    create_run,
    experiment_lock,
    read_json,
    read_run,
    record_epoch,
    transition_run,
)
from ids_experiment.models.factory import build_model
from ids_experiment.training.checkpoint import (
    CheckpointError,
    checkpoint_hashes,
    load_checkpoint,
    save_checkpoint,
)


class TrainingError(ExperimentError):
    def __init__(self, message, exit_code=ExitCode.EXECUTION):
        super().__init__("TRAINING_ERROR", message, exit_code)


SELECTION_METRICS = ("f1", "pr_auc")


@dataclass
class Selection:
    """Validation-only model selection: strict improvement of one declared metric.

    `metric` is fixed before training (configuration.training.selection.metric). The
    threshold that maximizes Validation F1 at the selected epoch is kept beside the score
    so that a later evaluation can apply a Validation-chosen operating point without ever
    consulting Test.
    """

    patience: int
    enabled: bool
    metric: str = "f1"
    best_epoch: int | None = None
    best_value: float | None = None
    best_threshold: float | None = None
    epochs_without_improvement: int = 0

    def __post_init__(self):
        if self.metric not in SELECTION_METRICS:
            raise TrainingError(f"Unsupported selection metric: {self.metric!r}")

    def update(self, epoch, value, threshold=None):
        if type(value) not in (float, int) or not math.isfinite(value) or not 0 <= value <= 1:
            raise TrainingError(f"Validation {self.metric} must be defined before model selection")
        if threshold is not None and (
            type(threshold) not in (float, int)
            or not math.isfinite(threshold)
            or not 0 <= threshold <= 1
        ):
            raise TrainingError("A selected threshold must be a probability in [0, 1]")
        improved = self.best_value is None or value > self.best_value
        if improved:
            self.best_epoch, self.best_value, self.best_threshold = epoch, value, threshold
            self.epochs_without_improvement = 0
        else:
            self.epochs_without_improvement += 1
        return improved

    @property
    def should_stop(self):
        return self.enabled and self.epochs_without_improvement >= self.patience

    def summary(self):
        return {
            "metric": self.metric,
            "best_epoch": self.best_epoch,
            "best_value": self.best_value,
            "validation_threshold": self.best_threshold,
        }


def class_weight(train, validation):
    counts = train.target_counts()
    for name, support in (("Train", counts), ("Validation", validation.target_counts())):
        if any(
            type(support[key]) is not int or support[key] <= 0 for key in ("negative", "positive")
        ):
            raise TrainingError(f"{name} requires both classes among window targets", ExitCode.DATA)
    return counts["negative"] / counts["positive"]


def synchronize(device):
    if torch.device(device).type == "cuda":
        torch.cuda.synchronize(device)
    elif torch.device(device).type == "mps":
        torch.mps.synchronize()


def run_epoch(
    model, loader, criterion, *, device, optimizer=None, gradient_clip_norm=None, max_batches=None
):
    """Return sample-weighted loss and global counts, with no persistence/tracking calls."""
    if getattr(criterion, "reduction", None) != "mean":
        raise TrainingError("Loss must use a mean reduction for sample-weighted accumulation")
    training = optimizer is not None
    model.train(training)
    counts, loss_sum, batches, largest_gradient = BinaryCounts(), 0.0, 0, None
    # Threshold-free scores need every logit of the pass; only evaluation passes keep them.
    kept_logits, kept_targets = ([], []) if not training else (None, None)
    synchronize(device)
    started = time.perf_counter()
    iterable = loader if max_batches is None else islice(loader, max_batches)
    with torch.enable_grad() if training else torch.inference_mode():
        for features, targets in iterable:
            features, targets = features.to(device), targets.to(device)
            if targets.ndim != 1 or targets.dtype != torch.float32:
                raise TrainingError("Training targets must be float32 [B]")
            if not torch.all((targets == 0) | (targets == 1)):
                raise TrainingError("Training targets must be binary before any weight update")
            if training:
                optimizer.zero_grad(set_to_none=True)
            logits = model(features)
            if logits.shape != targets.shape or not torch.isfinite(logits).all():
                raise TrainingError("Model must produce finite logits [B]")
            loss = criterion(logits, targets)
            if not torch.isfinite(loss):
                raise TrainingError("Nonfinite loss; no scientific result can be selected")
            if training:
                loss.backward()
                if gradient_clip_norm is not None:
                    norm = torch.nn.utils.clip_grad_norm_(
                        model.parameters(), gradient_clip_norm, error_if_nonfinite=True
                    )
                    largest_gradient = max(largest_gradient or 0.0, float(norm))
                elif any(
                    p.grad is not None and not torch.isfinite(p.grad).all()
                    for p in model.parameters()
                ):
                    raise TrainingError("Nonfinite gradients")
                optimizer.step()
            counts += from_logits(logits, targets, threshold=0.5)
            if kept_logits is not None:
                kept_logits.append(logits.detach().cpu().numpy().astype(np.float64))
                kept_targets.append(targets.detach().cpu().numpy().astype(np.int8))
            loss_sum += float(loss.detach()) * len(targets)
            batches += 1
    synchronize(device)
    elapsed = time.perf_counter() - started
    result = counts.metrics()
    if result["num_sequences"] == 0:
        raise TrainingError("An epoch cannot contain zero sequences", ExitCode.DATA)
    ranking = (
        ranking_metrics(np.concatenate(kept_logits), np.concatenate(kept_targets))
        if kept_logits is not None
        else {
            "pr_auc": None,
            "roc_auc": None,
            "f1_optimal_threshold": None,
            "f1_at_optimal_threshold": None,
            "unavailable_reasons": dict.fromkeys(
                ("pr_auc", "roc_auc", "f1_optimal_threshold", "f1_at_optimal_threshold"),
                "not_computed_during_training",
            ),
        }
    )
    return {
        **result,
        "pr_auc": ranking["pr_auc"],
        "roc_auc": ranking["roc_auc"],
        "f1_optimal_threshold": ranking["f1_optimal_threshold"],
        "f1_at_optimal_threshold": ranking["f1_at_optimal_threshold"],
        "unavailable_reasons": {**result["unavailable_reasons"], **ranking["unavailable_reasons"]},
        "loss": loss_sum / result["num_sequences"],
        "num_batches": batches,
        "scientific_seconds": elapsed,
        "max_gradient_norm_before_clip": largest_gradient,
        "batch_limit": max_batches,
    }


def publish_records(run_root, profile):
    """Only project already-persisted scientific records; a failed projection is recoverable."""
    from ids_experiment.experiments.tracking import sync_tracking, tracking_status
    from ids_experiment.experiments.tracking_records import TrackingConflict, rebuild_events

    started = time.perf_counter()
    try:
        record = read_run(run_root)
        rebuild_events(run_root.parent)
        result = (
            sync_tracking(run_root.parent, profile)
            if record["tracking_mode"] == "online"
            else tracking_status(run_root.parent)
        )
    except TrackingConflict:
        result = {"status": "conflict", "reason": "tracking_record_conflict"}
    except (OSError, ValueError, ExperimentError):
        result = {"status": "pending", "reason": "tracking_publication_failed"}
    try:
        append_jsonl(
            run_root.parent / "tracking/publication-attempts.jsonl",
            {
                "run_id": run_root.name,
                "timestamp_ms": int(time.time() * 1000),
                "tracking_seconds": time.perf_counter() - started,
                "status": result["status"],
                "reason": result.get("reason"),
            },
        )
    except (OSError, ValueError):
        result = {"status": "pending", "reason": "tracking_attempt_log_unavailable"}
    return result


def _payload(
    record,
    model,
    optimizer,
    selection,
    epoch,
    global_step,
    history,
    weight,
    best_ref,
    rng_state,
    sampler_state,
):
    return {
        "schema_version": 1,
        "model_name": record["model"],
        "architecture_version": model.architecture_version,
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
        "rng_state": rng_state,
        "sampler_state": sampler_state,
    }


def train_run(root, *, resume=None):
    """Run a fresh attempt, or continue one from a checkpoint of an interrupted/failed parent.

    `resume`, when given, is `{"checkpoint": <loaded .pt payload>, "best_ref": ..., "last_ref": ...}`
    for the interrupted/failed parent attempt this run's record already declares as its lineage.
    """
    root = Path(root)
    with experiment_lock(root):
        record = read_run(root)
        if record["state"] != "created":
            raise TrainingError("Only a new attempt can start training", ExitCode.ARTIFACT)
        if (resume is not None) != (record["parent_run_id"] is not None):
            raise TrainingError("Resume state must match the run's declared lineage")
        config = record["effective_configuration"]
        # Static transport validation precedes model/data work, even in deferred mode.
        profile = load_tracking_profile(config["tracking"]["profile"])
        best_ref = resume["best_ref"] if resume else None
        last_ref = resume["last_ref"] if resume else None
        current_epoch = resume["checkpoint"]["completed_epoch"] if resume else 0
        try:
            # `key`/`history` (feature 004) come from the effective configuration; the
            # class weight still counts only the labels of Train *targets* (MR-302/304).
            inputs = TrainingInputs.load(
                record["preparation_ref"],
                length=config["sequence"]["length"],
                stride=config["sequence"]["stride"],
                train_stride=config["sequence"]["train_stride"],
                **sequence_options(config["sequence"]),
            )
            weight = class_weight(inputs.train, inputs.validation)
            device = config["runtime"]["device"]
            sampler = seed_everything(
                record["seed"], device=device, cpu_threads=config["reproducibility"]["cpu_threads"]
            )
            # After seeding: placing rows on a CUDA device initializes CUDA, which must follow
            # the deterministic cuBLAS setting. Same rows wherever they live (R-09, 004).
            placement = inputs.place_context(
                config["runtime"].get("context_placement", "mmap"), device=device
            )
            built = build_model(config, input_size=len(record["feature_names"]))
            model = built.model.to(device)
            training = config["training"]
            optimizer = torch.optim.AdamW(
                model.parameters(),
                lr=training["learning_rate"],
                weight_decay=training["weight_decay"],
                betas=tuple(training["betas"]),
                eps=training["eps"],
            )
            criterion = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(weight, device=device))
            selection = Selection(
                training["early_stopping"]["patience"],
                training["early_stopping"]["enabled"],
                metric=training["selection"]["metric"],
            )
            if resume is not None and current_epoch >= training["max_epochs"]:
                raise TrainingError(
                    "Resume cannot renew a budget already completed by the parent attempt",
                    ExitCode.ARTIFACT,
                )
            global_step = 0
            if resume is not None:
                checkpoint = resume["checkpoint"]
                if checkpoint["hashes"] != checkpoint_hashes(record):
                    raise CheckpointError("Checkpoint controls differ from this run's lineage")
                model.load_state_dict(checkpoint["model_state_dict"])
                optimizer.load_state_dict(checkpoint["optimizer_state_dict"])
                # Restored after model/optimizer construction: their own seeded/RNG-free
                # setup must not disturb the exact mid-training state being continued.
                restore_rng_state(checkpoint["rng_state"], device)
                sampler = torch.Generator(device="cpu")
                sampler.set_state(checkpoint["sampler_state"])
                saved_selection = checkpoint["selection"]
                if saved_selection["metric"] != selection.metric:
                    raise CheckpointError("Checkpoint selection metric differs from this run")
                selection.best_epoch = saved_selection["best_epoch"]
                selection.best_value = saved_selection["best_value"]
                selection.best_threshold = saved_selection["best_threshold"]
                selection.epochs_without_improvement = saved_selection["epochs_without_improvement"]
                global_step = checkpoint["global_step"]
            # Validation scores a fixed model with the evaluation batch, as `evaluate` scores
            # Test: equal to the training batch in every profile before CSE-CIC-IDS2018.
            train_loader, validation_loader = inputs.loaders(
                batch_size=training["batch_size"],
                generator=sampler,
                validation_batch_size=config["evaluation"]["batch_size"],
            )
            directory = Path(config["runtime"]["checkpoints_root"]) / record["run_id"]
            directory.mkdir(parents=True, exist_ok=False)
            lineage_updates = {"best_ref": best_ref, "last_ref": last_ref} if resume else {}
            record = transition_run(
                root,
                "training",
                updates={"initialization_hash": built.initialization_hash, **lineage_updates},
                details={
                    "parameter_count": built.parameter_count,
                    "class_weight": weight,
                    "common_initialization_seed": built.common_seed,
                    "gate_initialization_seed": built.gate_seed,
                    "common_backbone_hash": built.common_backbone_hash,
                    "resumed_from_epoch": current_epoch if resume else None,
                    "context_placement": placement,
                },
            )
            publish_records(root, profile)
            history = list(resume["checkpoint"]["history"]) if resume else []
            start_epoch = current_epoch + 1
            for current_epoch in range(start_epoch, training["max_epochs"] + 1):
                trained = run_epoch(
                    model,
                    train_loader,
                    criterion,
                    device=device,
                    optimizer=optimizer,
                    gradient_clip_norm=training["gradient_clip_norm"],
                    max_batches=config["development_limits"]["max_train_batches"],
                )
                validated = run_epoch(
                    model,
                    validation_loader,
                    criterion,
                    device=device,
                    max_batches=config["development_limits"]["max_eval_batches"],
                )
                improved = selection.update(
                    current_epoch,
                    validated[selection.metric],
                    validated["f1_optimal_threshold"],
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
                    # A best payload identifies its selection, not its own byte hash.
                    best_ref = save_checkpoint(
                        directory, {**payload, "best_ref": None}, kind="best"
                    )
                last_ref = save_checkpoint(
                    directory, {**payload, "best_ref": best_ref}, kind="last"
                )
                record_epoch(root, entry)
                record = transition_run(
                    root,
                    "training",
                    updates={"best_ref": best_ref, "last_ref": last_ref},
                    details={"completed_epoch": current_epoch},
                )
                publish_records(root, profile)
                print(f"epoch={current_epoch} validation_f1={validated['f1']:.6f}", file=sys.stderr)
                if selection.should_stop:
                    break
            record = transition_run(
                root,
                "selected",
                updates={
                    "best_ref": best_ref,
                    "last_ref": last_ref,
                    "selection_summary": selection.summary(),
                },
                details={
                    "best_epoch": selection.best_epoch,
                    "selection_metric": selection.metric,
                    "best_validation_value": selection.best_value,
                    "validation_threshold": selection.best_threshold,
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
            if current["state"] in ("created", "training"):
                transition_run(
                    root,
                    "failed",
                    updates={"best_ref": best_ref, "last_ref": last_ref},
                    details={"reason": type(exc).__name__, "in_progress_epoch": current_epoch},
                )
            publish_records(root, profile)
            if isinstance(exc, ExperimentError):
                raise
            raise TrainingError("Training failed; inspect the persisted attempt state") from exc
        tracking = publish_records(root, profile)
        return {
            "status": record["state"],
            "scientific_status": record["state"],
            "tracking_status": tracking["status"],
            "tracking_reason": tracking.get("reason"),
            "experiment_id": record["experiment_id"],
            "run_id": record["run_id"],
            "run_ref": str(root),
            "best_ref": best_ref,
            "last_ref": last_ref,
        }


def resume_run(checkpoint_path, run_id, *, device=None):
    """Create an exclusive new attempt with parent lineage and continue it from checkpoint.

    Reads the original configuration/data/model/seed from the interrupted parent attempt;
    none of these, nor max_epochs or the selection criterion, can be supplied or changed here.
    """
    checkpoint = load_checkpoint(checkpoint_path)
    if checkpoint.get("schema_version") != 1 or checkpoint.get("kind") != "last":
        raise CheckpointError("Resume requires the last checkpoint of an interrupted attempt")
    results_root = Path(checkpoint["configuration"]["runtime"]["results_root"])
    parent_root = results_root / checkpoint["experiment_id"] / checkpoint["run_id"]
    parent_record = read_run(parent_root)
    if parent_record["state"] not in ("interrupted", "failed"):
        raise TrainingError(
            "Resume requires an interrupted or failed parent attempt", ExitCode.ARTIFACT
        )
    if checkpoint["hashes"] != checkpoint_hashes(parent_record):
        raise CheckpointError("Checkpoint controls differ from the parent attempt's record")
    resolved_device = (
        resolve_device(device) if device is not None else parent_record["environment"]["device"]
    )
    config = ExperimentConfig.from_dict(read_json(parent_root / "experiment-config.json"))
    root = create_run(
        config=config,
        prepared=parent_record["preparation_ref"],
        experiment_id=parent_record["experiment_id"],
        model=parent_record["model"],
        seed=parent_record["seed"],
        device=resolved_device,
        run_id=run_id,
        parent_run_id=parent_record["run_id"],
    )
    resume = {
        "checkpoint": checkpoint,
        "best_ref": parent_record["best_ref"],
        "last_ref": parent_record["last_ref"],
    }
    return train_run(root, resume=resume)
