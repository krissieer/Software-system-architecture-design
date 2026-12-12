from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol


class GradingStatus(str, Enum):
    QUEUED = "QUEUED"      # API сохранил отправку и поставил задачу
    RUNNING = "RUNNING"    # воркер взял задачу в работу
    GRADED = "GRADED"
    FAILED = "FAILED"


@dataclass
class RunReport:
    """Протокол прогона: результат каждого теста и значения метрик"""
    tests: dict[int, bool] = field(default_factory=dict)      # id критерия -> прошёл
    metrics: dict[str, float] = field(default_factory=dict)   # имя метрики -> значение


class Criterion(Protocol):
    """Критерий оценки. Новый вид критерия = новый класс с этими членами"""
    id: int
    weight: float
    def score(self, report: RunReport) -> float:
        """Доля выполнения критерия от 0.0 до 1.0."""


@dataclass(frozen=True)
class TestCriterion:
    id: int
    weight: float
    stdin: str
    expected_stdout: str

    def score(self, report: RunReport) -> float:
        return 1.0 if report.tests.get(self.id, False) else 0.0


@dataclass(frozen=True)
class MetricCriterion:
    id: int
    weight: float
    metric: str
    max_value: float

    def score(self, report: RunReport) -> float:
        value = report.metrics.get(self.metric)
        return 1.0 if value is not None and value <= self.max_value else 0.0


@dataclass
class GradingJob:
    """Всё, что нужно воркеру для проверки одной отправки"""
    submission_id: int
    source_code: str 
    criteria: list[Criterion] = field(default_factory=list)
    status: GradingStatus = GradingStatus.QUEUED
    score: float | None = None
    report: RunReport | None = None
