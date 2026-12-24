#!/usr/bin/env bash
set -euo pipefail

NAME="${ATOMICREQ_PG_NAME:-atomicreq-pg}"
PORT="${ATOMICREQ_PG_PORT:-5434}"
DB="${ATOMICREQ_PG_DB:-atomicreq}"
USER="${ATOMICREQ_PG_USER:-atomicreq}"
PASSWORD="${ATOMICREQ_PG_PASSWORD:-atomicreq}"

if ! docker inspect "$NAME" >/dev/null 2>&1; then
  docker run -d --name "$NAME" \
    -e POSTGRES_DB="$DB" \
    -e POSTGRES_USER="$USER" \
    -e POSTGRES_PASSWORD="$PASSWORD" \
    -p "127.0.0.1:${PORT}:5432" \
    postgres:17-alpine
fi

docker start "$NAME" >/dev/null 2>&1 || true

until docker exec "$NAME" pg_isready -U "$USER" -d "$DB" >/dev/null 2>&1; do
  sleep 1
done

if ! docker exec "$NAME" psql -U "$USER" -d "$DB" -tAc \
  "SELECT 1 FROM pg_database WHERE datname='${DB}_test'" | grep -q 1; then
  docker exec "$NAME" psql -U "$USER" -d "$DB" -c "CREATE DATABASE ${DB}_test;" >/dev/null
fi

echo "PostgreSQL ready: postgresql+psycopg://${USER}:${PASSWORD}@127.0.0.1:${PORT}/${DB}"
echo "Test database:   ${DB}_test"
