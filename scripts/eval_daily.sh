#!/usr/bin/env bash
# Daily evaluation, run by cron (MASUK-WAKTU-EVAL): loads the keys, then works down eval/queue.json until the day's
# eval Neurons are used up. The queue picks up where it stopped, so running it again the next UTC day carries on.
# Cron has a bare PATH, so uv is found here; a second start while one is running exits at once (flock).
set -euo pipefail
cd "$(dirname "$0")/.."

keys="${MASUK_WAKTU_KEYS:-${XDG_CONFIG_HOME:-$HOME/.config}/masuk-waktu}"
set -a
. "$keys/sentry.env"
. "$keys/cloudflare.env"
set +a

uv="$(command -v uv || true)"
uv="${UV:-${uv:-$HOME/.local/bin/uv}}"
export PYDANTIC_AI_NO_BANNER=1
mkdir -p eval/raw
echo "eval_daily start $(date -u +%FT%TZ)"
exec flock -n eval/raw/.lock "$uv" run --locked --project agent python -m eval.run "$@"
