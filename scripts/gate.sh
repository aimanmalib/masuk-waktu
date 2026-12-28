#!/usr/bin/env bash
# Single gate for Masuk Waktu: the agent's offline tests, then the web app's static tests and production build.
set -euo pipefail
cd "$(dirname "$0")/.."

(cd agent && uv run --locked pytest -q)
# Result files well formed, and docs/MEASUREMENTS.md exactly what eval/score.py writes from them.
uv run --locked --project agent python -m eval.score --check
# What version 1 put in the tool call and wrote from an empty result (same result files), and what Sentry says the calls cost.
uv run --locked --project agent python -m eval.argument --check
uv run --locked --project agent python -m eval.sentry_cost --check
# Version 1 with a timetable that is always empty (passes while there are no answers yet).
uv run --locked --project agent python -m eval.empty_tool --check
# Every time given with no timetable behind it, found without an answer key (same result files).
uv run --locked --project agent python -m eval.unsourced --check
# data/stage.json (the /stage replay) exactly what eval/export_stage.py writes from the result and trace files.
uv run --locked --project agent python -m eval.export_stage --check
# data/recorded.json (the answers /try shows when the free allowance is used up) exactly what eval/export_recorded.py writes.
uv run --locked --project agent python -m eval.export_recorded --check
# The H5 section (Sentry spans read back and compared with the result files) matches the committed eval/sentry files.
uv run --locked --project agent python -m eval.sentry_pull --check
# The H8 section (questions asked through the deployed site) matches the committed eval/live files.
uv run --locked --project agent python -m eval.live --check
# The canary section (the live demo asked every morning) matches the committed eval/canary files.
uv run --locked --project agent python -m eval.canary --check
# The incident section (JAKIM's weekly timetable down, before and after the fix) matches the committed eval/live/incident files.
uv run --locked --project agent python -m eval.incident --check
# The off-script section (questions the golden set does not have) matches the committed eval/results/offscript files.
uv run --locked --project agent python -m eval.offscript --check

[ -d node_modules ] || npm ci --no-audit --no-fund
npm test
npm run build
