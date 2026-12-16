#!/usr/bin/env bash
# Single gate for Masuk Waktu: the agent's offline tests, then the web app's static tests and production build.
# The measurement check (eval.score --check) joins this file when it exists.
set -euo pipefail
cd "$(dirname "$0")/.."

(cd agent && uv run --locked pytest -q)

[ -d node_modules ] || npm ci --no-audit --no-fund
npm test
npm run build
