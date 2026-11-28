"""Drift across units: flag a step whose values trend toward a limit while still passing.

Method, kept simple so a reviewer can check it by hand:
1. For each step, take every unit's final value in test order (units sorted by start time).
2. Fit a least-squares line value = a + b * unit_index.
3. Ignore weak trends: fewer than `min_units` points, or r² below `min_r2`.
4. The trend heads toward the high limit if b > 0, the low limit if b < 0.
5. Flag it when the fitted line will cross that limit within `horizon_units` more units,
   or the last fitted value is already within `warn_margin` of the limit span.
"""
from __future__ import annotations

from .model import DriftFlag, Procedure, UnitResult


def fit_line(values: list[float]) -> tuple[float, float, float]:
    """Return (intercept, slope, r²) for values against 0..n-1."""
    n = len(values)
    if n < 2:
        raise ValueError("need at least two points")
    xs = range(n)
    mean_x = (n - 1) / 2
    mean_y = sum(values) / n
    sxx = sum((x - mean_x) ** 2 for x in xs)
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, values))
    slope = sxy / sxx
    intercept = mean_y - slope * mean_x
    ss_tot = sum((y - mean_y) ** 2 for y in values)
    if ss_tot == 0:
        return intercept, 0.0, 0.0
    ss_res = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, values))
    return intercept, slope, 1 - ss_res / ss_tot


def find_drift(units: list[UnitResult], procedure: Procedure) -> list[DriftFlag]:
    settings = procedure.drift
    ordered = sorted(units, key=lambda u: u.started)
    flags = []
    for limit in procedure.steps:
        points = [(u.serial, s.value) for u in ordered for s in u.steps if s.limit.id == limit.id and s.value is not None]
        if len(points) < settings.min_units:
            continue
        serials = tuple(p[0] for p in points)
        values = tuple(p[1] for p in points)
        intercept, slope, r2 = fit_line(list(values))
        if slope == 0 or r2 < settings.min_r2:
            continue
        toward = "high" if slope > 0 else "low"
        bound = limit.high if toward == "high" else limit.low
        if bound is None:
            continue
        last_fitted = intercept + slope * (len(values) - 1)
        distance = (bound - last_fitted) if toward == "high" else (last_fitted - bound)
        units_to_limit = distance / abs(slope)
        span = limit.span
        margin = distance / span if span else None
        reasons = []
        if 0 <= units_to_limit <= settings.horizon_units:
            reasons.append(f"trend reaches the {toward} limit in about {units_to_limit:.1f} more units")
        if units_to_limit < 0:
            reasons.append(f"trend line is already past the {toward} limit")
        if margin is not None and 0 <= margin <= settings.warn_margin:
            reasons.append(f"last fitted value is {margin:.0%} of the band from the {toward} limit")
        if not reasons:
            continue
        flags.append(
            DriftFlag(
                step=limit,
                toward=toward,
                slope_per_unit=slope,
                r2=r2,
                last_fitted=last_fitted,
                margin_fraction=margin,
                units_to_limit=units_to_limit,
                serials=serials,
                values=values,
                reason="; ".join(reasons),
            )
        )
    return flags
