"""Self-contained HTML report: no external assets, every value escaped."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from html import escape

from .model import DriftFlag, Procedure, UnitResult


@dataclass(frozen=True)
class ReportData:
    procedure: Procedure
    units: list[UnitResult]
    drift: list[DriftFlag]
    generated: datetime
    tool_version: str
    summary: str = ""  # optional AI paragraph, already reviewed for the report


def fmt(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.4g}"


def limit_text(low: float | None, high: float | None) -> str:
    if low is not None and high is not None:
        return f"{fmt(low)} to {fmt(high)}"
    if low is not None:
        return f"≥ {fmt(low)}"
    return f"≤ {fmt(high)}"


def sparkline(flag: DriftFlag, width: int = 320, height: int = 90) -> str:
    """An SVG of the step's values across units, with the limit it trends toward."""
    lim = flag.step
    vals = list(flag.values)
    bounds = [v for v in (lim.low, lim.high) if v is not None]
    lo, hi = min(vals + bounds), max(vals + bounds)
    pad = (hi - lo) * 0.08 or 1.0
    lo, hi = lo - pad, hi + pad
    n = len(vals)

    def x(i: int) -> float:
        return 8 + i * (width - 16) / max(n - 1, 1)

    def y(v: float) -> float:
        return height - 6 - (v - lo) * (height - 12) / (hi - lo)

    pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(vals))
    lines = []
    for b in bounds:
        lines.append(f'<line x1="0" x2="{width}" y1="{y(b):.1f}" y2="{y(b):.1f}" class="lim"/>')
    dots = "".join(f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="2.5"/>' for i, v in enumerate(vals))
    label = f"{escape(lim.name)}: values across {n} units, trending toward the {flag.toward} limit"
    return (
        f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{label}">'
        + "".join(lines)
        + f'<polyline points="{pts}" class="trend"/>{dots}</svg>'
    )


CSS = """
:root{--ink:#16202a;--muted:#55616d;--line:#d6dde3;--pass:#1c6b3c;--pass-bg:#e5f3ea;--fail:#a3221b;--fail-bg:#fbe7e5;--warn:#8a5a00;--warn-bg:#fdf1d8}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,"Segoe UI",sans-serif;color:var(--ink);background:#f6f7f8}
main{max-width:980px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:20px;margin:40px 0 12px}h3{font-size:16px;margin:0}
.meta{color:var(--muted);margin:0}
.summary{display:flex;flex-wrap:wrap;gap:12px;margin:20px 0}
.card{background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px 16px;min-width:140px}
.card b{display:block;font-size:24px}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line)}
th,td{text-align:left;padding:6px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{background:#eef1f4;font-weight:600}td.num{font-variant-numeric:tabular-nums;text-align:right}
.st{font-weight:700;border-radius:4px;padding:1px 6px;font-size:13px;white-space:nowrap}
.PASS{color:var(--pass);background:var(--pass-bg)}.FAIL,.NOTRUN{color:var(--fail);background:var(--fail-bg)}
.unit{background:#fff;border:1px solid var(--line);border-radius:8px;padding:16px;margin-bottom:16px}
.unit header{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:10px}
dl.trace{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:4px 16px;margin:0 0 12px}
dl.trace dt{color:var(--muted);font-size:12px}dl.trace dd{margin:0;font-weight:600}
.drift{background:var(--warn-bg);border:1px solid #f0d9a6;border-radius:8px;padding:14px 16px;margin-bottom:12px}
.drift p{margin:6px 0}svg .lim{stroke:var(--fail);stroke-dasharray:4 3}svg .trend{fill:none;stroke:var(--warn);stroke-width:2}
svg circle{fill:var(--warn)}.ai{background:#fff;border-left:4px solid var(--muted);padding:10px 14px}
.ai small{color:var(--muted)}footer{color:var(--muted);font-size:13px;margin-top:40px}
@media print{body{background:#fff}.unit{break-inside:avoid}}
"""


def render_html(data: ReportData) -> str:
    p = data.procedure
    passed = sum(1 for u in data.units if u.passed)
    failed = len(data.units) - passed
    out = [
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        f"<title>{escape(p.title)} report</title><style>{CSS}</style></head><body><main>",
        f"<h1>{escape(p.title)}</h1>",
        f"<p class='meta'>Procedure revision {escape(p.revision or 'not set')} · generated {data.generated:%Y-%m-%d %H:%M} · atp-report {escape(data.tool_version)}</p>",
        "<div class='summary'>",
        f"<div class='card'>Units tested<b>{len(data.units)}</b></div>",
        f"<div class='card'>Passed<b>{passed}</b></div>",
        f"<div class='card'>Failed<b>{failed}</b></div>",
        f"<div class='card'>Drift warnings<b>{len(data.drift)}</b></div>",
        "</div>",
    ]
    if data.summary:
        out.append(
            f"<div class='ai'><p>{escape(data.summary)}</p><small>AI-written summary of the results below. Check it against the tables.</small></div>"
        )

    out.append("<h2>Drift across units</h2>")
    if not data.drift:
        out.append("<p>No step is trending toward a limit.</p>")
    for f in data.drift:
        out.append(
            "<div class='drift'>"
            f"<h3>Step {escape(f.step.id)}: {escape(f.step.name)}</h3>"
            f"<p>{escape(f.reason)}. Slope {f.slope_per_unit:+.3g} {escape(f.step.units)} per unit, r² {f.r2:.2f}, "
            f"limits {escape(limit_text(f.step.low, f.step.high))} {escape(f.step.units)}.</p>"
            f"{sparkline(f)}</div>"
        )

    out.append("<h2>Results by step</h2><table><thead><tr><th>Step</th><th>Limits</th>")
    out += [f"<th>{escape(u.serial)}</th>" for u in data.units]
    out.append("</tr></thead><tbody>")
    for limit in p.steps:
        out.append(f"<tr><th scope='row'>{escape(limit.id)} {escape(limit.name)}</th>"
                   f"<td>{escape(limit_text(limit.low, limit.high))} {escape(limit.units)}</td>")
        for u in data.units:
            s = next(s for s in u.steps if s.limit.id == limit.id)
            out.append(f"<td class='num'><span class='st {s.status.replace(' ', '')}'>{escape(fmt(s.value))}</span></td>")
        out.append("</tr>")
    out.append("</tbody></table>")

    out.append("<h2>Unit records</h2>")
    for u in data.units:
        out.append("<section class='unit'>")
        out.append(f"<header><h3>Serial {escape(u.serial)}</h3><span class='st {u.status}'>{u.status}</span></header>")
        out.append("<dl class='trace'>")
        for label, value in (
            ("Serial", u.serial),
            ("Operator", u.operator or "not logged"),
            ("Station", u.station or "not logged"),
            ("Software version", u.software or "not logged"),
            ("Test date", f"{u.started:%Y-%m-%d %H:%M}"),
            ("Procedure", f"{p.title} rev {p.revision or 'not set'}"),
        ):
            out.append(f"<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd></div>")
        out.append("</dl><table><thead><tr><th>Step</th><th>Measured</th><th>Limits</th><th>Units</th><th>Result</th></tr></thead><tbody>")
        for s in u.steps:
            retest = f" (attempt {s.attempts})" if s.attempts > 1 else ""
            out.append(
                f"<tr><td>{escape(s.limit.id)} {escape(s.limit.name)}</td><td class='num'>{escape(fmt(s.value))}</td>"
                f"<td>{escape(limit_text(s.limit.low, s.limit.high))}</td><td>{escape(s.limit.units)}</td>"
                f"<td><span class='st {s.status.replace(' ', '')}'>{s.status}</span>{escape(retest)}</td></tr>"
            )
        out.append("</tbody></table></section>")
    out.append("<footer>Made with atp-report from sample data. Limits come from the limits file; nothing is judged by the AI summary.</footer>")
    out.append("</main></body></html>")
    return "".join(out)
