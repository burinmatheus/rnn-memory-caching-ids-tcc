"""CLI of feature 007 (contracts/cli.md): JSON on stdout, structured failures on stderr.

The error handling is that of the feature 005/006 CLIs: an `ExperimentError` prints its code
and exits with its `ExitCode`; an `OSError` becomes `IO_ERROR` with the errno. "Test" is always
the constructed probe Test; no command reads the real 2018 Test.
"""

import argparse
import errno
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.environment import collect_environment

COMMANDS = (
    "environment",
    "feasibility",
    "build-probe",
    "train",
    "freeze",
    "evaluate",
    "compare",
    "inspect",
    "summary",
    "tracking-status",
    "tracking-sync",
)
HANDLERS = dict.fromkeys(COMMANDS)
DEVICES = ("auto", "cpu", "mps", "cuda")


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


def _list(kind):
    def parse(value):
        try:
            return [kind(item) for item in value.split(",") if item]
        except ValueError:
            raise argparse.ArgumentTypeError("Expected a comma-separated list") from None

    return parse


def build_parser():
    parser = Parser(
        prog="ids_probe_experiment",
        description="Feature 007: planted long-range dependency probe on real 2018 traffic",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def sub(name):
        return commands.add_parser(name)

    def arg(command, name, **options):
        command.add_argument(f"--{name}", **options)

    def experiment(command):
        arg(command, "experiment-id", type=_identifier, required=True)
        arg(command, "results-root", required=True)

    def profile(command, *names):
        for name in ("config", "prepared", *names):
            arg(command, name, required=True)

    env = sub("environment")
    arg(env, "device", choices=DEVICES, default="auto")
    feasibility = sub("feasibility")
    profile(feasibility, "output")
    build = sub("build-probe")
    profile(build, "scratch")
    train = sub("train")
    profile(train, "scratch")
    arg(train, "experiment-id", type=_identifier, required=True)
    arg(train, "device", choices=DEVICES)
    arg(train, "models", type=_list(str))
    arg(train, "seeds", type=_list(int))
    arg(train, "max-train-batches", type=int)
    experiment(sub("freeze"))
    evaluate = sub("evaluate")
    experiment(evaluate)
    arg(evaluate, "scratch", required=True)
    arg(evaluate, "device", choices=DEVICES, default="auto")
    experiment(sub("compare"))
    inspect = sub("inspect")
    experiment(inspect)
    arg(inspect, "scratch", required=True)
    arg(inspect, "run-id", type=_identifier, required=True)
    arg(inspect, "limit", type=int, default=512)
    arg(inspect, "device", choices=DEVICES, default="auto")
    summary = sub("summary")
    arg(summary, "results-root", required=True)
    arg(summary, "output", required=True)
    # Publication after the analysis (T636): the feature 005 arguments, unchanged.
    experiment(sub("tracking-status"))
    sync = sub("tracking-sync")
    experiment(sync)
    arg(sync, "tracking-config", required=True)
    arg(sync, "reconcile-after-restart", action="store_true")
    return parser


def _environment(args):
    return {
        "status": "ok",
        "environment": collect_environment(device=args.device, tracking_mode="disabled"),
    }


HANDLERS["environment"] = _environment


def _feasibility(args):
    from ids_experiment.experiments.records import write_json
    from ids_probe_experiment.config import load_config
    from ids_probe_experiment.data.probe import feasibility

    result = feasibility(load_config(args.config), args.prepared)
    output = Path(args.output)
    write_json(output, result, overwrite=output.exists())
    return {"status": "ok", "output": str(output), **result}


HANDLERS["feasibility"] = _feasibility


def _build_probe(args):
    from ids_probe_experiment.config import load_config
    from ids_probe_experiment.data.probe import build_probe

    record = build_probe(load_config(args.config), args.prepared, args.scratch)
    return {
        "status": "built",
        "length": record["length"],
        "record_hash": record["record_hash"],
        "preparation": record["preparation"],
        "partitions": record["partitions"],
    }


HANDLERS["build-probe"] = _build_probe


def _graceful_termination():
    """SIGTERM (runtime shutdown) takes the Ctrl-C path, so the attempt ends `interrupted`."""
    import signal

    def stop(signum, frame):
        raise KeyboardInterrupt

    try:
        signal.signal(signal.SIGTERM, stop)
    except ValueError:
        pass


def _train(args):
    from ids_probe_experiment.config import load_config
    from ids_probe_experiment.training.trainer import train_experiment

    config = load_config(args.config)
    if args.max_train_batches is not None and config["experiment_kind"] != "development":
        raise ArgumentError("--max-train-batches is accepted only with a development profile")
    _graceful_termination()
    result = train_experiment(
        config,
        args.prepared,
        args.scratch,
        experiment_id=args.experiment_id,
        device=args.device or config["runtime"]["device"],
        models=args.models,
        seeds=args.seeds,
        max_train_batches=args.max_train_batches,
    )
    finished = all(state in ("selected", "completed") for state in result["runs"].values())
    return CommandResult(result, ExitCode.SUCCESS if finished else ExitCode.EXECUTION)


HANDLERS["train"] = _train


def _freeze(args):
    from ids_probe_experiment.experiments.protocol import freeze_experiment

    protocol = freeze_experiment(Path(args.results_root) / args.experiment_id)
    return {
        "status": "frozen",
        "experiment_id": protocol["experiment_id"],
        "protocol_id": protocol["protocol_id"],
        "protocol_hash": protocol["protocol_hash"],
        "checkpoints": sorted(protocol["checkpoints"]),
        "failed": protocol["failed"],
    }


HANDLERS["freeze"] = _freeze


def _evaluate(args):
    from ids_probe_experiment.evaluation.evaluator import evaluate_experiment

    result = evaluate_experiment(
        Path(args.results_root) / args.experiment_id, args.scratch, device=args.device
    )
    valid = all(entry["valid"] for entry in result["runs"].values())
    return CommandResult(result, ExitCode.SUCCESS if valid else ExitCode.DATA)


HANDLERS["evaluate"] = _evaluate


def _compare(args):
    from ids_probe_experiment.experiments.compare import compare_experiment

    record = compare_experiment(Path(args.results_root) / args.experiment_id)
    return {
        "status": "compared",
        "experiment_id": record["experiment_id"],
        "comparison_id": record["comparison_id"],
        "length": record["length"],
        "aggregates": record["aggregates"],
        "paired_differences": record["paired_differences"],
        "cost": record["cost"],
        "reference": f"comparisons/{record['comparison_id']}/comparison.json",
    }


HANDLERS["compare"] = _compare


def _inspect(args):
    from ids_probe_experiment.evaluation.inspection import inspect_run

    return inspect_run(
        Path(args.results_root) / args.experiment_id,
        args.scratch,
        run_id=args.run_id,
        limit=args.limit,
        device=args.device,
    )


HANDLERS["inspect"] = _inspect


def _summary(args):
    from ids_probe_experiment.experiments.summary import summarize

    result = summarize(args.results_root, args.output)
    return {
        "status": "summarized",
        "output": args.output,
        "lengths": result["lengths"],
        "l_star": result["l_star"],
        "hypotheses": {
            name: value for name, value in result["hypotheses"].items() if name != "H-D_gate"
        },
        "positive_evidence": result["positive_evidence"],
        "record_hash": result["record_hash"],
    }


HANDLERS["summary"] = _summary


def _tracking(args):
    from ids_experiment.config import load_tracking_profile
    from ids_probe_experiment.experiments.tracking import sync_tracking, tracking_status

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


def main(argv=None):
    try:
        args = build_parser().parse_args(argv)
        result = HANDLERS[args.command](args)
        if isinstance(result, CommandResult):
            print(json.dumps(result.payload, ensure_ascii=False, allow_nan=False))
            return int(result.exit_code)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        return int(ExitCode.SUCCESS)
    except ExperimentError as exc:
        print(json.dumps(exc.to_dict(), ensure_ascii=False), file=sys.stderr)
        return int(exc.exit_code)
    except OSError as exc:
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
