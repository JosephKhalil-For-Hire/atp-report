"""PDF version of the report, built with ReportLab (pure Python, no browser needed)."""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .report_html import ReportData, fmt, limit_text

PASS = colors.HexColor("#1c6b3c")
FAIL = colors.HexColor("#a3221b")
HEAD = colors.HexColor("#eef1f4")
GRID = colors.HexColor("#d6dde3")


def _p(text: str, style) -> Paragraph:
    from html import escape

    return Paragraph(escape(text), style)


def _table(rows, widths, status_col: int | None = None) -> Table:
    t = Table(rows, colWidths=widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), HEAD),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.5, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]
    if status_col is not None:
        for r, row in enumerate(rows[1:], start=1):
            status = str(row[status_col]).split(" ")[0]
            style.append(("TEXTCOLOR", (status_col, r), (status_col, r), PASS if status == "PASS" else FAIL))
            style.append(("FONTNAME", (status_col, r), (status_col, r), "Helvetica-Bold"))
    t.setStyle(TableStyle(style))
    return t


def render_pdf(data: ReportData, path: str | Path) -> None:
    ss = getSampleStyleSheet()
    body, h1, h2, h3 = ss["BodyText"], ss["Title"], ss["Heading2"], ss["Heading4"]
    p = data.procedure
    passed = sum(1 for u in data.units if u.passed)
    story = [
        _p(p.title, h1),
        _p(f"Procedure revision {p.revision or 'not set'}. Generated {data.generated:%Y-%m-%d %H:%M} by atp-report {data.tool_version}.", body),
        _p(f"Units tested: {len(data.units)}. Passed: {passed}. Failed: {len(data.units) - passed}. Drift warnings: {len(data.drift)}.", body),
    ]
    if data.summary:
        story += [Spacer(1, 6), _p(data.summary, body), _p("AI-written summary. Check it against the tables.", ss["Italic"])]

    story.append(_p("Drift across units", h2))
    if not data.drift:
        story.append(_p("No step is trending toward a limit.", body))
    for f in data.drift:
        story.append(_p(
            f"Step {f.step.id} {f.step.name}: {f.reason}. Slope {f.slope_per_unit:+.3g} {f.step.units} per unit, "
            f"r² {f.r2:.2f}, limits {limit_text(f.step.low, f.step.high)} {f.step.units}.", body))

    story.append(_p("Unit records", h2))
    for u in data.units:
        trace = [
            ["Serial", u.serial, "Operator", u.operator or "not logged"],
            ["Station", u.station or "not logged", "Software version", u.software or "not logged"],
            ["Test date", f"{u.started:%Y-%m-%d %H:%M}", "Result", u.status],
        ]
        tt = Table(trace, colWidths=[1.1 * inch, 2.1 * inch, 1.3 * inch, 2.1 * inch])
        tt.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
            ("TEXTCOLOR", (3, 2), (3, 2), PASS if u.passed else FAIL),
            ("BOX", (0, 0), (-1, -1), 0.5, GRID),
        ]))
        rows = [["Step", "Measured", "Limits", "Units", "Result"]]
        for s in u.steps:
            retest = f" (attempt {s.attempts})" if s.attempts > 1 else ""
            rows.append([f"{s.limit.id} {s.limit.name}", fmt(s.value), limit_text(s.limit.low, s.limit.high), s.limit.units, s.status + retest])
        story.append(KeepTogether([
            _p(f"Serial {u.serial}", h3), tt, Spacer(1, 4),
            _table(rows, [2.5 * inch, 0.9 * inch, 1.3 * inch, 0.6 * inch, 1.3 * inch], status_col=4),
            Spacer(1, 10),
        ]))
    doc = SimpleDocTemplate(str(path), pagesize=letter, title=f"{p.title} report", leftMargin=0.7 * inch, rightMargin=0.7 * inch)
    doc.build(story)
