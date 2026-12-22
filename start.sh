#!/bin/bash
set -e
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  sed "s/your-secret-here/$(openssl rand -hex 24)/" .env.example > .env
  echo "Created .env with a random INTERNAL_SECRET"
fi

[ -n "$1" ] && export JOB_PROFILE="$1"   # ./start.sh mobile

source .venv/bin/activate

# Free ports if already occupied
lsof -ti:8000 | xargs kill -9 2>/dev/null || true
lsof -ti:3000 | xargs kill -9 2>/dev/null || true

npm list -g concurrently>/dev/null 2>&1 || npm i -g concurrently

export NODE_OPTIONS="--max-old-space-size=4096"

concurrently --names "AGENT,API,UI" \
  --prefix-colors "cyan,green,magenta" --kill-others \
  "source .venv/bin/activate && python -m agent.main" \
  "source .venv/bin/activate && uvicorn api.main:app --port 8000" \
  "cd ui && npm start"
