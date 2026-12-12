from collections.abc import Callable

Metric = Callable[[str], float]

DEFAULT_METRICS: dict[str, Metric] = {
    "loc": lambda s: float(sum(1 for line in s.splitlines() if line.strip())),
    "max_line_length": lambda s: float(max((len(l) for l in s.splitlines()), default=0)),
}


class MetricCalculator:
    """Новая метрика добавляется записью в словарь, код класса не меняется."""

    def __init__(self, metrics: dict[str, Metric] | None = None):
        self._metrics = metrics or DEFAULT_METRICS

    def measure(self, source: str, names: set[str]) -> dict[str, float]:
        return {n: self._metrics[n](source) for n in names if n in self._metrics}
