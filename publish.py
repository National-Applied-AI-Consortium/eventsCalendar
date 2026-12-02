# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""The publishing job's decisions, run by .github/workflows/publish.yml after build.py.

    uv run publish.py check [--accept-drop] [--max-drop 0.10] [--record-to DIR] [--test-failure]
        Compare out/ with the record in published/. Prints whether to publish and why.
        Exits 1 if there are more than 10% fewer events than last published (the guardrail).
        With --record-to, writes the new record there, to be committed once published.
        In GitHub Actions it also sets the step output `publish` to true or false.
        --test-failure stops there on purpose, to test what a failed run does.

    uv run publish.py report --run-url URL [--problems FILE]
        Prints the text of the issue a failed run opens, from the problems the run wrote.
"""
from __future__ import annotations

import argparse
import os
import sys
from fractions import Fraction
from pathlib import Path

from naaic_events.publishing import MAX_DROP, TooFewEvents, decide, failure_report, write_record

TEST_FAILURE = ("This run was made to fail on purpose, as a test, by someone who ran the job "
                "by hand. Nothing is wrong with the website or the calendar.")

HERE = Path(__file__).resolve().parent
OUT, RECORD = HERE / "out", HERE / "published"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="decide whether out/ gets published")
    check.add_argument("--accept-drop", action="store_true", help="publish even with far fewer events")
    check.add_argument("--max-drop", type=Fraction, default=MAX_DROP, help="largest allowed drop, as a fraction")
    check.add_argument("--record-to", type=Path, help="write the new record to this folder")
    check.add_argument("--test-failure", action="store_true", help="fail on purpose, as a test")
    report = commands.add_parser("report", help="print the text of the failure issue")
    report.add_argument("--run-url", required=True)
    report.add_argument("--problems", type=Path, help="file with the problems the run wrote")
    args = parser.parse_args(argv)

    if args.command == "report":
        problems = args.problems.read_text() if args.problems and args.problems.exists() else ""
        print(failure_report(problems, args.run_url), end="")
        return 0

    if args.test_failure:
        print(f"Not published. {TEST_FAILURE}", file=sys.stderr)
        return 1
    try:
        decision = decide(OUT, RECORD, max_drop=args.max_drop, accept_drop=args.accept_drop)
    except TooFewEvents as e:
        print(f"Not published. {e}", file=sys.stderr)
        return 1
    print(("Publish: " if decision.publish else "Do not publish: ") + decision.reason)
    if decision.publish and args.record_to:
        write_record(OUT, args.record_to)
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a") as f:
            f.write(f"publish={'true' if decision.publish else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
