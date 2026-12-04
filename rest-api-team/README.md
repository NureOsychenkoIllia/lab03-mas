# rest-api-team

Мультиагентна система з лабораторної роботи № 3 з дисципліни «Штучний інтелект у ПІ»:
графовий робочий процес Google ADK 2.x, у якому команда агентів проєктує специфікацію REST API
за текстовою вимогою (варіант 4).

Предметна область — контракт RESTful API проєкту «SmartLease»: ендпоінти, спільна модель
помилок і вимоги безпеки. Система продовжує ЛР 1 (методи HTTP) і ЛР 2 (сховище нотаток про
NoSQL), з якого агент-дослідник бере обмеження узгодженості й реплікації.

## Структура

```
app/agent.py         граф Workflow і об'єкт app для Playground
app/agents.py        п'ять LLM-агентів, кожен зі своєю output_schema
app/nodes.py         детерміновані вузли: intake, assemble, format_check, gate, publish, reject
app/human.py         людина в циклі: підтвердження ризикової публікації
app/knowledge.py     інструмент search_knowledge з бази знань ЛР 2
app/schemas.py       контракти даних між агентами
app/baseline.py      базова лінія: один агент за один виклик
app/coordinator.py   просунуто: координатор з експертами (single_turn)
run_cli.py           запуск з термінала, звіт і трасування
tests/               підмінна модель, фікстури, 40 модульних тестів
eval/                запити, експеримент, порівняння з координатором, сліпа оцінка
scripts/             trace_show.sh — трасування у вигляді таблиці
report/              звіт Typst, рисунки й PDF, render_graph.py
```

## Швидкий старт

```sh
cp .env.example .env        # GEMINI_API_KEY=<ключ>, GEMINI_MODEL=gemini-3.5-flash-lite
agents-cli install
agents-cli playground       # http://127.0.0.1:8080
uv run pytest -q tests/unit # без мережі й без ключа
```

## Запуски

```sh
uv run python run_cli.py "Платформа оренди: клієнт бачить список речей і скасовує замовлення." --yes
uv run python run_cli.py "<запит>" --mode solo          # базова лінія
uv run python run_cli.py "<запит>" --mode coordinator   # координатор
bash scripts/trace_show.sh runs/<час>/team_trace.json
```

Кожен запуск пише `runs/<час>/<режим>_report.md` і `_trace.json`. Каталог `runs/` до репозиторію
не входить.

## Експеримент

```sh
uv run python -m eval.run_experiment    # 5 запитів × 2 системи → eval/results.csv
uv run python -m eval.run_coordinator   # 3 запити × 3 повтори → eval/coordinator.csv
uv run python -m eval.blind_eval        # перемішані звіти для сліпої оцінки
```

Обидва сценарії повторюють запуск на тимчасових відмовах (429, 503) і зберігають кожен рядок,
тому після вичерпання ліміту їх можна продовжити.

## Локальна модель

Систему прогнано і на локальній моделі через `llama-server` (OpenAI-сумісний інтерфейс):

```sh
llama-server -m /mnt/data_m2/models/Spark-X2.6-4B-Q4_K_M.gguf \
  --host 127.0.0.1 --port 8095 -c 16384 --jinja \
  --reasoning-budget 256 --reasoning-format deepseek
ADK_LLM_BACKEND=local LOCAL_MODEL=openai/spark LOCAL_API_BASE=http://127.0.0.1:8095/v1 \
  uv run python run_cli.py "<запит>" --mode team --yes
```

`--reasoning-budget` потрібен, бо модель пише міркування окремим полем: без обмеження весь
бюджет токенів іде на них, і агент повертає порожній текст. Агентам для цього ж випадку
задано `LOCAL_MAX_OUTPUT_TOKENS` (типово 4096).

## База знань ЛР 2

Дослідник викликає `search_knowledge` з проєкту ЛР 2. Достатньо вказати в `.env` шлях
`KB_AGENT_DIR` і встановити залежності: `uv sync --extra knowledge`. Без цього інструмент
повертає `NOT_FOUND`, і система працює далі — це перевірено тестом.

## Звіт

```sh
cd report
uv run python render_graph.py            # рисунок графа з об'єкта Workflow
typst compile --root ../.. ЛБ3_ШІуПІ_Осиченко.typ
```

## Ліцензія

MIT. Ключ API зберігається лише в `.env` (права 600, файл у `.gitignore`); у репозиторії є
тільки `.env.example` з порожнім значенням.
