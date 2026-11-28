import json

import pytest

from atpreport.loader import InputError, load_limits, load_log

CSV_HEAD = "serial,step,value,units,timestamp\n"


def write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_csv_log_loads_with_optional_columns(tmp_path):
    p = write(tmp_path, "log.csv", "serial,step,value,units,timestamp,operator\nSN1,1,5.01,V,2026-01-05T09:00:00,Ana\n")
    [row] = load_log(p)
    assert (row.serial, row.step, row.value, row.units, row.operator) == ("SN1", "1", 5.01, "V", "Ana")
    assert row.station == ""


def test_csv_with_byte_order_mark_loads(tmp_path):
    p = tmp_path / "log.csv"
    p.write_bytes(("﻿" + CSV_HEAD + "SN1,1,5,V,2026-01-05T09:00:00\n").encode("utf-8"))
    assert load_log(p)[0].serial == "SN1"


def test_json_log_accepts_list_or_wrapped(tmp_path):
    row = {"serial": "SN1", "step": "1", "value": 5, "units": "V", "timestamp": "2026-01-05T09:00:00Z"}
    a = write(tmp_path, "a.json", json.dumps([row]))
    b = write(tmp_path, "b.json", json.dumps({"measurements": [row]}))
    assert load_log(a) == load_log(b)


@pytest.mark.parametrize(
    "text, message",
    [
        ("serial,step,value\nSN1,1,5\n", "missing column(s) units, timestamp"),
        (CSV_HEAD + "SN1,1,abc,V,2026-01-05T09:00:00\n", "line 2: value 'abc' is not a number"),
        (CSV_HEAD + "SN1,1,nan,V,2026-01-05T09:00:00\n", "not a finite number"),
        (CSV_HEAD + "SN1,1,5,V,yesterday\n", "is not ISO 8601"),
        (CSV_HEAD + "SN1,,5,V,2026-01-05T09:00:00\n", "line 2: missing step"),
        (CSV_HEAD, "no measurements"),
    ],
)
def test_bad_csv_rows_fail_with_location(tmp_path, text, message):
    p = write(tmp_path, "log.csv", text)
    with pytest.raises(InputError, match=message.replace("(", r"\(").replace(")", r"\)")):
        load_log(p)


def test_unsupported_log_type(tmp_path):
    with pytest.raises(InputError, match="unsupported log type"):
        load_log(write(tmp_path, "log.txt", "x"))


def test_missing_file():
    with pytest.raises(InputError, match="file not found"):
        load_log("nope.csv")


LIMITS = """
procedure: Widget ATP
revision: B
steps:
  - {id: "1", name: Voltage, units: V, low: 4.9, high: 5.1}
  - {id: "2", name: Leakage, units: uA, high: 10}
drift: {min_units: 6}
"""


def test_limits_load(tmp_path):
    proc = load_limits(write(tmp_path, "l.yaml", LIMITS))
    assert proc.title == "Widget ATP" and proc.revision == "B"
    assert [s.id for s in proc.steps] == ["1", "2"]
    assert proc.steps[1].low is None and proc.steps[1].high == 10
    assert proc.drift.min_units == 6 and proc.drift.horizon_units == 10


@pytest.mark.parametrize(
    "steps, message",
    [
        ('[{id: "1", name: V, units: V}]', "needs at least one of 'low' or 'high'"),
        ('[{id: "1", name: V, units: V, low: 5, high: 4}]', r"low \(5.0\) is above high \(4.0\)"),
        ('[{id: "1", name: V, units: V, high: 5}, {id: "1", name: W, units: V, high: 5}]', "duplicate step id"),
        ('[{id: "1", name: V, units: V, hgh: 5}]', "unknown key"),
        ('[{id: "1", units: V, high: 5}]', "missing 'name'"),
        ("[]", "non-empty list"),
    ],
)
def test_bad_limits_fail_fast(tmp_path, steps, message):
    with pytest.raises(InputError, match=message):
        load_limits(write(tmp_path, "l.yaml", f"steps: {steps}\n"))


def test_unknown_drift_key(tmp_path):
    text = 'steps: [{id: "1", name: V, units: V, high: 5}]\ndrift: {windw: 3}\n'
    with pytest.raises(InputError, match="drift: unknown key"):
        load_limits(write(tmp_path, "l.yaml", text))


def test_example_files_load(examples):
    proc = load_limits(examples / "limits.yaml")
    assert len(proc.steps) == 6
    assert len(load_log(examples / "bench-log.csv")) == len(load_log(examples / "bench-log.json")) == 49
