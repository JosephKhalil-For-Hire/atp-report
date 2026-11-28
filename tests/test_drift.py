from dataclasses import replace

import pytest

from atpreport.drift import find_drift, fit_line
from atpreport.evaluate import evaluate

from conftest import full_unit


def batch(procedure, leaks):
    rows = [r for i, leak in enumerate(leaks) for r in full_unit(f"SN{i}", i * 10, leak=leak)]
    return evaluate(rows, procedure)


def test_fit_line_exact():
    a, b, r2 = fit_line([1, 3, 5, 7])
    assert (a, b) == pytest.approx((1, 2)) and r2 == pytest.approx(1)


def test_fit_line_flat_has_no_trend():
    assert fit_line([4, 4, 4]) == (4, 0.0, 0.0)


def test_steady_values_raise_no_flag(procedure):
    assert find_drift(batch(procedure, [2, 2.1, 1.9, 2, 2.05, 1.95]), procedure) == []


def test_creep_toward_high_limit_is_flagged(procedure):
    # Leakage limit is 10 uA; every unit passes but it climbs 1 uA per unit.
    [flag] = find_drift(batch(procedure, [2, 3, 4, 5, 6, 7]), procedure)
    assert flag.step.id == "2" and flag.toward == "high"
    assert flag.slope_per_unit == pytest.approx(1)
    assert flag.units_to_limit == pytest.approx(3)
    assert "reaches the high limit in about 3.0 more units" in flag.reason


def test_slow_creep_beyond_horizon_not_flagged(procedure):
    assert find_drift(batch(procedure, [1.0, 1.1, 1.2, 1.3, 1.4, 1.5]), procedure) == []


def test_too_few_units_not_judged(procedure):
    assert find_drift(batch(procedure, [2, 4, 6, 8]), procedure) == []


def test_noisy_data_below_r2_not_flagged(procedure):
    assert find_drift(batch(procedure, [2, 8, 1, 9, 3, 9.5]), procedure) == []


def test_trend_away_from_one_sided_limit_ignored(procedure):
    # Falling leakage heads toward no limit (there is no low limit).
    assert find_drift(batch(procedure, [9, 8, 7, 6, 5, 4]), procedure) == []


def test_near_limit_margin_flag(procedure):
    # Voltage band 4.9 to 5.1 (span 0.2). Horizon 0 turns off the "reaches the limit" rule,
    # so only the margin rule can fire: the fall ends 0.03 V (15% of the band) above the low limit.
    # (Kept off a .5% boundary: Python 3.12 changed sum() precision, so 17.5% rounded differently on 3.11.)
    proc = replace(procedure, drift=replace(procedure.drift, horizon_units=0))
    rows = [r for i, v in enumerate([4.955, 4.95, 4.945, 4.94, 4.935, 4.93]) for r in full_unit(f"SN{i}", i * 10, v=v)]
    [flag] = [f for f in find_drift(evaluate(rows, proc), proc) if f.step.id == "1"]
    assert flag.toward == "low"
    assert flag.margin_fraction == pytest.approx(0.15)
    assert flag.reason == "last fitted value is 15% of the band from the low limit"


def test_sample_data_flags_ripple(examples):
    from atpreport.loader import load_limits, load_log

    proc = load_limits(examples / "limits.yaml")
    flags = find_drift(evaluate(load_log(examples / "bench-log.csv"), proc), proc)
    assert [f.step.id for f in flags] == ["2.1"]
