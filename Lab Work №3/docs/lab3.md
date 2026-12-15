# Лабораторная работа №3. Принципы проектирования на уровне методов и классов

## Титульный блок

| Поле | Значение |
|---|---|
| **Учащийся** | Нуритдинова Кристина Владимировна |
| **Группа** | РИС-23-1 |
| **Вариант** | 4. Система автоматической оценки заданий по программированию |
| **Ссылка на работу №1** | https://github.com/krissieer/Software-system-architecture-design/tree/lab1 |
| **Ссылка на работу №2** | https://github.com/krissieer/Software-system-architecture-design/tree/lab2 |
| **Хранилище** | https://github.com/krissieer/Software-system-architecture-design/tree/main |
| **Выбранный вариант использования** | ВИ-02 [ФТ-02] Запустить код в песочнице |

**Тема:** Использование принципов проектирования на уровне методов и классов.

**Цель:** Получить опыт проектирования и реализации модулей с использованием принципов KISS, YAGNI, DRY, SOLID и других.

---

## Краткое описание выбранного варианта использования

UC-02 «Запустить код в песочнице» — ядро системы. Получив задачу из очереди, система запускает решение студента в изолированном контейнере на тестах преподавателя, считает метрики, вычисляет итоговую оценку (UC-03), сохраняет протокол прогона (UC-08) и ставит решение в очередь на проверку плагиата (UC-09). Вариант выбран, потому что в нём больше всего деловой логики: критерии разных видов, взвешенная оценка, смена статусов отправки и обработка сбоев. Его выполняет контейнер Grader Worker

---

## Оглавление

