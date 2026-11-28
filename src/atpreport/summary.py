"""Optional AI summary paragraph. Off unless the user passes --ai-summary.

It sends only the computed results (step names, limits, pass/fail counts, drift findings) to the
Claude API, never the raw log file. Even so, don't use it on real test data unless your company
allows that data to leave the building.
"""
from __future__ import annotations

import json

from .model import DriftFlag, Procedure, UnitResult

MODEL = "claude-opus-5-5"

PROMPT = """You write the summary paragraph at the top of a hardware acceptance test report.
Using only the JSON results below, write one plain paragraph of at most 90 words for a test engineer:
how many units passed and failed, which steps failed and on which serials, and any drift warning.
Don't speculate about causes, don't add numbers that aren't in the data, no headings or lists.

{data}"""


def results_digest(procedure: Procedure, units: list[UnitResult], drift: list[DriftFlag]) -> dict:
    return {
        "procedure": procedure.title,
        "revision": procedure.revision,
        "units_tested": len(units),
        "units_passed": sum(u.passed for u in units),
        "failures": [
            {"serial": u.serial, "step": s.limit.id, "name": s.limit.name, "status": s.status,
             "value": s.value, "low": s.limit.low, "high": s.limit.high, "units": s.limit.units}
            for u in units for s in u.steps if not s.passed
        ],
        "drift": [{"step": f.step.id, "name": f.step.name, "toward": f.toward, "finding": f.reason} for f in drift],
    }


def ai_summary(procedure: Procedure, units: list[UnitResult], drift: list[DriftFlag]) -> str:
    try:
        import anthropic
    except ImportError:
        raise RuntimeError("the AI summary needs the optional extra: pip install -e .[ai]") from None

    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY (or an `ant auth login` profile)
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=2000,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": PROMPT.format(data=json.dumps(results_digest(procedure, units, drift), indent=1))}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("the model declined to write a summary; the report was made without one")
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise RuntimeError("the model returned no summary text")
    return text
