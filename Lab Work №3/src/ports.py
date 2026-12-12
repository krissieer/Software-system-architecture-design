from typing import Protocol
from .domain.models import GradingJob, GradingStatus, RunReport, TestCriterion


class RunnerError(Exception):
    """Контейнер Runner недоступен или упал"""


class JobNotFoundError(Exception):
    """В очереди есть задача, а отправки в базе нет."""


class GradingTaskSource(Protocol):
    def pop_grading(self) -> int | None:
        """Возвращает id отправки или None, если очередь пуста."""

    def ack_grading(self, submission_id: int) -> None:
        """Подтверждает, что задача обработана."""


class DeadLetterPublisher(Protocol):
    def send_to_dead_letter(self, submission_id: int) -> None: ...


class JobReader(Protocol):
    def get_submission_with_tests(self, submission_id: int) -> GradingJob | None: ...


class ResultWriter(Protocol):
    def update_status(self, submission_id: int, status: GradingStatus) -> None: ...
    def save_result(self, submission_id: int, report: RunReport, score: float) -> None: ...
    def mark_failed(self, submission_id: int, reason: str) -> None: ...


class TestRunner(Protocol):
    def run(self, source: str, tests: list[TestCriterion]) -> dict[int, bool]:
        """Возвращает результат для тестов"""


class MetricMeasurer(Protocol):
    def measure(self, source: str, names: set[str]) -> dict[str, float]: ...


class PlagiarismTaskPublisher(Protocol):
    def publish_plagiarism(self, submission_id: int) -> None: ...
