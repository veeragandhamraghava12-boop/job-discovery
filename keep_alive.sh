#!/bin/bash
# Wrapper that keeps all three processes alive.
# Called by launchd — restarts the whole group if any exits.
set -e
cd "$(dirname "$0")"

source .venv/bin/activate

# Free ports
/usr/sbin/lsof -ti:8000 | xargs kill -9 2>/dev/null || true
/usr/sbin/lsof -ti:3000 | xargs kill -9 2>/dev/null || true

# Run all three; --kill-others restarts everything if one dies
export PATH="/Users/raghavaveeragandham/.nvm/versions/node/v18.20.4/bin:$PATH"

npx concurrently --names "AGENT,API,UI" \
  --prefix-colors "cyan,green,magenta" --kill-others \
  "source .venv/bin/activate && python -m agent.main" \
  "source .venv/bin/activate && uvicorn api.main:app --port 8000" \
  "cd ui && npm start"
