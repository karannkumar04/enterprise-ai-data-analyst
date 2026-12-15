#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
python3 -c "import sys; sys.exit(sys.version_info < (3, 11))" || { echo "Python 3.11 or newer is needed."; exit 1; }
[ -f .env ] || cp .env.example .env
[ -d backend/.venv ] || python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -q -r backend/requirements-dev.txt
cd frontend && npm install && npm run build
echo "Setup finished. Next: edit .env, start MySQL, then run ./start.sh"
