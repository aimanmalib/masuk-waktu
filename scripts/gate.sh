#!/usr/bin/env bash
# Single gate for Masuk Waktu: the web app's static tests and production build.
# The agent's offline tests (uv run pytest) and the measurement check (eval.score --check) join this file when they exist.
set -euo pipefail
cd "$(dirname "$0")/.."

[ -d node_modules ] || npm ci --no-audit --no-fund
npm test
npm run build
