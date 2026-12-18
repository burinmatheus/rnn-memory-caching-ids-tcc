"""CLI of feature 009 (contracts/cli.md): JSON on stdout, structured failures on stderr.

The error handling is that of the feature 005-008 CLIs: an `ExperimentError` prints its code
and exits with its `ExitCode`; an `OSError` becomes `IO_ERROR` with the errno. "Test" means the
Test scenarios: no stage-0 command reads their labels.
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
    "partition",
    "labels",
    "targets",
    "distances",
    "train",
    "gate-metrics",
    "gate-evidence",
    "gate-decision",
    "freeze",
    "evaluate",
    "compare",
    "summary",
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
        prog="ids_ctu13_experiment",
        description="Feature 009: the Memory Caching distance hypothesis on CTU-13",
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
    sub("partition", "config", "admitted")
    sub("labels", "config", "admitted", "source")
    sub("targets", "config", "admitted")
    sub("distances", "config", "admitted", "output")
    train = sub("train", "config", "admitted")
    train.add_argument("--experiment-id", type=_identifier, required=True)
    train.add_argument("--device", choices=DEVICES)
    train.add_argument("--seeds", type=_seeds)
    metrics = sub("gate-metrics", "results-root", "admitted")
    metrics.add_argument("--experiment-id", type=_identifier, required=True)
    metrics.add_argument("--device", choices=DEVICES, default="auto")
    evidence = sub("gate-evidence", "distances", "output")
    evidence.add_argument("--results-root")
    evidence.add_argument("--distances-only", action="store_true")
    decision = sub("gate-decision", "evidence", "spec-reference", "output")
    decision.add_argument("--decision", choices=("approved", "rejected"), required=True)
    freeze = sub("freeze", "results-root")
    freeze.add_argument("--experiment-id", type=_identifier, required=True)
    evaluate = sub("evaluate", "config", "results-root", "admitted", "source")
    evaluate.add_argument("--experiment-id", type=_identifier, required=True)
    evaluate.add_argument("--device", choices=DEVICES, default="auto")
    compare = sub("compare", "results-root")
    compare.add_argument("--experiment-id", type=_identifier, required=True)
    sub("summary", "results-root", "output")
    return parser


def _environment(args):
    return {
        "status": "ok",
        "environment": collect_environment(device=args.device, tracking_mode="disabled"),
    }


def _admission_config(args):
    from ids_ctu13_experiment.config import load_admission_config

    return load_admission_config(args.config)


def _acquire(args):
    from ids_ctu13_experiment.data.acquisition import acquire

    return acquire(_admission_config(args), args.destination)


def _admit(args):
    from ids_ctu13_experiment.data.admission import admit

    record = admit(_admission_config(args), args.source, args.output)
    return {
        "status": record["status"],
        "admission_hash": record["admission_hash"],
        "evidence_hash": record["evidence_hash"],
        "source_identity": record["source_identity"],
        "counts": record["counts"],
    }


def _partition(args):
    from ids_ctu13_experiment.data.partition import create_partition

    return create_partition(_admission_config(args), args.admitted)


def _labels(args):
    from ids_ctu13_experiment.data.labels import map_labels

    return map_labels(_admission_config(args), args.admitted, args.source)


def _targets(args):
    from ids_ctu13_experiment.data.hosts import build_targets

    return build_targets(_admission_config(args), args.admitted)


def _distances(args):
    from ids_ctu13_experiment.data.distances import measure_distances

    result = measure_distances(_admission_config(args), args.admitted, args.output)
    return {
        "status": "measured",
        "output": str(args.output),
        "distances_hash": result["distances_hash"],
        "summary": result["summary"],
        "by_scenario": result["by_scenario"],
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
    from ids_ctu13_experiment.config import load_profile
    from ids_ctu13_experiment.training.trainer import train_experiment

    config = load_profile(args.config)
    _graceful_termination()
    result = train_experiment(
        config,
        Path(args.admitted),
        experiment_id=args.experiment_id,
        device=args.device or config["runtime"]["device"],
        seeds=args.seeds,
    )
    finished = all(state in ("selected", "completed") for state in result["runs"].values())
    return CommandResult(result, ExitCode.SUCCESS if finished else ExitCode.EXECUTION)


def _gate_metrics(args):
    from ids_ctu13_experiment.evaluation.gate import gate_metrics

    return {
        "status": "evaluated",
        **gate_metrics(args.results_root, args.experiment_id, args.admitted, device=args.device),
    }


def _gate_evidence(args):
    from ids_ctu13_experiment.evaluation.gate import gate_evidence

    if args.distances_only == (args.results_root is not None):
        raise ArgumentError("Pass --results-root (full evidence) or --distances-only")
    evidence = gate_evidence(
        args.distances,
        args.output,
        results_root=args.results_root,
        scope="distances_only" if args.distances_only else "full",
    )
    return {
        "status": "recorded",
        "output": str(args.output),
        "evidence_hash": evidence["evidence_hash"],
        "evidence_scope": evidence["evidence_scope"],
        "outcome": evidence["outcome"],
        "conditions": {
            name: condition["fails_gate"] for name, condition in evidence["conditions"].items()
        },
    }


def _gate_decision(args):
    from ids_ctu13_experiment.evaluation.gate import gate_decision

    record = gate_decision(args.evidence, args.decision, args.spec_reference, args.output)
    return {
        "status": "decided",
        "decision": record["decision"],
        "decision_sha256": record["decision_sha256"],
        "evidence_hash": record["evidence_hash"],
    }


def _freeze(args):
    from ids_ctu13_experiment.experiments.protocol import freeze_experiment

    protocol = freeze_experiment(Path(args.results_root) / args.experiment_id)
    return {
        "status": "frozen",
        "protocol_id": protocol["protocol_id"],
        "protocol_hash": protocol["protocol_hash"],
        "checkpoints": sorted(protocol["checkpoints"]),
        "failed": sorted(protocol["failed"]),
    }


def _evaluate(args):
    from ids_ctu13_experiment.evaluation.evaluator import evaluate_experiment
    from ids_experiment.experiments.environment import resolve_device

    return {
        "status": "evaluated",
        **evaluate_experiment(
            Path(args.results_root) / args.experiment_id,
            args.admitted,
            args.source,
            _admission_config(args),
            device=resolve_device(args.device),
        ),
    }


def _compare(args):
    from ids_ctu13_experiment.experiments.compare import compare_experiment

    comparison = compare_experiment(Path(args.results_root) / args.experiment_id)
    return {
        "status": "compared",
        "record_hash": comparison["record_hash"],
        "paired_cached_minus_base": comparison["paired_cached_minus_base"],
    }


def _summary(args):
    from ids_ctu13_experiment.experiments.summary import summarize_grid

    summary = summarize_grid(args.results_root, args.output)
    return {
        "status": "summarized",
        "record_hash": summary["record_hash"],
        "l_star": summary["l_star"],
        "h_b_prime": summary["h_b_prime"],
        "positive_evidence_any": summary["positive_evidence_any"],
    }


HANDLERS.update(
    {
        "environment": _environment,
        "acquire": _acquire,
        "admit": _admit,
        "partition": _partition,
        "labels": _labels,
        "targets": _targets,
        "distances": _distances,
        "train": _train,
        "gate-metrics": _gate_metrics,
        "gate-evidence": _gate_evidence,
        "gate-decision": _gate_decision,
        "freeze": _freeze,
        "evaluate": _evaluate,
        "compare": _compare,
        "summary": _summary,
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
