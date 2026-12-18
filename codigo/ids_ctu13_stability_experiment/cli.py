"""CLI of feature 011 (contracts/cli.md): JSON on stdout, structured failures on stderr.

The error handling is that of the feature 009 and 010 CLIs. Every experiment is
`stab011-(lr3e-4|lr1e-4)-L<L>` (a final one at L in {256, 1024, 4096}) on the C&C-only view of
feature 010; every command that
trains, freezes, compares or summarizes first checks the pinned feature 010 records
(`--results-010`, plan R-03).
"""

import errno
import json
import os
import sys
from pathlib import Path

from ids_ctu13_experiment.cli import (
    DEVICES,
    ArgumentError,
    CommandResult,
    Parser,
    _environment,
    _graceful_termination,
    _identifier,
    _seeds,
)
from ids_ctu13_stability_experiment.config import VIEW, parse_experiment_id
from ids_experiment.errors import ExitCode, ExperimentError


def build_parser():
    parser = Parser(
        prog="ids_ctu13_stability_experiment",
        description="Feature 011: the optimization-stability control on CTU-13",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def sub(name, *required):
        command = commands.add_parser(name)
        for option in required:
            command.add_argument(f"--{option}", required=True)
        return command

    environment = sub("environment")
    environment.add_argument("--device", choices=DEVICES, default="auto")
    reference = sub("reference", "results-010", "admitted")
    reference.add_argument("--kind", choices=("final", "development"), default="final")
    train = sub("train", "config", "admitted", "results-010")
    train.add_argument("--experiment-id", type=_identifier, required=True)
    train.add_argument("--device", choices=DEVICES)
    train.add_argument("--seeds", type=_seeds)
    metrics = sub("gate-metrics", "results-root", "admitted")
    metrics.add_argument("--experiment-id", type=_identifier, required=True)
    metrics.add_argument("--device", choices=DEVICES, default="auto")
    freeze = sub("freeze", "results-root", "results-010")
    freeze.add_argument("--experiment-id", type=_identifier, required=True)
    evaluate = sub("evaluate", "config", "results-root", "admitted", "source")
    evaluate.add_argument("--experiment-id", type=_identifier, required=True)
    evaluate.add_argument("--device", choices=DEVICES, default="auto")
    compare = sub("compare", "results-root", "results-010")
    compare.add_argument("--experiment-id", type=_identifier, required=True)
    sub("summary", "results-root", "results-010", "output")
    return parser


def _device(value):
    from ids_experiment.experiments.environment import resolve_device

    return resolve_device(value)


def _reference(args):
    from ids_ctu13_stability_experiment.reference import require_admitted_view, require_reference

    reference = require_reference(args.results_010, final=args.kind == "final")
    return {
        "status": "verified",
        "decision_sha256": reference["decision_sha256"],
        "view_sha256": reference["view_sha256"],
        "view_hash": require_admitted_view(args.admitted),
        "summary_record_hash": reference["summary"]["record_hash"],
        "l_star_010": reference["summary"]["l_star"],
    }


def _train(args):
    from ids_ctu13_sparse_experiment.experiments.stages import place, train_experiment
    from ids_ctu13_stability_experiment.config import load_profile
    from ids_ctu13_stability_experiment.reference import require_reference, require_view

    config = load_profile(args.config, args.experiment_id)
    require_reference(args.results_010, final=config.is_final)
    device = _device(args.device or config["runtime"]["device"])
    tensors = require_view(place(config, Path(args.admitted), view=VIEW, device=device))
    _graceful_termination()
    result = train_experiment(
        config,
        Path(args.admitted),
        experiment_id=args.experiment_id,
        view=VIEW,
        device=device,
        seeds=args.seeds,
        tensors=tensors,
    )
    finished = all(state in ("selected", "completed") for state in result["runs"].values())
    return CommandResult(result, ExitCode.SUCCESS if finished else ExitCode.EXECUTION)


def _gate_metrics(args):
    from ids_ctu13_sparse_experiment.experiments.stages import gate_metrics

    parse_experiment_id(args.experiment_id)
    return {
        "status": "evaluated",
        **gate_metrics(
            args.results_root, args.experiment_id, args.admitted, view=VIEW, device=args.device
        ),
    }


def _freeze(args):
    from ids_ctu13_stability_experiment.experiments.protocol import freeze_experiment

    protocol = freeze_experiment(Path(args.results_root) / args.experiment_id, args.results_010)
    return {
        "status": "frozen",
        "protocol_id": protocol["protocol_id"],
        "protocol_hash": protocol["protocol_hash"],
        "checkpoints": sorted(protocol["checkpoints"]),
        "failed": sorted(protocol["failed"]),
    }


def _evaluate(args):
    from ids_ctu13_experiment.config import load_admission_config
    from ids_ctu13_sparse_experiment.experiments.stages import evaluate_experiment
    from ids_ctu13_stability_experiment.experiments.protocol import read_protocol
    from ids_experiment.experiments.records import RecordError, _read_sealed

    parse_experiment_id(args.experiment_id)
    root = Path(args.results_root) / args.experiment_id
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    if experiment["state"] != "frozen":
        raise RecordError("Only a frozen, never evaluated experiment reads the Test")
    if "reference_010" not in read_protocol(root):
        raise RecordError("The protocol was not frozen by feature 011")
    return {
        "status": "evaluated",
        **evaluate_experiment(
            root,
            args.admitted,
            args.source,
            load_admission_config(args.config),
            device=_device(args.device),
        ),
    }


def _compare(args):
    from ids_ctu13_stability_experiment.experiments.compare import compare_experiment

    comparison = compare_experiment(Path(args.results_root) / args.experiment_id, args.results_010)
    return {
        "status": "compared",
        "record_hash": comparison["record_hash"],
        "per_seed": comparison["per_seed"],
    }


def _summary(args):
    from ids_ctu13_stability_experiment.experiments.summary import summarize

    summary = summarize(args.results_root, args.results_010, args.output)
    return {
        "status": "summarized",
        "record_hash": summary["record_hash"],
        "l_star": {name: recipe["l_star"] for name, recipe in summary["recipes"].items()},
        "valid": {name: recipe["valid"] for name, recipe in summary["recipes"].items()},
        "l_star_rnn_est": summary["l_star_rnn_est"],
        "outcome": summary["outcome"],
    }


HANDLERS = {
    "environment": _environment,
    "reference": _reference,
    "train": _train,
    "gate-metrics": _gate_metrics,
    "freeze": _freeze,
    "evaluate": _evaluate,
    "compare": _compare,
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
