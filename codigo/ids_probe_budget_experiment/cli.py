"""CLI of feature 013 (contracts/cli.md): JSON on stdout, structured failures on stderr.

The error handling is that of the feature 007 CLI. `install-probe` installs the sealed feature 007
probe of one L over arrays already on disk (built with the commit-85d4300 generator, the only one
that reproduces it), checking every array; `prepare-probe` rebuilds with the current generator and
compares the content (tests and other probes). `train` and `evaluate` refuse without an installed
probe.
"""

import errno
import json
import os
import sys
from pathlib import Path

from ids_experiment.errors import ExitCode, ExperimentError
from ids_probe_experiment.cli import (
    DEVICES,
    ArgumentError,
    CommandResult,
    Parser,
    _environment,
    _graceful_termination,
    _identifier,
    _list,
)


def build_parser():
    parser = Parser(
        prog="ids_probe_budget_experiment",
        description="Feature 013: the budget and seed control of the GRU on the feature 007 probe",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def sub(name, *required):
        command = commands.add_parser(name)
        for option in required:
            command.add_argument(f"--{option}", required=True)
        return command

    def experiment(command):
        command.add_argument("--experiment-id", type=_identifier, required=True)
        command.add_argument("--results-root", required=True)

    environment = sub("environment")
    environment.add_argument("--device", choices=DEVICES, default="auto")
    sub("reference", "results-007")
    prepare = sub("prepare-probe", "config", "prepared", "scratch", "results-007")
    prepare.add_argument("--experiment-id", type=_identifier, required=True)
    install = sub("install-probe", "config", "scratch", "results-007")
    install.add_argument("--experiment-id", type=_identifier, required=True)
    train = sub("train", "config", "prepared", "scratch")
    train.add_argument("--experiment-id", type=_identifier, required=True)
    train.add_argument("--device", choices=DEVICES)
    train.add_argument("--models", type=_list(str))
    train.add_argument("--seeds", type=_list(int))
    train.add_argument("--max-train-batches", type=int)
    experiment(sub("freeze"))
    evaluate = sub("evaluate", "scratch")
    experiment(evaluate)
    evaluate.add_argument("--device", choices=DEVICES, default="auto")
    experiment(sub("compare"))
    inspect = sub("inspect", "scratch")
    experiment(inspect)
    inspect.add_argument("--run-id", type=_identifier, required=True)
    inspect.add_argument("--limit", type=int, default=512)
    inspect.add_argument("--device", choices=DEVICES, default="auto")
    sub("summary", "results-root", "results-007", "output")
    return parser


def _reference(args):
    from ids_probe_budget_experiment.stages import require_reference

    return {"status": "verified", **require_reference(args.results_007)}


def _prepare(args):
    from ids_probe_budget_experiment.config import load_profile
    from ids_probe_budget_experiment.stages import prepare_probe, require_reference

    require_reference(args.results_007)
    config = load_profile(args.config, args.experiment_id)
    return {
        "status": "installed",
        **prepare_probe(config, args.prepared, args.scratch, args.results_007),
    }


def _install(args):
    from ids_probe_budget_experiment.config import load_profile
    from ids_probe_budget_experiment.stages import install_probe, require_reference

    require_reference(args.results_007)
    config = load_profile(args.config, args.experiment_id)
    return {"status": "installed", **install_probe(config, args.scratch, args.results_007)}


def _train(args):
    from ids_probe_budget_experiment.config import load_profile
    from ids_probe_budget_experiment.stages import train_experiment

    config = load_profile(args.config, args.experiment_id)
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


def _root(args):
    from ids_probe_budget_experiment.config import parse_experiment_id

    parse_experiment_id(args.experiment_id)
    return Path(args.results_root) / args.experiment_id


def _freeze(args):
    from ids_probe_budget_experiment.stages import freeze_experiment

    protocol = freeze_experiment(_root(args))
    return {
        "status": "frozen",
        "protocol_hash": protocol["protocol_hash"],
        "checkpoints": sorted(protocol["checkpoints"]),
        "failed": protocol["failed"],
    }


def _evaluate(args):
    from ids_probe_budget_experiment.stages import evaluate_experiment

    result = evaluate_experiment(_root(args), args.scratch, device=args.device)
    valid = all(entry["valid"] for entry in result["runs"].values())
    return CommandResult(result, ExitCode.SUCCESS if valid else ExitCode.DATA)


def _compare(args):
    from ids_probe_budget_experiment.stages import compare_experiment

    record = compare_experiment(_root(args))
    return {
        "status": "compared",
        "comparison_id": record["comparison_id"],
        "paired_differences": record["paired_differences"],
    }


def _inspect(args):
    from ids_probe_budget_experiment.stages import inspect_run

    return inspect_run(
        _root(args), args.scratch, run_id=args.run_id, limit=args.limit, device=args.device
    )


def _summary(args):
    from ids_probe_budget_experiment.summary import summarize

    summary = summarize(args.results_root, args.results_007, args.output)
    return {
        "status": "summarized",
        "record_hash": summary["record_hash"],
        "l_star": summary["l_star"],
        "learned": summary["learned"],
        "outcome": summary["outcome"],
        "positive_evidence": summary["positive_evidence"],
    }


HANDLERS = {
    "environment": _environment,
    "reference": _reference,
    "prepare-probe": _prepare,
    "install-probe": _install,
    "train": _train,
    "freeze": _freeze,
    "evaluate": _evaluate,
    "compare": _compare,
    "inspect": _inspect,
    "summary": _summary,
}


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


__all__ = ["ArgumentError", "build_parser", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
