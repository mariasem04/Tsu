# Backend

Установка зависимостей выполняется в виртуальном окружении из корня проекта:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt
```

Запуск:

```powershell
python -m uvicorn backend.app.main:app --reload
```

Проверка состояния доступна по адресу `http://127.0.0.1:8000/health`.

## Парсинг расписания

Однократный сбор и разбор очного расписания института в каталог `data/`:

```powershell
python -m backend.parser --data-dir data
```

Повторный запуск переиспользует уже сохранённые файлы в `data/raw/` без обращения к сайту ТГУ. Для принудительного обновления исходных файлов используется флаг `--force-download`.

Подготовленные данные загружаются в PostgreSQL:

```powershell
python -m backend.loader
```

При запуске через `docker compose up --build` загрузку выполняет сервис `data-init` после разбора; вручную её можно повторить командой `docker compose run --rm data-init`.

Проверки качества и тесты:

```powershell
ruff check backend
mypy backend
python -m pytest backend/tests
```

Тесты API выполняются против PostgreSQL. Для локального запуска задайте `DATABASE_URL` в окружении; в CI база поднимается сервисом `postgres`.
