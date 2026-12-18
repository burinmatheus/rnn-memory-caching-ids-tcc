"""CLI of feature 008 (contracts/cli.md): JSON on stdout, structured failures on stderr.

The error handling is that of the feature 005-007 CLIs: an `ExperimentError` prints its code
and exits with its `ExitCode`; an `OSError` becomes `IO_ERROR` with the errno. "Test" is the
Unraveled Test: no stage-1 command reads its labels.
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
    "acquire",
    "admit",
    "split",
    "labels",
    "targets",
    "distances",
    "train",
    "gate-metrics",
    "gate-evidence",
    "gate-decision",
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
        raise argparse.ArgumentTypeError("Identifiers require 1-128 safe ASCII characters")
    return value


def _seeds(value):
    try:
        return [int(item) for item in value.split(",") if item]
    except ValueError:
        raise argparse.ArgumentTypeError("Expected a comma-separated list of seeds") from None


def build_parser():
    parser = Parser(
        prog="ids_unraveled_experiment",
        description="Feature 008: the Memory Caching distance hypothesis on Unraveled",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def sub(name, *required):
        command = commands.add_parser(name)
        for option in required:
            command.add_argument(f"--{option}", required=True)
        return command

    environment = sub("environment")
    environment.add_argument("--device", choices=DEVICES, default="auto")
    sub("acquire", "config", "destination")
    sub("admit", "config", "source", "output")
    sub("split", "config", "admitted")
    sub("labels", "config", "admitted", "source")
    sub("targets", "config", "admitted")
    sub("distances", "config", "admitted", "output")
    train = sub("train", "config", "admitted")
    train.add_argument("--experiment-id", type=_identifier, required=True)
    train.add_argument("--device", choices=DEVICES)
    train.add_argument("--seeds", type=_seeds)
    train.add_argument("--max-train-batches", type=int)
    metrics = sub("gate-metrics", "results-root", "admitted")
    metrics.add_argument("--experiment-id", type=_identifier, required=True)
    metrics.add_argument("--device", choices=DEVICES, default="auto")
    sub("gate-evidence", "results-root", "distances", "output")
    decision = sub("gate-decision", "evidence", "spec-reference", "output")
    decision.add_argument("--decision", choices=("approved", "rejected"), required=True)
    return parser


def _environment(args):
    return {
        "status": "ok",
        "environment": collect_environment(device=args.device, tracking_mode="disabled"),
    }


def _admission_config(args):
    from ids_unraveled_experiment.config import load_admission_config

    return load_admission_config(args.config)


def _acquire(args):
    from ids_unraveled_experiment.data.acquisition import acquire

    return acquire(_admission_config(args), args.destination)


def _admit(args):
    from ids_unraveled_experiment.data.admission import admit

    record = admit(_admission_config(args), args.source, args.output)
    return {
        "status": record["status"],
        "admission_hash": record["admission_hash"],
        "evidence_hash": record["evidence_hash"],
        "source_identity": record["source_identity"],
        "counts": record["counts"],
        "blocks": record["blocks"],
        "hosts": len(record["hosts"]),
    }


def _split(args):
    from ids_unraveled_experiment.data.splitting import create_assignment

    return create_assignment(_admission_config(args), args.admitted)


def _labels(args):
    from ids_unraveled_experiment.data.labels import map_labels

    return map_labels(_admission_config(args), args.admitted, args.source)


def _targets(args):
    from ids_unraveled_experiment.data.hosts import build_targets

    return build_targets(_admission_config(args), args.admitted)


def _distances(args):
    from ids_unraveled_experiment.data.distances import measure_distances

    result = measure_distances(_admission_config(args), args.admitted, args.output)
    return {
        "status": "measured",
        "output": str(args.output),
        "distances_hash": result["distances_hash"],
        "summary": result["summary"],
    }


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
    from ids_unraveled_experiment.config import load_profile
    from ids_unraveled_experiment.training.trainer import train_experiment

    config = load_profile(args.config)
    if args.max_train_batches is not None and config["experiment_kind"] != "development":
        raise ArgumentError("--max-train-batches is accepted only with a development profile")
    _graceful_termination()
    result = train_experiment(
        config,
        Path(args.admitted),
        experiment_id=args.experiment_id,
        device=args.device or config["runtime"]["device"],
        seeds=args.seeds,
        max_train_batches=args.max_train_batches,
    )
    finished = all(state in ("selected", "completed") for state in result["runs"].values())
    return CommandResult(result, ExitCode.SUCCESS if finished else ExitCode.EXECUTION)


def _gate_metrics(args):
    from ids_unraveled_experiment.evaluation.gate import gate_metrics

    return {
        "status": "evaluated",
        **gate_metrics(args.results_root, args.experiment_id, args.admitted, device=args.device),
    }


def _gate_evidence(args):
    from ids_unraveled_experiment.evaluation.gate import gate_evidence

    evidence = gate_evidence(args.results_root, args.distances, args.output)
    return {
        "status": "recorded",
        "output": str(args.output),
        "evidence_hash": evidence["evidence_hash"],
        "evidence_kind": evidence["evidence_kind"],
        "outcome": evidence["outcome"],
        "conditions": {
            name: condition["fails_gate"] for name, condition in evidence["conditions"].items()
        },
    }


def _gate_decision(args):
    from ids_unraveled_experiment.evaluation.gate import gate_decision

    record = gate_decision(args.evidence, args.decision, args.spec_reference, args.output)
    return {
        "status": "decided",
        "decision": record["decision"],
        "decision_sha256": record["decision_sha256"],
        "evidence_hash": record["evidence_hash"],
    }


HANDLERS.update(
    {
        "environment": _environment,
        "acquire": _acquire,
        "admit": _admit,
        "split": _split,
        "labels": _labels,
        "targets": _targets,
        "distances": _distances,
        "train": _train,
        "gate-metrics": _gate_metrics,
        "gate-evidence": _gate_evidence,
        "gate-decision": _gate_decision,
    }
)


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
