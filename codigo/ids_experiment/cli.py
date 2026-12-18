"""Public CLI parsing, structured failures, and isolated command handlers."""

import argparse
import errno
import json
import os
import re
import sys
from dataclasses import dataclass

from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.environment import collect_environment

COMMANDS = (
    "environment",
    "synthetic",
    "audit",
    "prepare",
    "train",
    "resume",
    "interrupt",
    "freeze",
    "evaluate",
    "compare",
    "tracking-status",
    "tracking-sync",
    "inspect",
    "compare-constructions",
    "sequence-report",
    "inventory",
    "acquire",
    "preparation-identity",
    "early-detection",
)
HANDLERS = dict.fromkeys(COMMANDS)


@dataclass(frozen=True)
class CommandResult:
    payload: dict
    exit_code: ExitCode = ExitCode.SUCCESS


class ArgumentError(ExperimentError):
    def __init__(self, message):
        super().__init__("INVALID_ARGUMENTS", message, ExitCode.CONFIGURATION)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ArgumentError(message)


def _identifier(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
        raise argparse.ArgumentTypeError("Identifiers require 1–128 safe ASCII characters")
    return value


def _bool(value):
    try:
        return {"true": True, "false": False}[value.lower()]
    except KeyError:
        raise argparse.ArgumentTypeError("Expected 'true' or 'false'") from None


def _positive_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Expected a positive integer") from None
    if number < 1:
        raise argparse.ArgumentTypeError("Expected a positive integer")
    return number


def _int_list(value):
    try:
        return [int(item) for item in value.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError("Expected a comma-separated list of integers") from None


def build_parser():
    parser = Parser(prog="ids_experiment", description="Reproducible causal GRU experiments")
    commands = parser.add_subparsers(dest="command", required=True)

    def sub(name):
        return commands.add_parser(name)

    def arg(command, name, **options):
        command.add_argument(f"--{name}", **options)

    def experiment(command):
        arg(command, "experiment-id", type=_identifier, required=True)
        arg(command, "results-root", required=True)

    def device(command, **options):
        arg(command, "device", choices=("auto", "cpu", "mps", "cuda"), **options)

    env = sub("environment")
    device(env, default="auto")
    synthetic = sub("synthetic")
    arg(synthetic, "config", required=True)
    audit = sub("audit")
    arg(audit, "config", required=True)
    arg(audit, "report", required=True)
    prepare = sub("prepare")
    arg(prepare, "config", required=True)
    arg(prepare, "output", required=True)
    # A verified report of the same bytes, reused instead of auditing the source twice.
    arg(prepare, "admission", required=False)
    # Persistent storage that outlives the runtime: each finished phase is mirrored there,
    # so a reclaimed VM costs the interrupted phase instead of the whole preparation.
    arg(prepare, "checkpoint-to", required=False)
    # Restore a partial preparation left there by an interrupted run, without writing back.
    arg(prepare, "resume-from", required=False)
    # Processes that read one source file each; a runtime choice that never changes a byte
    # of the preparation (default: one per file, bounded by cores and memory).
    arg(prepare, "workers", type=_positive_int, required=False)
    train = sub("train")
    for name in ("config", "prepared"):
        arg(train, name, required=True)
    arg(train, "experiment-id", type=_identifier, required=True)
    arg(train, "model", choices=("gru", "gru_mc"), required=True)
    arg(train, "seed", type=int, required=True)
    arg(train, "run-id", type=_identifier)
    device(train)
    resume = sub("resume")
    arg(resume, "checkpoint", required=True)
    arg(resume, "run-id", type=_identifier, required=True)
    device(resume)
    interrupt = sub("interrupt")
    experiment(interrupt)
    arg(interrupt, "run-id", type=_identifier, required=True)
    arg(interrupt, "runtime-lost", action="store_true")
    experiment(sub("freeze"))
    evaluate = sub("evaluate")
    experiment(evaluate)
    device(evaluate, required=True)
    compare = sub("compare")
    experiment(compare)
    # Feature 004: `validation` aggregates best-epoch Validation metrics without protocol
    # or Test (the only comparison the identity-shortcut ablation may produce).
    arg(compare, "partition", choices=("test", "validation"), default="test")
    experiment(sub("tracking-status"))
    sync = sub("tracking-sync")
    experiment(sync)
    arg(sync, "tracking-config", required=True)
    arg(sync, "reconcile-after-restart", action="store_true")
    inspect = sub("inspect")
    experiment(inspect)
    arg(inspect, "run-id", type=_identifier, required=True)
    arg(inspect, "split", choices=("validation", "test"), default="validation")
    arg(inspect, "limit", type=int, required=True)
    arg(inspect, "output", required=True)
    # Location only: a run imported from another machine keeps its recorded absolute paths.
    arg(inspect, "checkpoint-path")
    arg(inspect, "preparation-path")
    # Feature 004: read the gate on windows whose target has the requested class.
    arg(inspect, "targets", choices=("any", "attack", "benign"), default="any")
    device(inspect)
    constructions = sub("compare-constructions")
    experiment(constructions)
    arg(constructions, "against", type=_identifier, required=True)
    report = sub("sequence-report")
    for name in ("config", "prepared", "output"):
        arg(report, name, required=True)
    arg(report, "split", choices=("train", "validation", "test"), required=True)
    # Test reports require the experiment whose authorized evaluation already opened Test.
    arg(report, "experiment-id", type=_identifier)
    arg(report, "results-root")
    # Feature 005 -----------------------------------------------------------------------
    inventory = sub("inventory")
    arg(inventory, "dataset", choices=("cicids2017", "cicids2018_improved"), required=True)
    arg(inventory, "root", required=True)
    arg(inventory, "variant")
    arg(inventory, "schema")
    arg(inventory, "archive")
    arg(inventory, "obtained-at", required=True)
    arg(inventory, "acquisition-channel", required=True)
    arg(inventory, "researcher-confirmed", type=_bool, required=True)
    arg(inventory, "capture-day", action="append", default=[])
    arg(inventory, "selection-kind", choices=("full", "subset"), default="full")
    arg(inventory, "output", required=True)
    acquire = sub("acquire")
    arg(acquire, "config", required=True)
    arg(acquire, "destination", required=True)
    arg(acquire, "archive")
    arg(acquire, "persist-to")
    identity = sub("preparation-identity")
    arg(identity, "prepared", required=True)
    identity_target = identity.add_mutually_exclusive_group(required=True)
    identity_target.add_argument("--write")
    identity_target.add_argument("--expect")
    arg(identity, "config")
    early_detection = sub("early-detection")
    experiment(early_detection)
    arg(early_detection, "prepared", required=True)
    arg(early_detection, "partition", choices=("test", "validation"), default="test")
    arg(early_detection, "k", type=_int_list, default=[1, 10, 100])
    return parser


def _environment(args):
    return {"status": "ok", "environment": collect_environment(device=args.device)}


HANDLERS["environment"] = _environment


def _synthetic(args):
    from ids_experiment.config import load_config
    from ids_experiment.data.synthetic import generate

    return generate(load_config(args.config))


def _audit(args):
    from ids_experiment.config import load_config
    from ids_experiment.data.audit import audit
    from ids_experiment.experiments.records import write_json

    result = audit(load_config(args.config))
    write_json(args.report, result)
    code = ExitCode.SUCCESS if result["status"] == "verified" else ExitCode.DATA
    return CommandResult(result, code)


HANDLERS.update({"synthetic": _synthetic, "audit": _audit})


def _prepare(args):
    from ids_experiment.config import load_config
    from ids_experiment.data.preparation import prepare

    return prepare(
        load_config(args.config),
        args.output,
        admission=args.admission,
        checkpoint_to=args.checkpoint_to,
        resume_from=args.resume_from,
        workers=args.workers,
    )


HANDLERS["prepare"] = _prepare


def _graceful_termination():
    """SIGTERM (runtime shutdown, `kill`) becomes the same interruption path as Ctrl-C, so the
    attempt is recorded as `interrupted` with its last checkpoint instead of left `training`."""
    import signal

    def stop(signum, frame):
        raise KeyboardInterrupt

    try:
        signal.signal(signal.SIGTERM, stop)
    except ValueError:
        pass  # not in the main thread; the explicit `interrupt` command remains available


def _train(args):
    _graceful_termination()
    from ids_experiment.config import load_config, load_tracking_profile
    from ids_experiment.experiments.records import create_run
    from ids_experiment.training.trainer import train_run

    config = load_config(args.config)
    data = config.to_dict()
    load_tracking_profile(data["tracking"]["profile"])
    root = create_run(
        config=config,
        prepared=args.prepared,
        experiment_id=args.experiment_id,
        model=args.model,
        seed=args.seed,
        run_id=args.run_id,
        device=args.device or data["runtime"]["device"],
    )
    result = train_run(root)
    return CommandResult(
        result,
        ExitCode.SUCCESS if result["scientific_status"] == "selected" else ExitCode.EXECUTION,
    )


HANDLERS["train"] = _train


def _resume(args):
    from ids_experiment.training.trainer import resume_run

    _graceful_termination()

    result = resume_run(args.checkpoint, args.run_id, device=args.device)
    return CommandResult(
        result,
        ExitCode.SUCCESS if result["scientific_status"] == "selected" else ExitCode.EXECUTION,
    )


HANDLERS["resume"] = _resume


def _interrupt(args):
    """Declare that the process training a run is gone, so the attempt can be resumed.

    Nothing is inferred: without --runtime-lost the command refuses, and only an attempt
    still recorded as `training` can be declared interrupted. Work after the last saved
    epoch is lost by design; the declaration is persisted in the run's state history.
    """
    from pathlib import Path

    from ids_experiment.experiments.records import read_run, transition_run

    root = Path(args.results_root) / args.experiment_id / args.run_id
    if not (root / "run.json").is_file():
        raise ExperimentError("RUN_NOT_FOUND", "No local run record", ExitCode.ARTIFACT)
    if not args.runtime_lost:
        raise ExperimentError(
            "RUNTIME_LOSS_NOT_DECLARED",
            "Pass --runtime-lost only after confirming the training process no longer exists",
            ExitCode.CONFIGURATION,
        )
    record = read_run(root)
    if record["state"] != "training":
        raise ExperimentError(
            "RUN_NOT_INTERRUPTIBLE",
            f"Only a run in state 'training' can be declared lost (found {record['state']!r})",
            ExitCode.ARTIFACT,
        )
    record = transition_run(
        root,
        "interrupted",
        details={
            "reason": "runtime_lost_declared",
            "declared_by": "cli interrupt --runtime-lost",
            "last_completed_epoch": (record.get("last_ref") or {}).get("epoch"),
        },
    )
    return {
        "run_id": args.run_id,
        "experiment_id": args.experiment_id,
        "state": record["state"],
        "reason": "runtime_lost_declared",
        "last_ref": record.get("last_ref"),
        "best_ref": record.get("best_ref"),
    }


HANDLERS["interrupt"] = _interrupt


def _freeze(args):
    from pathlib import Path

    from ids_experiment.experiments.protocol import freeze_experiment

    root = Path(args.results_root) / args.experiment_id
    protocol = freeze_experiment(root)
    return CommandResult(
        {
            "status": "frozen",
            "experiment_id": protocol["experiment_id"],
            "protocol_id": protocol["protocol_id"],
            "protocol_hash": protocol["protocol_hash"],
            "checkpoints": protocol["checkpoints"],
        }
    )


HANDLERS["freeze"] = _freeze


def _evaluate(args):
    from pathlib import Path

    from ids_experiment.evaluation.evaluator import evaluate_experiment

    root = Path(args.results_root) / args.experiment_id
    result = evaluate_experiment(root, device=args.device)
    code = (
        ExitCode.SUCCESS
        if not any(not entry["scientifically_valid"] for entry in result["results"].values())
        else ExitCode.DATA
    )
    return CommandResult(result, code)


HANDLERS["evaluate"] = _evaluate


def _compare(args):
    from pathlib import Path

    from ids_experiment.experiments.compare import compare_experiment, compare_validation

    root = Path(args.results_root) / args.experiment_id
    if args.partition == "validation":
        record = compare_validation(root)
        return CommandResult(
            {
                "status": "compared",
                "partition": "validation",
                "ablation": record["ablation"],
                "label": record["label"],
                "key": record["key"],
                "experiment_id": record["experiment_id"],
                "experiment_kind": record["experiment_kind"],
                "n_seeds": record["n_seeds"],
                "aggregates": record["aggregates"],
                "paired_differences_mc_minus_gru": record["paired_differences_mc_minus_gru"],
                "reference": "validation-comparison.json",
            }
        )
    record = compare_experiment(root)
    return CommandResult(
        {
            "status": "compared",
            "experiment_id": record["experiment_id"],
            "experiment_kind": record["experiment_kind"],
            "comparison_id": record["comparison_id"],
            "evaluation_id": record["evaluation_id"],
            "protocol_id": record["protocol_id"],
            "n_seeds": record["n_seeds"],
            "run_ids": record["run_ids"],
            "cost": record["cost"],
            "aggregates": record["aggregates"],
            "paired_differences_mc_minus_gru": record["paired_differences_mc_minus_gru"],
            "reference": f"comparisons/{record['comparison_id']}/comparison.json",
        }
    )


HANDLERS["compare"] = _compare


def _tracking(args):
    from pathlib import Path

    from ids_experiment.config import load_tracking_profile
    from ids_experiment.experiments.tracking import sync_tracking, tracking_status

    root = Path(args.results_root) / args.experiment_id
    if not (root / "experiment.json").is_file():
        raise ExperimentError(
            "EXPERIMENT_NOT_FOUND", "No local experiment record", ExitCode.ARTIFACT
        )
    if args.command == "tracking-status":
        result = tracking_status(root)
    else:
        profile = load_tracking_profile(args.tracking_config)
        result = sync_tracking(root, profile, reconcile_after_restart=args.reconcile_after_restart)
        result = {**tracking_status(root), **result}
    result["tracking_status"] = result["status"]
    code = {
        "synced": ExitCode.SUCCESS,
        "pending": ExitCode.TRACKING_PENDING,
        "conflict": ExitCode.TRACKING_CONFLICT,
    }[result["status"]]
    if args.command == "tracking-status" and result["status"] != "conflict":
        code = ExitCode.SUCCESS
    return CommandResult(result, code)


HANDLERS.update({"tracking-status": _tracking, "tracking-sync": _tracking})


def _inspect(args):
    from pathlib import Path

    from ids_experiment.evaluation.inspection import inspect_run

    root = Path(args.results_root) / args.experiment_id / args.run_id
    result = inspect_run(
        root,
        split=args.split,
        limit=args.limit,
        output=args.output,
        device=args.device,
        checkpoint_path=args.checkpoint_path,
        preparation_path=args.preparation_path,
        targets=args.targets,
    )
    return CommandResult(result)


HANDLERS["inspect"] = _inspect


def _compare_constructions(args):
    from ids_experiment.experiments.construction import compare_constructions, summary

    record = compare_constructions(args.results_root, args.experiment_id, args.against)
    return CommandResult(summary(record))


HANDLERS["compare-constructions"] = _compare_constructions


def _sequence_report(args):
    from pathlib import Path

    from ids_experiment.config import load_config
    from ids_experiment.evaluation.sequence_report import sequence_report

    if args.split == "test" and (args.experiment_id is None or args.results_root is None):
        raise ArgumentError("--split test requires --experiment-id and --results-root")
    experiment_root = (
        None if args.experiment_id is None else Path(args.results_root) / args.experiment_id
    )
    result = sequence_report(
        load_config(args.config),
        args.prepared,
        args.split,
        args.output,
        experiment_root=experiment_root,
    )
    return CommandResult(result)


HANDLERS["sequence-report"] = _sequence_report


# --- Feature 005 -----------------------------------------------------------------------------


def _inventory(args):
    from pathlib import Path

    from ids_experiment.data.inventory import DATASET_PRESETS, build_inventory
    from ids_experiment.experiments.records import file_hash, write_json

    preset = DATASET_PRESETS[args.dataset]
    variant = args.variant
    if variant is None:
        if len(preset["variants"]) != 1:
            raise ArgumentError(f"--variant is required for dataset {args.dataset!r}")
        variant = preset["variants"][0]
    capture_days = {}
    for item in args.capture_day:
        if "=" not in item:
            raise ArgumentError("--capture-day expects relative/path.csv=YYYY-MM-DD")
        relative, day = item.rsplit("=", 1)
        capture_days[relative] = day
    archive = None
    if args.archive is not None:
        archive_path = Path(args.archive)
        archive = {
            "path_hint": str(archive_path),
            "sha256": file_hash(archive_path),
            "md5": None,
            "size_bytes": archive_path.stat().st_size,
        }
    inventory = build_inventory(
        args.dataset,
        args.root,
        variant=variant,
        schema=args.schema,
        obtained_at=args.obtained_at,
        acquisition_channel=args.acquisition_channel,
        researcher_confirmed=args.researcher_confirmed,
        archive=archive,
        capture_days=capture_days,
        selection_kind=args.selection_kind,
    )
    write_json(args.output, inventory)
    return {
        "status": "written",
        "output": args.output,
        "files": len(inventory["selected_files"]),
        "inventory_hash": inventory["inventory_hash"],
        "certifies": "nothing; run `ids_experiment audit` for admission",
    }


HANDLERS["inventory"] = _inventory


def _acquire(args):
    from pathlib import Path
    from urllib.parse import urlsplit

    from ids_experiment.config import load_config
    from ids_experiment.data.acquisition import (
        download_archive,
        extract_zip,
        persist_archive,
        verify_archive,
    )
    from ids_experiment.experiments.records import read_json

    source = load_config(args.config).to_dict()["source"]
    inventory_path = Path(source["inventory"])
    # The very first acquisition of a source has no inventory yet (`inventory` is only
    # written afterward, from the bytes this command just measured): nothing to verify
    # against, so both hash and size stay `None` and the download's own measurement is
    # reported instead. Every later acquisition reuses the pinned inventory values.
    if inventory_path.is_file():
        archive_info = read_json(inventory_path)["archive"]
        expected_sha256 = archive_info["sha256"]
        expected_size = archive_info["size_bytes"]
    else:
        expected_sha256 = expected_size = None
    reused = args.archive is not None
    if reused:
        archive_path = Path(args.archive)
        digest = verify_archive(
            archive_path, expected_sha256=expected_sha256, expected_size=expected_size
        )
    else:
        name = Path(urlsplit(source["download_url"]).path).name
        result = download_archive(
            source["download_url"],
            Path(args.destination) / name,
            expected_sha256=expected_sha256,
            expected_size=expected_size,
        )
        archive_path = Path(result["path"])
        digest = result["sha256"]
    extracted = extract_zip(archive_path, Path(source["root"]) / "csv")
    if args.persist_to:
        persist_archive(archive_path, args.persist_to, expected_sha256=expected_sha256 or digest)
    return {
        "archive": str(archive_path),
        "sha256": expected_sha256 or digest,
        "size_bytes": expected_size,
        "extracted_files": [str(path) for path in extracted],
        "reused": reused,
        "first_acquisition": expected_sha256 is None,
    }


HANDLERS["acquire"] = _acquire


def _preparation_identity(args):
    from ids_experiment.config import load_config
    from ids_experiment.data.identity import (
        compare_reconstruction_record,
        reconstruction_record,
        write_reconstruction_record,
    )

    config = load_config(args.config) if args.config else None
    if args.write:
        record = reconstruction_record(
            args.prepared, config=config, task="cli preparation-identity"
        )
        write_reconstruction_record(args.write, record)
        return CommandResult(
            {
                "status": "written",
                "output": args.write,
                "portable_identity_sha256": record["portable_identity"]["portable_identity_sha256"],
            }
        )
    outcome = compare_reconstruction_record(args.expect, args.prepared)
    code = ExitCode.SUCCESS if outcome["identical"] else ExitCode.DATA
    return CommandResult(
        {"status": "identical" if outcome["identical"] else "mismatch", **outcome}, code
    )


HANDLERS["preparation-identity"] = _preparation_identity


def _early_detection(args):
    from ids_experiment.experiments.early_detection_records import (
        early_detection_test,
        early_detection_validation,
    )

    if args.partition == "validation":
        early_detection_validation(args.results_root, args.experiment_id)
    record = early_detection_test(
        args.results_root, args.experiment_id, prepared=args.prepared, ks=tuple(args.k)
    )
    return CommandResult(
        {
            "status": "detected",
            "experiment_id": record["experiment_id"],
            "record_id": record["record_id"],
            "primary_key_kind": record["primary_key_kind"],
            "episodes": {
                key_kind: len(episodes) for key_kind, episodes in record["episodes"].items()
            },
            "aggregate": record["aggregate"],
            "reference": f"early-detection/{record['record_id']}.json",
        }
    )


HANDLERS["early-detection"] = _early_detection


def main(argv=None):
    try:
        args = build_parser().parse_args(argv)
        handler = HANDLERS[args.command]
        if handler is None:
            raise ExperimentError("NOT_IMPLEMENTED", "This command has not been implemented yet")
        result = handler(args)
        if isinstance(result, CommandResult):
            print(json.dumps(result.payload, ensure_ascii=False, allow_nan=False))
            return int(result.exit_code)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        return int(ExitCode.SUCCESS)
    except ExperimentError as exc:
        print(json.dumps(exc.to_dict(), ensure_ascii=False), file=sys.stderr)
        return int(exc.exit_code)
    except OSError as exc:
        # Paths and OS exception text may carry private information, but the errno does not,
        # and it is the whole diagnosis: ENOSPC (a full disk), EDQUOT (an exhausted storage
        # quota) and EIO (a failing network filesystem) demand opposite responses. Omitting
        # it cost a 22-hour run on 2026-09-27 that reported only "cannot persist".
        reason = errno.errorcode.get(exc.errno, "UNKNOWN")
        error = ExperimentError(
            "IO_ERROR",
            "Cannot access or persist a required local artifact "
            f"({reason}: {os.strerror(exc.errno) if exc.errno else 'no errno'})",
        )
        print(json.dumps(error.to_dict()), file=sys.stderr)
        return int(error.exit_code)


if __name__ == "__main__":
    raise SystemExit(main())
