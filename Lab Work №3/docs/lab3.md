# Лабораторная работа №3. Принципы проектирования на уровне методов и классов

## Титульный блок

| Поле | Значение |
|---|---|
| **Учащийся** | Нуритдинова Кристина Владимировна |
| **Группа** | 1 |
| **Вариант** | 4. Система автоматической оценки заданий по программированию |
| **Ссылка на работу №1** | https://github.com/krissieer/Software-system-architecture-design/tree/lab1 |
| **Ссылка на работу №2** | https://github.com/krissieer/Software-system-architecture-design/tree/lab2 |
| **Хранилище** | https://github.com/krissieer/Software-system-architecture-design/tree/main |
| **Выбранный вариант использования** | ВИ-01 [ФТ-01] Загрузить решение |

**Тема:** Использование принципов проектирования на уровне методов и классов.

**Цель:** Получить опыт проектирования и реализации модулей с использованием принципов KISS, YAGNI, DRY, SOLID и других.

---

## Краткое описание выбранного варианта использования

UC-01 «Загрузить решение» — центральный сценарий системы: студент отправляет исходный код, система проверяет дедлайн (UC-05), ставит задачу в очередь, запускает код в песочнице (UC-02), считает оценку по критериям преподавателя (UC-03), сохраняет протокол прогона (UC-08) и отправляет решение на проверку плагиата (UC-09). Он выбран, потому что включает больше всего деловой логики (дедлайн, взвешенная оценка по тестам и метрикам) и проходит через оба программных контейнера — API Container и Grader Worker.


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
| [4] | `MetricCalculator` | Подсчёт метрик | FR-03, FR-07 | `src/worker/metric_calculator.py` |
| [5] | `ScoreCalculator`¹ | Подсчёт итоговой оценки | FR-03 | `src/worker/score_calculator.py` (использует `src/domain/models.py`) |
| [6] | `JobRepository` | Хранилище | FR-08 | `src/infra/in_memory.py` (`InMemoryJobRepository`) |
| [7] | `PlagiarismTaskPublisher` | Публикация задачи на плагиат | FR-09 | `src/infra/in_memory.py` (`InMemoryQueue.publish_plagiarism`) |

Контейнеры Message Queue, Database и Runner на диаграмме показаны как внешние для Grader Worker

---

## 3. Диаграмма последовательности

Вариант использования UC-02 «Запустить код в песочнице» от получения задачи до сохранения результата. Участники — компоненты Grader Worker из п.2

```mermaid
sequenceDiagram
    autonumber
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

    Note over API,MQ: студент загрузил решение (UC-01), API сохранил отправку со статусом QUEUED
    API->>MQ: send_task("grade", submission_id)
    MQ-->>API: ack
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

![Базы данных](./docs/db-classes.png)

```mermaid
erDiagram
    USERS ||--o{ ENROLLMENTS : "учится/ведёт"
    COURSES ||--o{ ENROLLMENTS : "включает"
    COURSES ||--o{ ASSIGNMENTS : "содержит"
    USERS ||--o{ ASSIGNMENTS : "создаёт (преподаватель)"
    ASSIGNMENTS ||--|{ CRITERIA : "определяет"
    ASSIGNMENTS ||--o{ SUBMISSIONS : "получает"
    USERS ||--o{ SUBMISSIONS : "отправляет (студент)"
    SUBMISSIONS ||--o{ RUNS : "проверяется"
    RUNS ||--|{ CRITERION_RESULTS : "содержит"
    CRITERIA ||--o{ CRITERION_RESULTS : "оценивается"
    SUBMISSIONS ||--o{ PLAGIARISM_MATCHES : "сходство (источник)"
    SUBMISSIONS ||--o{ PLAGIARISM_MATCHES : "сходство (с чем сравнили)"
    ASSIGNMENTS ||--o{ GRADES : "итоговая оценка"
    USERS ||--o{ GRADES : "получает"
    SUBMISSIONS ||--o| GRADES : "лучшая попытка"

    USERS {
        bigint id PK "NOT NULL"
        varchar sso_subject UK "NOT NULL"
        varchar full_name "NOT NULL"
        varchar role "NOT NULL: STUDENT|TEACHER|ADMIN"
    }
    COURSES {
        bigint id PK "NOT NULL"
        varchar code UK "NOT NULL"
        varchar title "NOT NULL"
    }
    ENROLLMENTS {
        bigint user_id PK, FK "NOT NULL"
        bigint course_id PK, FK "NOT NULL"
    }
    ASSIGNMENTS {
        bigint id PK "NOT NULL"
        bigint course_id FK "NOT NULL"
        bigint author_id FK "NOT NULL"
        varchar title "NOT NULL"
        text description "NULL"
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
    RUNS {
        bigint id PK "NOT NULL"
        bigint submission_id FK "NOT NULL"
        timestamptz started_at "NOT NULL"
        int duration_ms "NOT NULL"
    }
    CRITERION_RESULTS {
        bigint run_id PK, FK "NOT NULL"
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

Курс (`courses`) содержит много заданий, задание — много критериев (минимум один) и много отправок. Связь пользователей с курсами «многие ко многим» реализована через `enrollments`. Отправка может иметь 0..N прогонов, а прогон хранит результат по каждому критерию (`criterion_results`, составной PK). Итоговая оценка (`grades`) единственная для пары «студент — задание» и ссылается на лучшую попытку (0..1 на отправку), ручная корректировка преподавателя хранится рядом. Сходство работ для проверки плагиата — связь «отправка к отправке» (`plagiarism_matches`)


---

## 5. Применение основных принципов разработки

### 5.1 KISS — «делай проще»

**Где:** `<файл>`.

```typescript
```

**Что даёт:** <1–2 предложения.>

### 5.2 YAGNI — «не понадобится — не делай»

**Где:** `<файл либо описание того, что сознательно не реализовано>`.

```typescript
```

**Что даёт:** <…>

### 5.3 DRY — «не повторяйся»

**Где:** `<файл>`.

```typescript
```

**Что даёт:** <…>

### 5.4 SRP — принцип единственной ответственности

**Где:** `<файлы>`.

```typescript
```

**Что даёт:** <…>

### 5.5 OCP — принцип открытости/закрытости

**Где:** `<файл>`.

```typescript
```

**Что даёт:** <…>

### 5.6 LSP — принцип подстановки Барбары Лисков

**Где:** `<файл>`.

```typescript
```

**Что даёт:** <…>

### 5.7 ISP — принцип разделения интерфейсов

**Где:** `<файл>`.

```typescript
```

**Что даёт:** <…>

### 5.8 DIP — принцип инверсии зависимостей

**Где:** `<файл>`.

```typescript
```

**Что даёт:** <…>

---

## 6. Дополнительные принципы разработки

### 6.1 BDUF — масштабное проектирование прежде всего

**Что это:** <1–2 предложения.>
**Применимость в проекте:** <…>
**Заключение:** применяем либо отклоняем, потому что <…>.

### 6.2 SoC — разделение ответственности

**Что это:** <…>
**Применимость в проекте:** <…>
**Заключение:** <…>.

### 6.3 MVP — минимально жизнеспособный продукт

**Что это:** <…>
**Применимость в проекте:** <…>
**Заключение:** <…>.

### 6.4 PoC — доказательство концепции

**Что это:** <…>
**Применимость в проекте:** <…>
**Заключение:** <…>.
