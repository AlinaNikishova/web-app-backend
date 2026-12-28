#!/bin/sh
# Сначала обновляем схему базы, затем запускаем сервер
set -e
alembic upgrade head
# Статусы отчётов хранятся в памяти, поэтому процесс сервера один
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
