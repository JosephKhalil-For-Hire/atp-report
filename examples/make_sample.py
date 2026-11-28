"""Regenerate the made-up sample logs: python examples/make_sample.py

8 units of a fictional power module. Built in on purpose:
- ripple (step 2.1) creeps up unit by unit toward its 50 mV limit while every unit still passes;
- unit PM12-0006 fails efficiency once, then passes on a retest;
- unit PM12-0007 fails the current limit trip point.
"""
import csv
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
rng = random.Random(1203)
start = datetime(2026, 3, 2, 8, 30)
rows = []
for i in range(8):
    serial = f"PM12-{i + 1:04d}"
    t = start + timedelta(hours=2 * i + (14 if i >= 4 else 0))
    station = "BENCH-A" if i % 2 == 0 else "BENCH-B"
    operator = ["J. Rivera", "M. Chen"][i // 4]
    software = "atp-seq 2.3.1" if i < 6 else "atp-seq 2.4.0"
    values = [
        ("1.1", round(12.0 + rng.gauss(0, 0.02), 3), "V"),
        ("1.2", round(11.95 + rng.gauss(0, 0.025), 3), "V"),
        ("2.1", round(31 + 2.3 * i + rng.gauss(0, 0.6), 1), "mV"),
        ("3.1", round(90.5 + rng.gauss(0, 0.4), 2), "%"),
        ("4.1", round(5.5 + rng.gauss(0, 0.05), 3), "A"),
        ("5.1", round(450 + rng.gauss(0, 60)), "MOhm"),
    ]
    if serial == "PM12-0006":
        values.insert(3, ("3.1", 87.4, "%"))  # first try fails, the later 3.1 row is the retest
    if serial == "PM12-0007":
        values[4] = ("4.1", 5.86, "A")
    for n, (step, value, units) in enumerate(values):
        rows.append({
            "serial": serial, "step": step, "value": value, "units": units,
            "timestamp": (t + timedelta(minutes=3 * n)).isoformat(timespec="seconds"),
            "operator": operator, "station": station, "software": software,
        })

cols = ["serial", "step", "value", "units", "timestamp", "operator", "station", "software"]
with (HERE / "bench-log.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    w.writerows(rows)
(HERE / "bench-log.json").write_text(json.dumps({"measurements": rows}, indent=1), encoding="utf-8")
print(f"wrote {len(rows)} rows")
