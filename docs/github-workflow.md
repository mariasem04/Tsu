# Работа с GitHub в репозитории `m1sh3r/tsutmb_rasp`

Гайд для участников всех пяти модулей: парсинг, бэкенд, фронтенд, инфраструктура и QA. Все работают в одном репозитории https://github.com/m1sh3r/tsutmb_rasp, ветка `main` всегда рабочая и именно она разворачивается на сервере.

## Вход в GitHub на своём компьютере

Каждый участник работает под своим аккаунтом GitHub. Пароль, токен или приватный ключ никому не передаются: ни в чат, ни в репозиторий, ни помощнику, который работает на вашей машине. Вход выполняется один раз локально, после этого `git` и `gh` пользуются сохранёнными учётными данными.

Рекомендуемый способ — GitHub CLI:

```powershell
winget install --id Git.Git
winget install --id GitHub.cli
gh auth login
```

Ответы в `gh auth login`: `GitHub.com` → `HTTPS` → `Yes` (авторизовать git) → `Login with a web browser`. В терминале появится одноразовый код, его нужно ввести на странице github.com в браузере. Проверка:

```powershell
gh auth status
```

Другие способы:

- SSH-ключ: `ssh-keygen -t ed25519 -C "email"`, публичная часть `~/.ssh/id_ed25519.pub` добавляется в GitHub → Settings → SSH and GPG keys; файл без `.pub` приватный и никому не передаётся;
- fine-grained Personal Access Token: доступ только к `m1sh3r/tsutmb_rasp`, срок 30–60 дней, права Contents и Pull requests; токен вводится только локально, при утечке сразу удаляется в GitHub.

Имя и почта автора коммитов:

```powershell
git config --global user.name "логин_github"
git config --global user.email "логин_github@users.noreply.github.com"
```

## Доступ к репозиторию

- Владелец `m1sh3r` добавляет участников в Settings → Collaborators → Add people, участник принимает приглашение из почты.
- Права записи позволяют пушить свои ветки и открывать pull request; изменения попадают в `main` только через pull request.

## Первый запуск

```powershell
git clone https://github.com/m1sh3r/tsutmb_rasp.git
cd tsutmb_rasp
cd frontend
npm ci
cd ..
```

`npm ci` в `frontend/` обязателен для всех, включая бэкенд, парсинг, инфраструктуру и QA: при этом устанавливаются git-хуки Husky. Хук `pre-commit` запускает `lint-staged` (ESLint, Stylelint, Prettier), хук `commit-msg` проверяет сообщение коммита через `commitlint` с конфигурацией `frontend/commitlint.config.js`.

Python-команды выполняются только в `.venv`, порядок описан в `README.md`.

## Где чья зона

| Модуль | Каталоги |
| --- | --- |
| Парсинг | `backend/parser`, `data/` |
| Бэкенд | `backend/api`, `backend/domain`, `backend/storage`, `backend/tests` |
| Фронтенд | `frontend/` |
| Инфраструктура | корень проекта: `docker-compose.yml`, `docker-compose.prod.yml`, `Dockerfile.backend`, `Dockerfile.frontend`, `nginx.conf`, `.env.example`, `scripts/`, `.github/` |
| QA | `docs/` и тестовые каталоги модулей |

Каждая команда меняет в основном свои каталоги, так конфликтов почти нет. Изменения схемы API, модели данных и формата подготовленных файлов сначала описываются в `docs/architecture.md`. Чужую незавершённую работу не переписывать.

## Ветки

Ветка создаётся от свежего `main`, одна ветка решает одну задачу. Допустимые префиксы из `AGENTS.md`:

| Префикс | Когда | Пример |
| --- | --- | --- |
| `feat/` | новая функциональность | `feat/day-screen`, `feat/search-api` |
| `fix/` | исправление ошибки | `fix/sunday-parity` |
| `test/` | тесты | `test/room-normalization` |
| `docs/` | документация, тест-план | `docs/test-plan` |
| `ops/` | Docker, CI, сервер | `ops/infra-baseline` |
| `refactor/` | переработка без изменения поведения | `refactor/lesson-model` |

```powershell
git switch main
git pull --ff-only
git switch -c feat/day-screen
```

## Коммиты

Формат проверяется `commitlint` и записывается так:

```text
type(scope): описание
```

Разрешённые `type`: `feat`, `fix`, `docs`, `format`, `refactor`, `test`, `ops`, `chore`, `revert`, `merge`.

