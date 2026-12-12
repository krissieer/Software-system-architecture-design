import unittest

from src.domain.models import (GradingJob, GradingStatus, MetricCriterion, RunReport, TestCriterion)
from src.infra.in_memory import InMemoryJobRepository, InMemoryQueue
from src.infra.subprocess_runner import SubprocessRunner
from src.ports import RunnerError
from src.worker.job_consumer import JobConsumer
from src.worker.metric_calculator import MetricCalculator
from src.worker.orchestrator import Orchestrator
from src.worker.score_calculator import ScoreCalculator

GOOD = "a, b = map(int, input().split())\nprint(a + b)\n"  # правильное решение
BAD = "print(0)\n"                                          # неправильное решение
LOOP = "while True: pass\n"  
TESTS = [TestCriterion(1, 40, "1 2", "3"), TestCriterion(2, 40, "10 5", "15")]
CRITERIA = TESTS + [MetricCriterion(3, 20, "loc", 5)] #критерий - не больше 5 непустых строк


class RecordingRepository(InMemoryJobRepository):
    """Запоминает, какие статусы проходила отправка"""
    def __init__(self):
        super().__init__()
        self.history: list[GradingStatus] = []

    def update_status(self, submission_id, status):
        self.history.append(status)
        super().update_status(submission_id, status)

    def save_result(self, submission_id, report, score):
        self.history.append(GradingStatus.GRADED)
        super().save_result(submission_id, report, score)

    def mark_failed(self, submission_id, reason):
        self.history.append(GradingStatus.FAILED)
        super().mark_failed(submission_id, reason)


class ScriptedRunner:
    """Подставляется вместо SubprocessRunner без изменения Orchestrator (LSP)"""
    def __init__(self, passed=True, fail=False):
        self.passed, self.fail = passed, fail

    def run(self, source, tests):
        if self.fail:
            raise RunnerError("docker down")
        return {t.id: self.passed for t in tests}


def build(source, runner=None, criteria=None, task_id=1, with_job=True):
    """Собирает воркер на подменных частях; задачу в очередь кладёт API Container"""
    repo, queue = RecordingRepository(), InMemoryQueue()
    
    if with_job:
        repo.add(GradingJob(1, source, criteria or CRITERIA))
    
    queue.publish_grading(task_id)              
    orch = Orchestrator(repo, repo, runner or SubprocessRunner(), MetricCalculator(), ScoreCalculator(), queue)
    return repo, queue, JobConsumer(queue, queue, orch)

def show(title, repo, queue, submission_id=1):
    """Печатает итог проверки"""
    print(f"\n--- {title} ---")
    try:
        job = repo.get(submission_id)
    except KeyError:    # отправки нет в хранилище
        job = None
    if job:
        print("Статус:", job.status.value)
        print("Оценка:", job.score)
        print("Тесты:", job.report.tests if job.report else "—")
        print("Метрики:", job.report.metrics if job.report else "—")
    print("Путь статусов:", [s.value for s in repo.history])
    print("В очереди на плагиат:", list(queue.plagiarism))
    print("Подтверждено:", queue.acked, "| dead-letter:", queue.dead_letter)


class GradingFlowTest(unittest.TestCase):
    def test_01_grading_scenarios(self):
        """Три решения студента: верное, неверное и с бесконечным циклом."""
        scenarios = [
            ("Верное решение", GOOD, None, 100.0, {1: True, 2: True}),
            ("Неверное решение", BAD, None, 20.0, {1: False, 2: False}),
            ("Бесконечный цикл", LOOP, SubprocessRunner(timeout_s=0.3), 20.0, {1: False, 2: False}),
        ]
        for title, source, runner, score, tests in scenarios:
            with self.subTest(title):
                repo, queue, consumer = build(source, runner)
                self.assertTrue(consumer.poll_once())
                show(title, repo, queue)
                job = repo.get(1)
                # ошибка студента, в том числе таймаут, не считается сбоем системы
                self.assertEqual(job.status, GradingStatus.GRADED)
                self.assertEqual(job.score, score)
                self.assertEqual(job.report.tests, tests)
                self.assertEqual(repo.history, [GradingStatus.RUNNING, GradingStatus.GRADED])
                self.assertEqual(list(queue.plagiarism), [1])
                self.assertEqual(queue.acked, [1])

    def test_02_runner_failure(self):
        repo, queue, consumer = build(GOOD, ScriptedRunner(fail=True))
        consumer.poll_once()
        show("Сбой Runner", repo, queue)
        self.assertEqual(repo.get(1).status, GradingStatus.FAILED)
        self.assertEqual(repo.history, [GradingStatus.RUNNING, GradingStatus.FAILED])
        self.assertEqual(queue.acked, [1])
        self.assertFalse(queue.plagiarism)

    def test_03_missing_submission(self):
        repo, queue, consumer = build(GOOD, task_id=99)
        self.assertTrue(consumer.poll_once())
        show("Отправка не найдена", repo, queue, submission_id=99)
        self.assertEqual(queue.dead_letter, [99])
        self.assertEqual(queue.acked, [])
        self.assertFalse(queue.plagiarism)

    def test_04_new_criterion_type(self):   # OCP
        """\n --- Новый вид критерия работает без изменений в ScoreCalculator ---"""
        class AllTestsCriterion:
            id, weight = 9, 50
            def score(self, report):
                return sum(report.tests.values()) / len(report.tests) if report.tests else 0.0
        score = ScoreCalculator().calculate(
            [AllTestsCriterion(), MetricCriterion(3, 50, "loc", 5)],
            RunReport(tests={1: True, 2: False}, metrics={"loc": 2}))
        self.assertEqual(score, 75.0)

    def test_05_new_metric_added(self):  # OCP
        """\n --- Новая метрика добавляется записью в словарь, класс MetricCalculator не меняется ---"""
        calc = MetricCalculator({"words": lambda s: float(len(s.split()))})
        self.assertEqual(calc.measure("a b c", {"words", "unknown"}), {"words": 3.0})

    def test_06_runners_are_interchangeable(self):   # LSP
        """\n --- Любая реализация TestRunner проходит одни и те же проверки ---"""
        for runner in (SubprocessRunner(), ScriptedRunner()):
            with self.subTest(type(runner).__name__):
                result = runner.run(GOOD, TESTS)
                self.assertEqual(set(result), {1, 2})         
                self.assertTrue(all(isinstance(v, bool) for v in result.values()))                
                repo, _, consumer = build(GOOD, runner)           
                consumer.poll_once()
                self.assertEqual(repo.get(1).status, GradingStatus.GRADED)



if __name__ == "__main__":
    unittest.main()
