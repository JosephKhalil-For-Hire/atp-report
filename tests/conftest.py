from datetime import datetime, timedelta
from pathlib import Path

import pytest

from atpreport.model import DriftSettings, Measurement, Procedure, StepLimit

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
T0 = datetime(2026, 1, 5, 9, 0)


@pytest.fixture
def procedure():
    return Procedure(
        title="Widget ATP",
        revision="A",
        steps=(
            StepLimit(id="1", name="Voltage", units="V", low=4.9, high=5.1),
            StepLimit(id="2", name="Leakage", units="uA", high=10),
            StepLimit(id="3", name="Gain", units="dB", low=20),
        ),
        drift=DriftSettings(min_units=5, horizon_units=10, warn_margin=0.2, min_r2=0.6),
    )


def m(serial, step, value, units, minutes=0, **extra):
    return Measurement(serial=serial, step=step, value=value, units=units, timestamp=T0 + timedelta(minutes=minutes), **extra)


def full_unit(serial, start, v=5.0, leak=2.0, gain=25.0, **extra):
    return [
        m(serial, "1", v, "V", start, **extra),
        m(serial, "2", leak, "uA", start + 1, **extra),
        m(serial, "3", gain, "dB", start + 2, **extra),
    ]


@pytest.fixture
def examples():
    return EXAMPLES
