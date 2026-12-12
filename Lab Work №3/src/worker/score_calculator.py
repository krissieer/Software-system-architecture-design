from collections.abc import Sequence

from ..domain.models import Criterion, RunReport


class ScoreCalculator:
    """Итоговая оценка 0..100 как взвешенное среднее по критериям"""

    def calculate(self, criteria: Sequence[Criterion], report: RunReport) -> float:
        total = sum(c.weight for c in criteria)
        if total == 0:
            return 0.0
        earned = sum(c.weight * c.score(report) for c in criteria)
        return round(earned / total * 100, 2)
