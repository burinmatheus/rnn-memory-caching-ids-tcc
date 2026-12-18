"""CLI of feature 018 (contracts/cli.md): JSON on stdout, structured failures on stderr.

The error handling is that of the feature 009 to 011 CLIs. Every experiment is
`rec018-(lr3e-4|lr1e-4)-L<L>` (a final one at L in {256, 1024, 4096}) on the C&C-only view of
feature 010; every command that trains, freezes, compares or summarizes first checks the pinned
feature 010 and feature 011 records (`--results-010`, `--results-011`, plan R-03).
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
from ids_ctu13_mc_recipe_experiment.config import VIEW, parse_experiment_id
from ids_experiment.errors import ExitCode, ExperimentError


def build_parser():
    parser = Parser(
        prog="ids_ctu13_mc_recipe_experiment",
        description="Feature 018: the recipe control of the RNN + Memory Caching on CTU-13",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def sub(name, *required):
        command = commands.add_parser(name)
        for option in required:
            command.add_argument(f"--{option}", required=True)
        return command

    environment = sub("environment")
    environment.add_argument("--device", choices=DEVICES, default="auto")
    reference = sub("reference", "results-010", "results-011", "admitted")
    reference.add_argument("--kind", choices=("final", "development"), default="final")
    train = sub("train", "config", "admitted", "results-010", "results-011")
    train.add_argument("--experiment-id", type=_identifier, required=True)
    train.add_argument("--device", choices=DEVICES)
    train.add_argument("--seeds", type=_seeds)
    metrics = sub("gate-metrics", "results-root", "admitted")
    metrics.add_argument("--experiment-id", type=_identifier, required=True)
    metrics.add_argument("--device", choices=DEVICES, default="auto")
    freeze = sub("freeze", "results-root", "results-010", "results-011")
    freeze.add_argument("--experiment-id", type=_identifier, required=True)
    evaluate = sub("evaluate", "config", "results-root", "admitted", "source")
    evaluate.add_argument("--experiment-id", type=_identifier, required=True)
    evaluate.add_argument("--device", choices=DEVICES, default="auto")
    compare = sub("compare", "results-root", "results-010", "results-011")
    compare.add_argument("--experiment-id", type=_identifier, required=True)
    sub("summary", "results-root", "results-010", "results-011", "output")
    return parser


def _device(value):
    from ids_experiment.experiments.environment import resolve_device

    return resolve_device(value)


def _reference(args):
    from ids_ctu13_mc_recipe_experiment.reference import (
        require_admitted_view,
        require_reference_010,
        require_reference_011,
    )

    final = args.kind == "final"
    reference = require_reference_010(args.results_010, final=final)
    reference_011 = require_reference_011(args.results_011, final=final)
    return {
        "status": "verified",
        "decision_sha256": reference["decision_sha256"],
        "view_sha256": reference["view_sha256"],
        "view_hash": require_admitted_view(args.admitted),
        "summary_010_record_hash": reference["summary"]["record_hash"],
        "summary_011_record_hash": reference_011["summary_record_hash"],
        "l_star_011": {
            recipe: entry["l_star"] for recipe, entry in reference_011["recipes"].items()
        },
    }


def _train(args):
    from ids_ctu13_mc_recipe_experiment.config import load_profile
    from ids_ctu13_mc_recipe_experiment.reference import (
        require_reference_010,
        require_reference_011,
        require_view,
    )
    from ids_ctu13_sparse_experiment.experiments.stages import place, train_experiment

    config = load_profile(args.config, args.experiment_id)
    require_reference_010(args.results_010, final=config.is_final)
    require_reference_011(args.results_011, final=config.is_final)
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
    from ids_ctu13_mc_recipe_experiment.experiments.stages import gate_metrics

    parse_experiment_id(args.experiment_id)
    return {
        "status": "evaluated",
        **gate_metrics(args.results_root, args.experiment_id, args.admitted, device=args.device),
    }


def _freeze(args):
    from ids_ctu13_mc_recipe_experiment.experiments.protocol import freeze_experiment

    protocol = freeze_experiment(
        Path(args.results_root) / args.experiment_id, args.results_010, args.results_011
    )
    return {
        "status": "frozen",
        "protocol_id": protocol["protocol_id"],
        "protocol_hash": protocol["protocol_hash"],
        "checkpoints": sorted(protocol["checkpoints"]),
        "failed": sorted(protocol["failed"]),
    }


def _evaluate(args):
    from ids_ctu13_experiment.config import load_admission_config
    from ids_ctu13_mc_recipe_experiment.experiments.protocol import read_protocol
    from ids_ctu13_mc_recipe_experiment.experiments.stages import evaluate_experiment
    from ids_experiment.experiments.records import RecordError, _read_sealed

    parse_experiment_id(args.experiment_id)
    root = Path(args.results_root) / args.experiment_id
    experiment = _read_sealed(root / "experiment.json", "record_hash")
    if experiment["state"] != "frozen":
        raise RecordError("Only a frozen, never evaluated experiment reads the Test")
    if "reference_011" not in read_protocol(root):
        raise RecordError("The protocol was not frozen by feature 018")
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
    from ids_ctu13_mc_recipe_experiment.experiments.compare import compare_experiment

    comparison = compare_experiment(
        Path(args.results_root) / args.experiment_id, args.results_010, args.results_011
    )
    return {
        "status": "compared",
        "record_hash": comparison["record_hash"],
        "per_seed": comparison["per_seed"],
    }


def _summary(args):
    from ids_ctu13_mc_recipe_experiment.experiments.summary import summarize

    summary = summarize(args.results_root, args.results_010, args.results_011, args.output)
    return {
        "status": "summarized",
        "record_hash": summary["record_hash"],
        "l_star": {
            name: {"rnn_mc": recipe["l_star_mc"], "rnn": recipe["l_star_rnn"]}
            for name, recipe in summary["recipes"].items()
        },
        "evidence": {
            name: {length: value["holds"] for length, value in recipe["evidence"].items()}
            for name, recipe in summary["recipes"].items()
        },
        "conditions": summary["conditions"],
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
