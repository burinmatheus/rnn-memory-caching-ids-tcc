"""CLI of feature 017 (contracts/cli.md): JSON on stdout, structured failures on stderr.

The error handling is that of the feature 016 CLI. No command trains a model; `probe` reads the
sealed feature 013 runs and their checkpoints, and the feature 007 probe arrays built on disk by the
commit-85d4300 generator, checked against the identities installed under the feature 013 results
root, and fits only the linear probes.
"""

import errno
import json
import os
import sys

from ids_experiment.errors import ExitCode, ExperimentError
from ids_probe_experiment.cli import DEVICES, CommandResult, Parser, _environment, _list


def build_parser():
    parser = Parser(
        prog="ids_state_probe_experiment",
        description="Feature 017: a linear probe of the final state of the feature 013 GRUs",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def sub(name, *required):
        command = commands.add_parser(name)
        for option in required:
            command.add_argument(f"--{option}", required=True)
        return command

    environment = sub("environment")
    environment.add_argument("--device", choices=DEVICES, default="auto")
    sub("reference", "results-007", "results-013")
    probe = sub("probe", "results-013", "results-root", "scratch")
    probe.add_argument("--length", type=int, required=True)
    probe.add_argument("--device", choices=DEVICES, default="auto")
    probe.add_argument("--models", type=_list(str))
    probe.add_argument("--seeds", type=_list(int))
    probe.add_argument("--checkpoints-root")
    sub("summary", "results-root", "results-007", "results-013", "output")
    return parser


def _reference(args):
    from ids_state_probe_experiment.scoring import require_reference

    return {"status": "verified", **require_reference(args.results_007, args.results_013)}


def _probe(args):
    from ids_state_probe_experiment.scoring import probe

    result = probe(
        args.results_013,
        args.results_root,
        args.scratch,
        length=args.length,
        device=args.device,
        models=args.models,
        seeds=args.seeds,
        checkpoints_root=args.checkpoints_root,
    )
    reproduced = all(run["reproduction"] == "reproduced" for run in result["runs"].values())
    return CommandResult(result, ExitCode.SUCCESS if reproduced else ExitCode.DATA)


def _summary(args):
    from ids_state_probe_experiment.summary import summarize

    summary = summarize(args.results_root, args.results_007, args.results_013, args.output)
    return {
        "status": "summarized",
        "record_hash": summary["record_hash"],
        "outcome": summary["outcome"],
        "counts": summary["counts"],
    }


HANDLERS = {
    "environment": _environment,
    "reference": _reference,
    "probe": _probe,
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


__all__ = ["build_parser", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
