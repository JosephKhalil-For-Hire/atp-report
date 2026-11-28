"""Read bench logs (CSV or JSON) and the limits file (YAML). Bad input fails fast with a clear message."""
from __future__ import annotations

import csv
import json
import math
from datetime import datetime
from pathlib import Path

import yaml

from .model import DriftSettings, Measurement, Procedure, StepLimit

REQUIRED_COLUMNS = ("serial", "step", "value", "units", "timestamp")
OPTIONAL_COLUMNS = ("operator", "station", "software")


class InputError(ValueError):
    """Raised for any problem in a log or limits file. The message names the file and the row or step."""


def _parse_time(text: str, where: str) -> datetime:
    try:
        return datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
    except ValueError:
        raise InputError(f"{where}: timestamp {text!r} is not ISO 8601 (for example 2026-03-04T09:15:00)") from None


def _parse_value(text, where: str) -> float:
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise InputError(f"{where}: value {text!r} is not a number") from None
    if math.isnan(value) or math.isinf(value):
        raise InputError(f"{where}: value {text!r} is not a finite number")
    return value


def _row_to_measurement(row: dict, where: str) -> Measurement:
    missing = [c for c in REQUIRED_COLUMNS if str(row.get(c, "")).strip() == ""]
    if missing:
        raise InputError(f"{where}: missing {', '.join(missing)}")
    return Measurement(
        serial=str(row["serial"]).strip(),
        step=str(row["step"]).strip(),
        value=_parse_value(row["value"], where),
        units=str(row["units"]).strip(),
        timestamp=_parse_time(row["timestamp"], where),
        **{c: str(row.get(c) or "").strip() for c in OPTIONAL_COLUMNS},
    )


def load_log(path: str | Path) -> list[Measurement]:
    """Load a bench log. CSV needs a header row; JSON is a list of objects (or {"measurements": [...]})."""
    path = Path(path)
    if not path.exists():
        raise InputError(f"{path}: file not found")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [h.strip() for h in (reader.fieldnames or [])]
            absent = [c for c in REQUIRED_COLUMNS if c not in header]
            if absent:
                raise InputError(f"{path}: header is missing column(s) {', '.join(absent)}")
            rows = [({k.strip(): v for k, v in r.items() if k}, f"{path} line {i}") for i, r in enumerate(reader, start=2)]
    elif suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("measurements")
        if not isinstance(data, list):
            raise InputError(f"{path}: expected a list of measurements (or an object with a 'measurements' list)")
        rows = [(r, f"{path} item {i}") for i, r in enumerate(data)]
        for r, where in rows:
            if not isinstance(r, dict):
                raise InputError(f"{where}: expected an object")
    else:
        raise InputError(f"{path}: unsupported log type {suffix!r} (use .csv or .json)")
    measurements = [_row_to_measurement(r, where) for r, where in rows]
    if not measurements:
        raise InputError(f"{path}: no measurements")
    return measurements


def _opt_float(spec: dict, key: str, where: str) -> float | None:
    if spec.get(key) is None:
        return None
    return _parse_value(spec[key], f"{where} {key}")


STEP_KEYS = {"id", "name", "units", "low", "high", "nominal"}
DRIFT_KEYS = {"min_units", "horizon_units", "warn_margin", "min_r2"}


def load_limits(path: str | Path) -> Procedure:
    path = Path(path)
    if not path.exists():
        raise InputError(f"{path}: file not found")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise InputError(f"{path}: expected a mapping at the top level")
    specs = data.get("steps")
    if not isinstance(specs, list) or not specs:
        raise InputError(f"{path}: 'steps' must be a non-empty list")
    steps: list[StepLimit] = []
    seen: set[str] = set()
    for i, spec in enumerate(specs):
        where = f"{path} step {i + 1}"
        if not isinstance(spec, dict):
            raise InputError(f"{where}: expected a mapping")
        unknown = set(spec) - STEP_KEYS
        if unknown:
            raise InputError(f"{where}: unknown key(s) {', '.join(sorted(unknown))}")
        for key in ("id", "name", "units"):
            if str(spec.get(key, "")).strip() == "":
                raise InputError(f"{where}: missing '{key}'")
        step_id = str(spec["id"]).strip()
        where = f"{path} step {step_id}"
        if step_id in seen:
            raise InputError(f"{where}: duplicate step id")
        seen.add(step_id)
        low, high = _opt_float(spec, "low", where), _opt_float(spec, "high", where)
        if low is None and high is None:
            raise InputError(f"{where}: needs at least one of 'low' or 'high'")
        if low is not None and high is not None and low > high:
            raise InputError(f"{where}: low ({low}) is above high ({high})")
        steps.append(
            StepLimit(
                id=step_id,
                name=str(spec["name"]).strip(),
                units=str(spec["units"]).strip(),
                low=low,
                high=high,
                nominal=_opt_float(spec, "nominal", where),
            )
        )
    drift_spec = data.get("drift") or {}
    unknown = set(drift_spec) - DRIFT_KEYS
    if unknown:
        raise InputError(f"{path} drift: unknown key(s) {', '.join(sorted(unknown))}")
    drift = DriftSettings(**{k: type(getattr(DriftSettings(), k))(v) for k, v in drift_spec.items()})
    if drift.min_units < 3:
        raise InputError(f"{path} drift: min_units must be at least 3")
    return Procedure(
        title=str(data.get("procedure", "Acceptance test")).strip(),
        revision=str(data.get("revision", "")).strip(),
        steps=tuple(steps),
        drift=drift,
    )
