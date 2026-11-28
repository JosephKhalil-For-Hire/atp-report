"""Pass/fail per step and per unit."""
from __future__ import annotations

from collections import defaultdict

from .loader import InputError
from .model import Measurement, Procedure, StepResult, UnitResult


def _first_nonblank(values) -> str:
    for v in values:
        if v:
            return v
    return ""


def evaluate(measurements: list[Measurement], procedure: Procedure) -> list[UnitResult]:
    """Group measurements by unit and judge every step in the procedure.

    - A retested step uses its latest measurement; the attempt count is kept.
    - A step in the procedure with no measurement is NOT RUN, which fails the unit.
    - A measurement for a step the procedure doesn't define, or with the wrong units, is an input error.
    """
    by_unit: dict[str, list[Measurement]] = defaultdict(list)
    for m in measurements:
        limit = procedure.step(m.step)
        if limit is None:
            raise InputError(f"unit {m.serial}: step {m.step!r} is not in the limits file")
        if m.units != limit.units:
            raise InputError(f"unit {m.serial} step {m.step}: logged in {m.units!r}, limits are in {limit.units!r}")
        by_unit[m.serial].append(m)

    results = []
    for serial, rows in by_unit.items():
        rows.sort(key=lambda m: m.timestamp)
        steps = []
        for limit in procedure.steps:
            tries = [m for m in rows if m.step == limit.id]
            if not tries:
                steps.append(StepResult(limit=limit, value=None, passed=False, attempts=0))
                continue
            latest = tries[-1]
            steps.append(StepResult(limit=limit, value=latest.value, passed=limit.check(latest.value), attempts=len(tries)))
        results.append(
            UnitResult(
                serial=serial,
                steps=tuple(steps),
                operator=_first_nonblank(m.operator for m in rows),
                station=_first_nonblank(m.station for m in rows),
                software=_first_nonblank(m.software for m in rows),
                started=rows[0].timestamp,
                finished=rows[-1].timestamp,
            )
        )
    results.sort(key=lambda u: u.started)
    return results
