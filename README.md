# atp-report

Judge hardware bench logs against a limits file, spot units drifting toward a limit, and get a clean HTML and PDF acceptance test report.

![Sample ATP report: 8 units, 7 passed, 1 failed, with a drift warning on output ripple](docs/report-screenshot.png)
*The report from the sample data in [`examples/`](examples): eight units of a made-up 12 V power module. One unit fails its current-limit test, and the ripple on step 2.1 is creeping toward its limit even though every unit still passes.*

## The problem
On a test bench, each unit runs through an acceptance test procedure (ATP): measure a value, compare it with a limit, record pass or fail. The results usually end up in CSV files from the test station, and someone builds the report by hand in a spreadsheet. That's slow, it's easy to paste a wrong number, and nobody looks across units, so a value that creeps toward its limit over a production run only gets noticed when units start failing.

atp-report reads the raw bench logs and a limits file, then writes:
- **pass/fail per step and per unit**, including steps that were never measured (NOT RUN, which fails the unit) and retests (the latest attempt counts, and the attempt number is shown);
- **drift across units**: a straight-line trend for each step over the units in test order, flagged when it will cross a limit soon or is already close to one;
- **an HTML and a PDF report** with a traceability header on every unit: serial, operator, station, software version, test date and procedure revision.

## Run it
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e .[test]
atp-report examples/bench-log.csv --limits examples/limits.yaml --html report.html --pdf report.pdf
```
The console shows a one-line summary plus each failing unit and drift warning. The exit code is **0** when every unit passes, **1** when any unit fails, and **2** for bad input, so it drops straight into a CI or station script.

## Input
**Bench log**, CSV or JSON (a list, or `{"measurements": [...]}`), one row per measurement:

| Column | Required | Example |
|---|---|---|
| `serial`, `step`, `value`, `units`, `timestamp` (ISO 8601) | yes | `PM12-0007, 4.1, 5.86, A, 2026-03-03T10:42:00` |
| `operator`, `station`, `software` | no | `M. Chen, BENCH-B, atp-seq 2.4.0` |

Several log files can be passed at once (for example, one per station).

**Limits file**, YAML:
```yaml
procedure: PM-12 Power Module Acceptance Test
revision: C
steps:
  - {id: "1.1", name: "Output voltage, no load", units: V, low: 11.88, high: 12.12}
  - {id: "2.1", name: "Output ripple", units: mV, high: 50}        # one-sided limits are fine
drift:
  min_units: 5        # don't judge a trend on fewer units
  horizon_units: 10   # warn if the trend line hits a limit within this many more units
  warn_margin: 0.2    # or if the last fitted value is within 20% of the band from the limit
  min_r2: 0.6         # ignore noisy, weak trends
```
Limits are inclusive. Bad input stops with a message that names the file and the line, item or step: a missing column, a value that isn't a number, a timestamp that isn't ISO 8601, a step that isn't in the limits file, units that don't match (logged in mV, limit in V), an unknown key in the limits file, low above high, or duplicate step IDs.

## How drift is judged
For each step, take every unit's final value in test order and fit a least-squares line. Skip it if there are too few units or the fit is weak (r² below `min_r2`). If the line heads toward a limit, flag it when it will reach that limit within `horizon_units` more units, or when its last point is already within `warn_margin` of the band. Each warning shows the slope per unit, the r², the reason, and a small chart of the values with the limit line. The method is deliberately simple so a reviewer can check it by hand.

## Optional AI summary (off by default)
`--ai-summary` adds one short paragraph at the top of the report, written by Claude from the computed results only. It sees step names, limits, failures and drift findings. It never sees the raw log or anyone's name (a test checks this). It needs `pip install -e .[ai]` and an `ANTHROPIC_API_KEY`. The paragraph is labeled as AI-written, and the pass/fail decisions never depend on it. Don't turn it on for real test data unless your company allows that data to leave the building. Without the package or a key, the report is written anyway, with a warning.

## How it's built
- `loader.py`: reads and validates logs and limits into dataclasses (`model.py`).
- `evaluate.py`: groups by unit, applies limits, handles retests and missing steps.
- `drift.py`: least-squares trend per step and the warning rules.
- `report_html.py`: a self-contained HTML report (no external assets, every value escaped), with inline SVG charts.
- `report_pdf.py`: the same report as a PDF, using ReportLab (pure Python, no browser needed).
- `summary.py`: the optional AI paragraph. `cli.py`: the command line and exit codes.

57 tests cover input validation, pass/fail rules (inclusive limits, one-sided limits, retests by timestamp), the drift math and both of its rules, HTML escaping, the PDF, the AI digest, and the CLI exit codes. CI runs them on Ubuntu and Windows with Python 3.11 to 3.13, then builds the sample report and uploads it.

All data here is made up. `examples/make_sample.py` regenerates it with a fixed seed.

## License
MIT
