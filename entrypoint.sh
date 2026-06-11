#!/usr/bin/env bash
set -e

# Apply database migrations, then launch the API.
echo "Running database migrations..."
alembic upgrade head

echo "Starting API server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
