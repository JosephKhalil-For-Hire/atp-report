"""Plain data types shared by every module."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Measurement:
    """One row of a bench log."""

    serial: str
    step: str
    value: float
    units: str
    timestamp: datetime
    operator: str = ""
    station: str = ""
    software: str = ""


@dataclass(frozen=True)
class StepLimit:
    """Pass band for one procedure step. Either bound may be None (one-sided)."""

    id: str
    name: str
    units: str
    low: float | None = None
    high: float | None = None
    nominal: float | None = None

    def check(self, value: float) -> bool:
        if self.low is not None and value < self.low:
            return False
        if self.high is not None and value > self.high:
            return False
        return True

    @property
    def span(self) -> float | None:
        if self.low is None or self.high is None:
            return None
        return self.high - self.low


@dataclass(frozen=True)
class DriftSettings:
    min_units: int = 5
    horizon_units: int = 10
    warn_margin: float = 0.2
    min_r2: float = 0.5


@dataclass(frozen=True)
class Procedure:
    title: str
    revision: str
    steps: tuple[StepLimit, ...]
    drift: DriftSettings = field(default_factory=DriftSettings)

    def step(self, step_id: str) -> StepLimit | None:
        for s in self.steps:
            if s.id == step_id:
                return s
        return None


@dataclass(frozen=True)
class StepResult:
    limit: StepLimit
    value: float | None  # None: the step was never measured on this unit
    passed: bool
    attempts: int = 0  # how many times it was measured (retests > 1)

    @property
    def status(self) -> str:
        if self.value is None:
            return "NOT RUN"
        return "PASS" if self.passed else "FAIL"


@dataclass(frozen=True)
class UnitResult:
    serial: str
    steps: tuple[StepResult, ...]
    operator: str
    station: str
    software: str
    started: datetime
    finished: datetime

    @property
    def passed(self) -> bool:
        return all(s.passed for s in self.steps)

    @property
    def status(self) -> str:
        return "PASS" if self.passed else "FAIL"


@dataclass(frozen=True)
class DriftFlag:
    step: StepLimit
    toward: str  # "low" or "high"
    slope_per_unit: float
    r2: float
    last_fitted: float
    margin_fraction: float | None  # distance to the limit / limit span, at the last unit
    units_to_limit: float | None  # projected units until the fitted line crosses the limit
    serials: tuple[str, ...]
    values: tuple[float, ...]
    reason: str