1. [Диаграмма контейнеров](#1-диаграмма-контейнеров)
2. [Диаграмма компонентов](#2-диаграмма-компонентов)
3. [Диаграмма последовательностей](#3-диаграмма-последовательностей)
4. [Модель базы данных](#4-модель-базы-данных)
5. [Применение основных принципов разработки](#5-применение-основных-принципов-разработки)
6. [Дополнительные принципы разработки](#6-дополнительные-принципы-разработки)

---

## 1. Диаграмма контейнеров

Диаграмма контейнеров из работы №2

![Диаграмма контейнеров](С4_containers.png)

Детализируемый контейнер - Grader Worker

---

## 2. Диаграмма компонентов

![Диаграмма компонентов](С4_components.png)


| № | Компонент | Роль | Функциональное требование | Файл с кодом |
|---|---|---|---|---|
| [1] | `JobConsumer` | Приём задачи из очереди, подтверждение, отправка в dead-letter | FR-02 | `src/worker/job_consumer.py` |
| [2] | `Orchestrator` | Служба: сценарий проверки и смена статусов | FR-02, FR-03, FR-08 | `src/worker/orchestrator.py` |
| [3] | `TestRunner` | Запуск тестов в Runner | FR-02 | `src/infra/subprocess_runner.py` |
| [4] | `MetricCalculator` | Подсчёт метрик | FR-03, FR-07 |  `src/worker/metric_calculator.py` |
| [5] | `ScoreCalculator`¹ | Подсчёт итоговой оценки | FR-03 | `src/worker/score_calculator.py` |
| [6] | `JobRepository` | Хранилище | FR-08 | `src/infra/in_memory.py` |
| [7] | `PlagiarismTaskPublisher` | Публикация задачи на плагиат | FR-09 | `src/infra/in_memory.py` |

Контейнеры Message Queue, Database и Runner на диаграмме показаны как внешние для Grader Worker

---

## 3. Диаграмма последовательности

Вариант использования UC-02 «Запустить код в песочнице» от получения задачи до сохранения результата. Участники — компоненты Grader Worker из п.2

```mermaid
sequenceDiagram
    autonumber
    actor S as Студент
    participant API as API Container
    participant MQ as Message Queue (Redis)
    participant JC as JobConsumer
    participant OR as Orchestrator
    participant JR as JobRepository
    participant DB as Database (PostgreSQL)
    participant TR as TestRunner
    participant RN as Runner (Docker)
    participant MC as MetricCalculator
    participant SCR as ScoreCalculator
    participant PP as PlagiarismTaskPublisher

     S->>API: загрузить решение (UC-01)
    Note over API,MQ: студент загрузил решение (UC-01), API сохранил отправку со статусом QUEUED
    API->>MQ: send_task("grade", submission_id)
    MQ-->>API: ack
    API-->>S: 202 Accepted (решение принято, идёт проверка)
    
    JC->>MQ: fetch_task("grade")
    MQ-->>JC: submission_id
    JC->>OR: process(submission_id)

    OR->>JR: get_submission_with_tests(submission_id)
    JR->>DB: SELECT source_code, criteria WHERE submission_id = :id
    DB-->>JR: строки (или пусто)

    alt Отправка не найдена
        JR-->>OR: None
        OR-->>JC: JobNotFoundError
        JC->>MQ: send_to_dead_letter(submission_id)
        MQ-->>JC: ok
    else Данные получены
        JR-->>OR: GradingJob
        OR->>JR: update_status(submission_id, RUNNING)
        JR->>DB: UPDATE submissions SET status = RUNNING
        DB-->>JR: ok
        JR-->>OR: ok

        OR->>TR: run(source, tests)
        TR->>RN: docker run (stdin, лимиты CPU/RAM/время)

        alt Runner недоступен или сбой песочницы
            RN-->>TR: ошибка запуска контейнера
            TR-->>OR: RunnerError
            OR->>JR: mark_failed(submission_id, reason)
            JR->>DB: UPDATE submissions SET status = FAILED
            DB-->>JR: ok
            JR-->>OR: ok
        else прогон выполнен
            RN-->>TR: stdout, код возврата по каждому тесту
            TR-->>OR: {criterion_id: passed}
            OR->>MC: measure(source, metric_names)
            MC-->>OR: {metric: value}
            OR->>SCR: calculate(criteria, report)
            SCR-->>OR: score 0..100
            OR->>JR: save_result(submission_id, report, score)
            JR->>DB: INSERT runs, criterion_results + UPDATE submissions
            DB-->>JR: ok
            JR-->>OR: ok
            OR->>PP: publish_plagiarism(submission_id)
            PP->>MQ: send_task("plagiarism", submission_id)
            MQ-->>PP: ack
            PP-->>OR: ok
        end

        OR-->>JC: готово
        JC->>MQ: ack(submission_id)
        MQ-->>JC: ok
    end
    Note over API,DB: студент читает оценку и протокол через API Container (UC-12)
     
```

**Пояснения к сценарию:**

API Container после приёма решения (UC-01) кладёт задачу в очередь. `JobConsumer` забирает её и передаёт `Orchestrator`, который запрашивает у `JobRepository` решение и критерии. Первая точка ветвления (`alt`): если отправки в базе нет, `Orchestrator` сообщает `JobNotFoundError`, а `JobConsumer` отправляет задачу в dead-letter-очередь для ручного разбора и не подтверждает её как обработанную. Если данные получены, статус отправки меняется на RUNNING, и `TestRunner` запускает тесты в контейнере Runner. Вторая точка ветвления: при недоступности Runner или сбое песочницы отправка помечается FAILED, а оценка и проверка на плагиат не выполняются; ошибки самого студента (неверный ответ, превышение времени, исключение в его коде) сюда не попадают, а отражаются в результате теста как «не пройден». Если прогон выполнен, `MetricCalculator` считает метрики, `ScoreCalculator` — оценку, `JobRepository` сохраняет протокол и оценку, а `PlagiarismTaskPublisher` ставит задачу на проверку плагиата. В обеих ветвях после обработки `JobConsumer` подтверждает задачу в очереди, а результат студент читает позже через API Container (UC-12).

---

## 4. Модель базы данных

```mermaid
erDiagram
    COURSES ||--o{ ASSIGNMENTS : "содержит"
    ASSIGNMENTS ||--|{ CRITERIA : "определяет"
    ASSIGNMENTS ||--o{ SUBMISSIONS : "получает"
    USERS ||--o{ SUBMISSIONS : "отправляет"
    SUBMISSIONS ||--o{ CRITERION_RESULTS : "результаты проверки"
    CRITERIA ||--o{ CRITERION_RESULTS : "оценивается"
    SUBMISSIONS ||--o{ PLAGIARISM_MATCHES : "сходство"
    USERS ||--o{ GRADES : "получает"
    ASSIGNMENTS ||--o{ GRADES : "итоговая оценка"
    SUBMISSIONS ||--o| GRADES : "лучшая попытка"

    USERS {
        bigint id PK "NOT NULL"
        varchar sso_subject UK "NOT NULL"
        varchar full_name "NOT NULL"
        varchar role "NOT NULL: STUDENT|TEACHER|ADMIN"
    }
    COURSES {
        bigint id PK "NOT NULL"
        varchar title "NOT NULL"
    }
    ASSIGNMENTS {
        bigint id PK "NOT NULL"
        bigint course_id FK "NOT NULL"
        varchar title "NOT NULL"
        timestamptz deadline "NOT NULL"
    }
    CRITERIA {
        bigint id PK "NOT NULL"
        bigint assignment_id FK "NOT NULL"
        varchar kind "NOT NULL: TEST|METRIC"
        numeric weight "NOT NULL"
        text stdin "NULL, для TEST"
        text expected_stdout "NULL, для TEST"
        varchar metric_name "NULL, для METRIC"
        numeric max_value "NULL, для METRIC"
    }
    SUBMISSIONS {
        bigint id PK "NOT NULL"
        bigint assignment_id FK "NOT NULL"
        bigint student_id FK "NOT NULL"
        text source_code "NOT NULL"
        varchar status "NOT NULL: QUEUED|RUNNING|GRADED|FAILED"
        numeric score "NULL до проверки"
        timestamptz submitted_at "NOT NULL"
    }
    CRITERION_RESULTS {
        bigint submission_id PK, FK "NOT NULL"
        bigint criterion_id PK, FK "NOT NULL"
        boolean passed "NULL, для TEST"
        numeric value "NULL, для METRIC"
    }
    PLAGIARISM_MATCHES {
        bigint submission_id PK, FK "NOT NULL"
        bigint other_submission_id PK, FK "NOT NULL"
        numeric similarity "NOT NULL, 0..1"
    }
    GRADES {
        bigint assignment_id PK, FK "NOT NULL"
        bigint student_id PK, FK "NOT NULL"
        bigint submission_id FK, UK "NOT NULL"
        numeric manual_score "NULL, ручная корректировка"
        numeric final_score "NOT NULL"
        timestamptz exported_to_lms_at "NULL"
    }
```

**Пояснения:**

Курс (courses) содержит много заданий, задание — много критериев (минимум один) и много отправок. Для каждой отправки по каждому критерию сохраняется результат (criterion_results), а статус и итоговый балл хранятся в самой отправке. Итоговая оценка (grades) единственная для пары «студент — задание» и ссылается на лучшую попытку, ручная корректировка преподавателя хранится рядом. Сходство работ для проверки плагиата записывается парами «отправка — другая отправка» (plagiarism_matches)

---

## 5. Применение основных принципов разработки

| Принцип | Где применён | Что даёт |
|---|---|---|
| KISS | `src/worker/score_calculator.py` | Оценка — взвешенное среднее в трёх строках, можно пересчитать вручную |
| YAGNI | `src/domain/models.py`, список не реализованного | Один язык, один файл, без повторных попыток и алгоритма плагиата: нет кода ока нет необходимости |
| DRY | `src/worker/orchestrator.py` (`_of_type`) | Выбор критериев по виду записан один раз, формула оценки — только в `ScoreCalculator` |
| SRP | `src/worker/*`, `src/infra/subprocess_runner.py` | У каждого класса одна причина для изменения |
| OCP | `src/domain/models.py` (`Criterion`), `metric_calculator.py` | Новый критерий или метрика добавляются без правки `ScoreCalculator` и `MetricCalculator` |
| LSP | `src/infra/subprocess_runner.py`, тест подстановки Runner | Любая реализация `TestRunner` подставляется в `Orchestrator` без последствий |
| ISP | `src/ports.py` | Потребитель видит только нужные ему методы |
| DIP | `src/worker/orchestrator.py`, `tests/test_grading_flow.py::build` | Воркер зависит от интерфейсов, а не от Docker, Redis и SQLAlchemy |


### 5.1 KISS — «делай проще»

**Где:** `src/worker/score_calculator.py`.

```python
class ScoreCalculator:
    def calculate(self, criteria: Sequence[Criterion], report: RunReport) -> float:
        total = sum(c.weight for c in criteria)
        if total == 0:
            return 0.0
        earned = sum(c.weight * c.score(report) for c in criteria)
        return round(earned / total * 100, 2)
```

**Что даёт:** оценка — это обычное взвешенное среднее в трёх строках, без иерархий стратегий и формульного языка. Преподаватель и проверяющий могут пересчитать результат вручную.

### 5.2 YAGNI — «не понадобится — не делай»

**Где:** `src/domain/models.py` и сознательно не реализованные вещи.

```python
@dataclass
class GradingJob:
    submission_id: int
    source_code: str               
    criteria: list[Criterion] = field(default_factory=list)
    ...
```

**Что даёт:** в воркере нет запуска на нескольких языках (только Python), проектов из нескольких файлов, автоматических повторных попыток при сбое (неудачные задачи остаются со статусом FAILED или в dead-letter), параллельных прогонов тестов и самого алгоритма плагиата (воркер только публикует задачу). Бюджет университета мал, не тратятся ресурсы на функциональность, которая пока не требуется для решения поставленной задачи.


### 5.3 DRY — «не повторяйся»

**Где:** `src/worker/orchestrator.py`, `src/domain/models.py`.

```python
def _of_type(criteria, kind):
    return [c for c in criteria if isinstance(c, kind)]

tests = _of_type(job.criteria, TestCriterion)
metric_names = {c.metric for c in _of_type(job.criteria, MetricCriterion)}
```

**Что даёт:** выбор критериев по виду записан один раз и используется и для тестов, и для метрик. Точно так же способ вычисления доли выполнения записан только в методе `score` самого критерия, а формула итоговой оценки — только в `ScoreCalculator`; оба места нигде не дублируются.

### 5.4 SRP — принцип единственной ответственности

**Где:** `src/worker/orchestrator.py`, `score_calculator.py`, `metric_calculator.py`, `src/infra/subprocess_runner.py`.

```python
class Orchestrator:  
    def process(self, submission_id: int) -> None:
        job = self._jobs.get_submission_with_tests(submission_id)
        if job is None:
            raise JobNotFoundError(submission_id)
        self._results.update_status(submission_id, GradingStatus.RUNNING)
        ...
        test_results = self._tests.run(job.source_code, tests)
        report = RunReport(test_results, self._metrics.measure(job.source_code, metric_names))
        score = self._score.calculate(job.criteria, report)
        self._results.save_result(submission_id, report, score)
        self._plagiarism.publish_plagiarism(submission_id)
```

**Что даёт:** у каждого класса одна причина для изменения: `TestRunner` меняется при смене способа запуска кода, `MetricCalculator` — при добавлении метрик, `ScoreCalculator` — при смене формулы, `JobRepository` — при смене схемы БД, `Orchestrator` — только при смене порядка шагов.

### 5.5 OCP — принцип открытости/закрытости

**Где:** `src/domain/models.py` (протокол `Criterion`), `src/worker/score_calculator.py`, `src/worker/metric_calculator.py`.

```python
class Criterion(Protocol):
    id: int
    weight: float
    def score(self, report: RunReport) -> float: ...

@dataclass(frozen=True)
class MetricCriterion:
    id: int; weight: float; metric: str; max_value: float
    def score(self, report: RunReport) -> float:
        value = report.metrics.get(self.metric)
        return 1.0 if value is not None and value <= self.max_value else 0.0

DEFAULT_METRICS = {"loc": ..., "max_line_length": ...} 
```

**Что даёт:** преподаватели сами определяют критерии (требование задачи). Новый вид критерия, например «доля пройденных тестов», — это новый класс с методом `score`, а `ScoreCalculator` остаётся без изменений. Новая метрика добавляется записью в словарь.

### 5.6 LSP — принцип подстановки Барбары Лисков

**Где:** `src/infra/subprocess_runner.py`, `ScriptedRunner` и тест `test_runners_are_interchangeable` в `tests/test_grading_flow.py`

```python
def test_runners_are_interchangeable(self):                            
    """Любая реализация TestRunner проходит одни и те же проверки."""
    for runner in (SubprocessRunner(), ScriptedRunner()):
        with self.subTest(type(runner).__name__):
            result = runner.run(GOOD, TESTS)
            self.assertEqual(set(result), {1, 2})               
            self.assertTrue(all(isinstance(v, bool) for v in result.values()))
            repo, _, consumer = build(GOOD, runner)           
            consumer.poll_once()
            self.assertEqual(repo.get(1).status, GradingStatus.GRADED)
```

**Что даёт:** любая реализация `TestRunner` (подпроцесс, Docker, заглушка) возвращает результат для каждого теста и не бросает ничего, кроме `RunnerError`. Одни и те же тесты проходят для обеих реализаций, поэтому `Orchestrator` работает с любой из них одинаково, и замена `subprocess` на Docker ничего не ломает.

### 5.7 ISP — принцип разделения интерфейсов

**Где:** `src/ports.py`.

```python
class GradingTaskSource(Protocol):
    def pop_grading(self) -> int | None: ...
    def ack_grading(self, submission_id: int) -> None: ...

class DeadLetterPublisher(Protocol):
    def send_to_dead_letter(self, submission_id: int) -> None: ...

class JobReader(Protocol):
    def get_submission_with_tests(self, submission_id: int) -> GradingJob | None: ...

class ResultWriter(Protocol):
    def update_status(self, submission_id: int, status: GradingStatus) -> None: ...
    def save_result(self, submission_id: int, report: RunReport, score: float) -> None: ...
    def mark_failed(self, submission_id: int, reason: str) -> None: ...

class PlagiarismTaskPublisher(Protocol):
    def publish_plagiarism(self, submission_id: int) -> None: ...
```

**Что даёт:** `JobConsumer` видит из очереди только получение и подтверждение задачи и отправку в dead-letter, а `Orchestrator` — только загрузку, запись статуса и результата и публикацию на плагиат. Одна реальная очередь реализует несколько узких интерфейсов (`InMemoryQueue`), но потребители не зависят от лишних методов и не могут случайно их вызвать. Воркер, например, не может положить задачу на проверку: это делает только API Container.

### 5.8 DIP — принцип инверсии зависимостей

**Где:** `src/worker/orchestrator.py`

```python
class Orchestrator:
    def __init__(self, jobs: JobReader, results: ResultWriter, tests: TestRunner,
                 metrics: MetricMeasurer, score: ScoreCalculator,
                 plagiarism: PlagiarismTaskPublisher):
        ...
```

**Что даёт:** `Orchestrator` зависит от интерфейсов, а не от SQLAlchemy, Redis или Docker
Бизнес-логика отделена от технических реализаций. Компоненты можно независимо заменять и тестировать, используя другие реализации интерфейсов


---

## 6. Дополнительные принципы разработки

### 6.1 BDUF — масштабное проектирование прежде всего

**Что это:** полное проектирование системы до начала разработки, с детальной документацией и фиксацией всех решений заранее.
**Применимость в проекте:** требования известны (300 студентов, перечень функциональных требований), но бюджет мал, а детали (набор метрик, форматы критериев, поведение LMS) будут уточняться по мере использования. Полная проработка заранее была бы дорогой и быстро устарела бы. Но один участок менять дорого: интеграция с LMS на мэйнфрейме.
**Заключение:** отклоняем в полном виде. Заранее фиксируем только дорогие в изменении решения: границы контейнеров, схему БД и интерфейсы к LMS. Внутреннее устройство API Container, набор метрик и детали UI проектируем итерациями.

### 6.2 SoC — разделение ответственности

**Что это:** разбиение системы на части, каждая из которых отвечает за свой аспект.
**Применимость в проекте:** естественное для системы: приём запроса (API Container) отделён от тяжёлой проверки (Grader Worker) через очередь, запуск чужого кода изолирован в Runner, внутри воркера разделены приём задачи, сценарий, запуск, метрики, оценка и хранилище.
**Заключение:** применяем, потому что проверка кода может занимать секунды, а студент не должен ждать ответа, и потому что исполнение недоверенного кода должно быть отделено от остальной системы. В коде эти границы видны как отдельные компоненты воркера и интерфейсы между ними.

### 6.3 MVP — минимально жизнеспособный продукт

**Что это:** первая версия с минимальным набором функций, которая уже даёт пользователю ценность и позволяет получить обратную связь.
**Применимость в проекте:** у университета мало бюджета на ИТ, а нагрузка умеренная. Минимальная ценность: студент загружает код, получает оценку по тестам и видит историю попыток, преподаватель задаёт тесты и дедлайн.
**Заключение:** применяем, поэтапная реализация позволит сначала получить работающую систему с основными возможностями, а затем расширять её в зависимости от потребностей пользователей.

### 6.4 PoC — доказательство концепции

**Что это:** небольшой прототип, который доказывает, что идею или технологию реально воплотить на практике
**Применимость в проекте:** ограниченная. PoC оправдан там, где неизвестно, получится ли задуманное: исследования, новые алгоритмы, нетипичные технологии. В разрабатываемой системе почти всё типовое
**Заключение:** Отклоняем. PoC не является необходимым для реализации проекта в целом, поскольку его основная задача — создание работающей системы на основе известных технологий и подходов