Разрешённые `scope`: `app`, `backend`, `api`, `parser`, `domain`, `storage`, `frontend`, `components`, `styles`, `hooks`, `utils`, `docs`, `config`, `deps`, `tests`, `ops`, `*`.

Правила:

- `type` и `scope` строчными буквами, описание не пустое;
- несколько scope перечисляются через запятую и один пробел: `chore(config, deps): ...`;
- длина первой строки не больше 150 символов;
- тело и футер коммита отделяются пустой строкой;
- описание пишется в повелительном наклонении, как указано в `AGENTS.md`.

Примеры:

```text
feat(parser): добавить разбор дроби чётной и нечётной недели
feat(api): вернуть расписание группы по дате
fix(frontend): показывать «пар нет» в воскресенье
test(tests): добавить проверку нормализации кода аудитории
docs(docs): добавить план тестирования
ops(ops): добавить docker-compose.prod.yml и скрипт развёртывания
```

Сообщение вида `parser: добавить модель` без `type` хук отклонит.

```powershell
git add backend/parser
git commit -m "feat(parser): добавить модель исходной ячейки"
git push -u origin feat/parser-cell-model
```

## Правила кода из `AGENTS.md`

- Комментарии в исходном коде и конфигурации запрещены: однострочные, многострочные и TODO в Python, TypeScript, JavaScript, SQL, Dockerfile, YAML, `nginx.conf`, shell-скриптах и `.env.example`. Исключение — строка `#!/usr/bin/env bash` в начале shell-скрипта.
- Пояснения к архитектуре, ограничениям и нестандартным решениям пишутся в `docs/`.
- Кодировка текстовых файлов UTF-8 без BOM, окончания строк LF (закреплено в `.gitattributes`).
- В репозиторий не коммитятся секреты, реальные пароли и локальные `.env`.
- В Markdown для списков используется дефис.

## Pull request

Создание из терминала:

```powershell
gh pr create --base main --title "feat(api): вернуть расписание группы по дате" --body "Что сделано и как проверить"
```

Или на сайте: кнопка Compare & pull request после `git push`.

В описании pull request:

- что сделано и какой пункт ТЗ или плана из `README.md` закрыт;
- как проверить: команды, экран, группа и дата;
- для изменений, влияющих на экран, результат ручной сверки группы «прикладная информатика» и группы другого факультета с исходным PDF.

Перед слиянием по `AGENTS.md` обязательны:

- автоматические тесты затронутого модуля;
- проверка формата и типов: `ruff check`, `mypy`, `pytest` для `backend/`, `npm run lint`, `npm run build` для `frontend/`;
- проверка миграций и контракта API, если они изменены;
- обновление документации, если изменился запуск, контракт или поведение экрана;
- зелёный CI в GitHub Actions (`.github/workflows/ci.yml`).

## Ревью и слияние

- Нужен минимум один одобряющий ревьюер, не автор изменений; лучше участник того же модуля.
- Замечания исправляются новыми коммитами в ту же ветку, pull request обновляется сам.
- Если `main` ушёл вперёд, ветка обновляется перед слиянием:

```powershell
git switch feat/day-screen
git pull origin main
git push
```

- Слияние кнопкой Squash and merge; заголовок итогового коммита тоже в формате `type(scope): описание`.
- После слияния ветка удаляется.

## Защита ветки `main`

Настраивает владелец репозитория в Settings → Rules → Rulesets или Settings → Branches для `main`:

- Require a pull request before merging, 1 approval;
- Require status checks to pass, проверки из CI;
- Require branches to be up to date before merging;
- Block force pushes и запрет удаления ветки.

## Конфликты

```powershell
git switch feat/day-screen
git pull origin main
```

Git покажет файлы с конфликтом и блоки `<<<<<<<`, `=======`, `>>>>>>>`. Нужно оставить правильный вариант, удалить маркеры и завершить слияние:

```powershell
git add <файл>
git commit
git push
```

Если конфликт в чужом каталоге, решение согласуется с владельцем модуля.

## Чего не делать

- Не пушить напрямую в `main` и не использовать `git push --force` для `main`.
- Не отключать хуки через `--no-verify`.
- Не сливать свой pull request без ревью.
- Не коммитить `.env`, пароли, токены, `node_modules`, `.venv`, `dist`.
- Не передавать пароль, токен или приватный ключ GitHub в чат.
