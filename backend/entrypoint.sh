#!/usr/bin/env bash
# Apply database migrations, then start the API. Running migrations on start
# keeps the schema in sync without a separate manual step for the MVP.
set -euo pipefail

echo "Applying database migrations..."
alembic upgrade head

echo "Starting Forkfolio API on 0.0.0.0:8000 (published to 127.0.0.1 by Compose)..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
