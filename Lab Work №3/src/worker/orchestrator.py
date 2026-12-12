from ..domain.models import GradingStatus, MetricCriterion, RunReport, TestCriterion
from ..ports import (JobNotFoundError, JobReader, MetricMeasurer, PlagiarismTaskPublisher, ResultWriter, RunnerError, TestRunner)
from .score_calculator import ScoreCalculator


def _of_type(criteria, kind):
    return [c for c in criteria if isinstance(c, kind)]


class Orchestrator:
    """Сценарий проверки: загрузить -> запустить -> оценить -> сохранить -> плагиат"""

    def __init__(self, jobs: JobReader, results: ResultWriter, tests: TestRunner, metrics: MetricMeasurer, score: ScoreCalculator, plagiarism: PlagiarismTaskPublisher):
        self._jobs, self._results = jobs, results
        self._tests, self._metrics = tests, metrics
        self._score, self._plagiarism = score, plagiarism

    def process(self, submission_id: int) -> None:
        job = self._jobs.get_submission_with_tests(submission_id)
        if job is None:
            raise JobNotFoundError(submission_id)
        self._results.update_status(submission_id, GradingStatus.RUNNING)
        
        tests = _of_type(job.criteria, TestCriterion)
        metric_names = {c.metric for c in _of_type(job.criteria, MetricCriterion)}
        
        try:
            test_results = self._tests.run(job.source_code, tests)
        except RunnerError as e:
            self._results.mark_failed(submission_id, str(e))
            return

        report = RunReport(test_results, self._metrics.measure(job.source_code, metric_names))
        score = self._score.calculate(job.criteria, report)

        self._results.save_result(submission_id, report, score)
        self._plagiarism.publish_plagiarism(submission_id)
