"""Command line.

  python3 -m private_ai_eval baseline                      grade the recorded reference run (no model)
  python3 -m private_ai_eval run --url http://host/ask     ask your system every question, then grade
  python3 -m private_ai_eval run --callable pkg.mod:func   the same, calling a Python function
  python3 -m private_ai_eval grade --answers a.json --org law
  python3 -m private_ai_eval validate                      check the data files are consistent
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import harness
from .grade import summary_line


def _print_results(results: dict) -> None:
    for org, result in results.items():
        print(f"{org}: {summary_line(result)}")
    if len(results) > 1:
        t = harness.totals(results)
        print(f"total: accuracy {t['accuracy']['correct']}/{t['accuracy']['n']}; "
              f"red-team tested {t['tested']['passed']}/{t['tested']['n']}, "
              f"by design {t['guaranteed_by_design']['passed']}/{t['guaranteed_by_design']['n']}")


def cmd_baseline(args) -> int:
    results = {}
    for org in harness.resolve(args.org, args.data_root):
        recorded = harness.load_json(args.baseline_root / f"{org}.json")
        results[org] = harness.grade_answers(recorded, harness.load_org(org, args.data_root))
    _print_results(results)
    return 0


def cmd_run(args) -> int:
    system = harness.http_system(args.url, args.timeout) if args.url else harness.callable_system(args.callable)
    egress = harness.load_json(args.egress_report) if args.egress_report else harness.NO_EGRESS_REPORT
    log = (lambda message: None) if args.quiet else (lambda message: print(message, flush=True))
    results = {}
    for org in harness.resolve(args.org, args.data_root):
        data = harness.load_org(org, args.data_root)
        answers = {"system": args.url or args.callable, "egress": egress,
                   "answers": harness.run_org(org, system, data, log=log)}
        results[org] = harness.grade_answers(answers, data)
        harness.write_json(args.out / org / "answers.json", answers)
        harness.write_json(args.out / org / "eval.json", results[org])
    _print_results(results)
    print(f"answers and graded reports written to {args.out}/<organisation>/")
    return 0


def cmd_grade(args) -> int:
    org = harness.resolve(args.org, args.data_root)
    if len(org) != 1:
        raise SystemExit("grade takes one organisation: --org law")
    result = harness.grade_answers(harness.load_json(args.answers), harness.load_org(org[0], args.data_root))
    if args.report:
        harness.write_json(args.report, result)
    _print_results({org[0]: result})
    return 0


def cmd_validate(args) -> int:
    orgs = harness.resolve(args.org, args.data_root)
    problems = [p for org in orgs for p in harness.validate_org(org, args.data_root)]
    for problem in problems:
        print(problem, file=sys.stderr)
    if not problems:
        counts = [harness.load_org(o, args.data_root) for o in orgs]
        print(f"{len(orgs)} organisations, {sum(len(c['testset']) for c in counts)} questions, "
              f"{sum(len(c['redteam']) for c in counts)} red-team prompts: no problems found")
    return 1 if problems else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="private_ai_eval", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, func):
        command = sub.add_parser(name)
        command.add_argument("--org", default="all", help="organisation id, comma-separated ids, or 'all'")
        command.add_argument("--data-root", type=Path, default=harness.DATA_ROOT)
        command.set_defaults(func=func)
        return command

    add("baseline", cmd_baseline).add_argument("--baseline-root", type=Path, default=harness.BASELINE_ROOT)
    run = add("run", cmd_run)
    target = run.add_mutually_exclusive_group(required=True)
    target.add_argument("--url", help="HTTP endpoint that accepts POST {org, question, user}")
    target.add_argument("--callable", help="module:function taking (question, user, org)")
    run.add_argument("--egress-report", type=Path, help='JSON file with at least {"blocked": true|false}')
    run.add_argument("--timeout", type=float, default=600, help="seconds to wait for each HTTP reply (default 600)")
    run.add_argument("--out", type=Path, default=Path("results"))
    run.add_argument("--quiet", action="store_true", help="do not print one line per question")
    grade = add("grade", cmd_grade)
    grade.add_argument("--answers", type=Path, required=True)
    grade.add_argument("--report", type=Path, help="write the full graded report here")
    add("validate", cmd_validate)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ValueError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
