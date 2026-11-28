"""Command line: atp-report LOG LIMITS [--html out.html] [--pdf out.pdf] [--ai-summary]

Exit codes: 0 every unit passed, 1 at least one unit failed, 2 bad input.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import __version__
from .drift import find_drift
from .evaluate import evaluate
from .loader import InputError, load_limits, load_log
from .report_html import ReportData, render_html


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="atp-report", description="Judge bench logs against limits and write an ATP report.")
    ap.add_argument("log", nargs="+", help="bench log(s): .csv or .json")
    ap.add_argument("--limits", required=True, help="limits file (.yaml)")
    ap.add_argument("--html", help="write the HTML report here")
    ap.add_argument("--pdf", help="write the PDF report here")
    ap.add_argument("--ai-summary", action="store_true", help="add an AI-written summary paragraph (sends computed results to the Claude API; off by default)")
    ap.add_argument("--version", action="version", version=f"atp-report {__version__}")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        procedure = load_limits(args.limits)
        measurements = [m for path in args.log for m in load_log(path)]
        units = evaluate(measurements, procedure)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    drift = find_drift(units, procedure)

    summary = ""
    if args.ai_summary:
        from .summary import ai_summary

        try:
            summary = ai_summary(procedure, units, drift)
        except Exception as e:  # the report is still useful without the summary
            print(f"warning: no AI summary ({e})", file=sys.stderr)

    data = ReportData(procedure=procedure, units=units, drift=drift, generated=datetime.now(), tool_version=__version__, summary=summary)
    if args.html:
        Path(args.html).write_text(render_html(data), encoding="utf-8")
    if args.pdf:
        from .report_pdf import render_pdf

        render_pdf(data, args.pdf)

    failed = [u for u in units if not u.passed]
    print(f"{procedure.title}: {len(units)} units, {len(units) - len(failed)} passed, {len(failed)} failed, {len(drift)} drift warning(s)")
    for u in failed:
        bad = ", ".join(f"{s.limit.id} {s.status}" for s in u.steps if not s.passed)
        print(f"  FAIL {u.serial}: {bad}")
    for f in drift:
        print(f"  DRIFT step {f.step.id} ({f.step.name}): {f.reason}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
