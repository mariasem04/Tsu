#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ ! -f .env ]; then
    echo "Файл .env не найден. Создайте его: cp .env.example .env" >&2
    exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
    echo "Требуется Docker Compose v2 (docker compose)" >&2
    exit 1
fi

set -a
. ./.env
set +a

COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)
PORT="${FRONTEND_PORT:-80}"

mkdir -p data/raw data/processed

"${COMPOSE[@]}" up -d --build --remove-orphans

if [ -f backend/alembic.ini ]; then
    "${COMPOSE[@]}" exec -T backend alembic -c backend/alembic.ini upgrade head
fi

for attempt in $(seq 1 30); do
    if curl -fsS "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
        echo "Сервис доступен: http://127.0.0.1:${PORT}"
        exit 0
    fi
    sleep 2
done

echo "Проверка http://127.0.0.1:${PORT}/health не прошла" >&2
"${COMPOSE[@]}" ps >&2
exit 1
