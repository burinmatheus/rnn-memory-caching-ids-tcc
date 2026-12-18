"""CLI of feature 010: JSON on stdout, structured failures on stderr (the feature 009 CLI rules).

The admission, partition, labels and targets are those of feature 009 (its CLI builds them);
this one records the views, trains and evaluates on them, and records the gate. `--view` is one
of `sparse`, `ablation` (design 1, removal), `masked`, `masked_ablation` (design 2) or `cc_only`,
`cc_only_ablation` (design 3); the final experiments (`ablation010-*` on `cc_only_ablation`,
`ceiling010-*` and `grid010-*` on `cc_only`)
must name their own view.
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
    _freeze,
    _gate_decision,
    _graceful_termination,
    _identifier,
    _seeds,
)
from ids_ctu13_sparse_experiment.data.sparse import VIEWS
from ids_experiment.errors import ExitCode, ExperimentError


def build_parser():
    parser = Parser(
        prog="ids_ctu13_sparse_experiment",
        description="Feature 010: the sparse-evidence control on CTU-13",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def sub(name, *required):
        command = commands.add_parser(name)
        for option in required:
            command.add_argument(f"--{option}", required=True)
        return command

    environment = sub("environment")
    environment.add_argument("--device", choices=DEVICES, default="auto")
    view = sub("sparse", "admitted", "output")
    view.add_argument("--view", choices=VIEWS, required=True)
    train = sub("train", "config", "admitted")
    train.add_argument("--experiment-id", type=_identifier, required=True)
    train.add_argument("--view", choices=VIEWS, required=True)
    train.add_argument("--device", choices=DEVICES)
    train.add_argument("--seeds", type=_seeds)
    metrics = sub("gate-metrics", "results-root", "admitted")
    metrics.add_argument("--experiment-id", type=_identifier, required=True)
    metrics.add_argument("--view", choices=VIEWS, required=True)
    metrics.add_argument("--device", choices=DEVICES, default="auto")
    sub("gate-evidence", "results-root", "cc-view", "ablation-view", "output")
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


def _sparse(args):
    from ids_ctu13_sparse_experiment.data.views import record_view

    record = record_view(args.admitted, args.view, args.output)
    return {
        "status": "recorded",
        "output": str(args.output),
        "view": record["view"],
        "record_hash": record["record_hash"],
        "view_hash": record["view_hash"],
        "coverage": record["coverage"],
        "distances": record["distances"],
    }


def _train(args):
    from ids_ctu13_sparse_experiment.config import load_profile
    from ids_ctu13_sparse_experiment.experiments.stages import train_experiment

    config = load_profile(args.config)
    _graceful_termination()
    result = train_experiment(
        config,
        Path(args.admitted),
        experiment_id=args.experiment_id,
        view=args.view,
        device=args.device or config["runtime"]["device"],
        seeds=args.seeds,
    )
    finished = all(state in ("selected", "completed") for state in result["runs"].values())
    return CommandResult(result, ExitCode.SUCCESS if finished else ExitCode.EXECUTION)


def _gate_metrics(args):
    from ids_ctu13_sparse_experiment.experiments.stages import gate_metrics

    return {
        "status": "evaluated",
        **gate_metrics(
            args.results_root, args.experiment_id, args.admitted, view=args.view, device=args.device
        ),
    }


def _gate_evidence(args):
    from ids_ctu13_sparse_experiment.evaluation.gate import gate_evidence

    evidence = gate_evidence(args.results_root, args.cc_view, args.ablation_view, args.output)
    return {
        "status": "recorded",
        "output": str(args.output),
        "evidence_hash": evidence["evidence_hash"],
        "outcome": evidence["outcome"],
        "conditions": {
            name: condition["fails_gate"] for name, condition in evidence["conditions"].items()
        },
    }


def _evaluate(args):
    from ids_ctu13_experiment.config import load_admission_config
    from ids_ctu13_sparse_experiment.experiments.stages import evaluate_experiment

    return {
        "status": "evaluated",
        **evaluate_experiment(
            Path(args.results_root) / args.experiment_id,
            args.admitted,
            args.source,
            load_admission_config(args.config),
            device=_device(args.device),
        ),
    }


def _device(value):
    from ids_experiment.experiments.environment import resolve_device

    return resolve_device(value)


def _compare(args):
    from ids_ctu13_experiment.experiments.compare import compare_experiment

    comparison = compare_experiment(Path(args.results_root) / args.experiment_id)
    return {
        "status": "compared",
        "record_hash": comparison["record_hash"],
        "paired_cached_minus_base": comparison["paired_cached_minus_base"],
    }


def _summary(args):
    from ids_ctu13_sparse_experiment.experiments.stages import summarize_grid

    summary = summarize_grid(args.results_root, args.output)
    return {
        "status": "summarized",
        "record_hash": summary["record_hash"],
        "l_star": summary["l_star"],
        "l_star_ceiling_rnn": summary["l_star_ceiling_rnn"],
        "h_b_prime": summary["h_b_prime"],
        "positive_evidence_any": summary["positive_evidence_any"],
    }


HANDLERS = {
    "environment": _environment,
    "sparse": _sparse,
    "train": _train,
    "gate-metrics": _gate_metrics,
    "gate-evidence": _gate_evidence,
    "gate-decision": _gate_decision,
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
