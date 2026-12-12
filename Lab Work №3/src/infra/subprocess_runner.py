import subprocess
import sys
import tempfile
from pathlib import Path
from ..domain.models import TestCriterion
from ..ports import RunnerError


class SubprocessRunner:
    """Демо-замена контейнера Runner (Docker): запуск решения с лимитом времени"""

    def __init__(self, timeout_s: float = 2.0):
        self._timeout = timeout_s

    def run(self, source: str, tests: list[TestCriterion]) -> dict[int, bool]:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "solution.py"
            path.write_text(source, encoding="utf-8")
            return {t.id: self._passes(path, t) for t in tests}

    def _passes(self, path: Path, test: TestCriterion) -> bool:
        try:
            r = subprocess.run(
                [sys.executable, "-I", str(path)], input=test.stdin,
                capture_output=True, text=True, timeout=self._timeout,
            )
        except subprocess.TimeoutExpired:
            return False    # превышено время: тест не пройден
        except OSError as e:
            raise RunnerError(str(e)) from e
        return r.returncode == 0 and r.stdout.strip() == test.expected_stdout.strip()
