from collections import deque
from ..domain.models import GradingJob, GradingStatus, RunReport


class InMemoryJobRepository:
    """JobRepository: реализует и JobReader, и ResultWriter"""

    def __init__(self):
        self._jobs: dict[int, GradingJob] = {}

    def add(self, job: GradingJob) -> None:  # имитация записи, сделанной API
        self._jobs[job.submission_id] = job

    def get(self, submission_id: int) -> GradingJob:
        return self._jobs[submission_id]

    def get_submission_with_tests(self, submission_id: int) -> GradingJob | None:
        return self._jobs.get(submission_id)

    def update_status(self, submission_id: int, status: GradingStatus) -> None:
        self._jobs[submission_id].status = status

    def save_result(self, submission_id: int, report: RunReport, score: float) -> None:
        job = self._jobs[submission_id]
        job.report, job.score, job.status = report, score, GradingStatus.GRADED

    def mark_failed(self, submission_id: int, reason: str) -> None:
        self._jobs[submission_id].status = GradingStatus.FAILED


class InMemoryQueue:
    """Заменяет Redis. publish_grading вызывает API Container, воркер только читает"""

    def __init__(self):
        self.grading: deque[int] = deque()
        self.plagiarism: deque[int] = deque()
        self.acked: list[int] = []
        self.dead_letter: list[int] = []

    def publish_grading(self, submission_id: int) -> None:
        self.grading.append(submission_id)

    def pop_grading(self) -> int | None:
        return self.grading.popleft() if self.grading else None

    def ack_grading(self, submission_id: int) -> None:
        self.acked.append(submission_id)

    def send_to_dead_letter(self, submission_id: int) -> None:
        self.dead_letter.append(submission_id)

    def publish_plagiarism(self, submission_id: int) -> None:
        self.plagiarism.append(submission_id)
