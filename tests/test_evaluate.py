import pytest

from atpreport.evaluate import evaluate
from atpreport.loader import InputError
from atpreport.model import StepLimit

from conftest import full_unit, m


def test_all_in_band_passes(procedure):
    [u] = evaluate(full_unit("SN1", 0), procedure)
    assert u.passed and u.status == "PASS"
    assert [s.status for s in u.steps] == ["PASS", "PASS", "PASS"]


@pytest.mark.parametrize("value, ok", [(4.9, True), (5.1, True), (4.8999, False), (5.1001, False)])
def test_limits_are_inclusive(value, ok):
    assert StepLimit(id="1", name="V", units="V", low=4.9, high=5.1).check(value) is ok


def test_one_sided_limits():
    assert StepLimit(id="2", name="L", units="uA", high=10).check(-1000)
    assert not StepLimit(id="3", name="G", units="dB", low=20).check(19.99)


def test_out_of_band_fails_the_unit(procedure):
    [u] = evaluate(full_unit("SN1", 0, leak=12), procedure)
    assert not u.passed
    assert [s.status for s in u.steps] == ["PASS", "FAIL", "PASS"]


def test_missing_step_is_not_run_and_fails(procedure):
    rows = full_unit("SN1", 0)[:2]
    [u] = evaluate(rows, procedure)
    assert u.steps[2].status == "NOT RUN" and u.steps[2].value is None
    assert not u.passed


def test_retest_uses_latest_attempt(procedure):
    rows = full_unit("SN1", 0, gain=18) + [m("SN1", "3", 22, "dB", 10)]
    [u] = evaluate(rows, procedure)
    gain = u.steps[2]
    assert gain.value == 22 and gain.passed and gain.attempts == 2


def test_latest_is_by_timestamp_not_file_order(procedure):
    rows = [m("SN1", "3", 22, "dB", 10)] + full_unit("SN1", 0, gain=18)
    [u] = evaluate(rows, procedure)
    assert u.steps[2].value == 22


def test_unknown_step_is_an_input_error(procedure):
    with pytest.raises(InputError, match="step '9' is not in the limits file"):
        evaluate([m("SN1", "9", 1, "V")], procedure)


def test_wrong_units_is_an_input_error(procedure):
    with pytest.raises(InputError, match="logged in 'mV', limits are in 'V'"):
        evaluate([m("SN1", "1", 5000, "mV")], procedure)


def test_traceability_fields_and_order(procedure):
    rows = full_unit("SN2", 60, operator="Bo", station="B2", software="1.4") + full_unit("SN1", 0, operator="Al")
    units = evaluate(rows, procedure)
    assert [u.serial for u in units] == ["SN1", "SN2"]
    assert (units[1].operator, units[1].station, units[1].software) == ("Bo", "B2", "1.4")
    assert units[0].station == ""
    assert units[1].started < units[1].finished
