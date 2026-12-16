#!/usr/bin/env bash
# Single gate for Masuk Waktu: the agent's offline tests, then the web app's static tests and production build.
set -euo pipefail
cd "$(dirname "$0")/.."

(cd agent && uv run --locked pytest -q)
# Result files well formed, and docs/MEASUREMENTS.md exactly what eval/score.py writes from them.
uv run --locked --project agent python -m eval.score --check

[ -d node_modules ] || npm ci --no-audit --no-fund
npm test
npm run build
