#!/usr/bin/env sh
set -e
cd "$(dirname "$0")/backend"
.venv/bin/python -m app.migrate
echo "Open http://localhost:8000"
exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
