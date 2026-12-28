# Development

## Run the web app

```bash
npm ci
npm run build
npm run start        # http://localhost:3000
```

Node 22 or newer. `npm run dev` for development.

## Change it without touching code

| What | Where |
|---|---|
| Name, event, URL, links to video and source, accent colour, corner radius, languages | `kit.config.json` |
| Every visible sentence, in English and Malay | `messages/en.json`, `messages/ms.json` |
| Example questions, the honest-limits list | `data/demo.json` |
| Which recorded runs the stage and home page replay, replay pace | `eval/stage_spec.json` → `python -m eval.export_stage [--pull]` writes `data/stage.json` |
| Which recorded answers the Ask page shows when the free allowance is used up | `recorded` in `eval/stage_spec.json` → `python -m eval.export_recorded` writes `data/recorded.json` |
| Pace of the home page scene: wait, turning the clock back, starting clock, last minutes | `data/demo.json` → `hero` |
| Light, dark, or following the device | `kit.config.json` → `theme` (`light`, `dark`, `auto`), then `npm run tokens` |
| Agent versions, model, tool-call cap, conversation length | `agent/config/agent.json` |
| Workers AI model ids and Neuron rates | `agent/config/models.json` |
| Daily Neuron caps, question length, web rate limit | `agent/config/limits.json` |
| Daily canary: its questions, the site it asks; its Sentry environment and ticket life | `eval/canary.json`; `agent/config/canary.json` |
| What the agent may say without a tool call, its fixed sentences, places that are also everyday words, how it tells Malay from English | `agent/config/answers.json` |
| Off-script questions asked before and after a new version, and the versions asked without the site | `eval/offscript.json` |
| The morning JAKIM's `week` period failed: trace ids, the one quoted, the questions asked after the fix | `eval/incident.json` → `python -m eval.incident --write` |
| What Sentry receives, which failures are grouped | `agent/config/sentry.json` |
| What each agent version is told | `agent/prompts/` |
| JAKIM address, request pace, cache lifetime, prayer names | `agent/config/jakim.json` |
| Everyday place names and the JAKIM zone they belong to | `agent/data/aliases.json` |
| Fonts, type scale, spacing, base colours | `design/tokens.json`, then `npm run tokens` |

The design rules are in [DESIGN.md](../DESIGN.md).

## Agent

Python 3.12 with [uv](https://docs.astral.sh/uv/), in `agent/`. `cd agent && uv sync` installs the locked versions.
The service is `uv run uvicorn --factory masuk_waktu.api:create_app`; the variables it reads are in `.env.example`.
`agent/data/zones.json` is generated, not typed: `uv run --project agent python scripts/import_zones.py` reads JAKIM's
zone list (one request) and rewrites it. Review the diff before committing.
`eval/golden.json` (the question set every agent version is scored on) is generated too: edit `eval/golden_spec.json`, then
`uv run --project agent python scripts/build_golden.py`; a test fails if the committed file and the builder disagree.

## Tests

```bash
bash scripts/gate.sh # the single gate: agent tests, static tests, production build
(cd agent && uv run pytest)  # agent only: offline, no keys and no network needed
npm test             # no colour or size outside tokens, same keys in every language, motion rules
npm run e2e          # judge path + visual floor, WebKit iPhone 13 and Chromium 1440 (needs a build)
```

The e2e suite walks `/` → `/try` → `/stage` (on `/try` the real `/api/ask` route calls `tests/e2e/agent-stub.mjs`, which serves
`tests/fixtures/ask`; `agent/tests/test_api_web.py` holds those fixtures to the agent's real replies), the stage replay, the language switch and reduced motion. The floor checks
every page at 320 px and in both languages: no horizontal overflow, every tappable thing at least 44 px, clean console.

## Deploy

`Dockerfile` builds a standalone image. `deploy/` holds a compose file, a Traefik route with compression, and
`deploy.sh` (build, start, verify, roll back). Copy `deploy/site.env.example` to `deploy/site.env` first.

Two images share one tag: `masuk-waktu-web` (the root `Dockerfile`) and `masuk-waktu-agent` (`agent/Dockerfile`, one
uvicorn worker). Only the web container is on the proxy network; the agent sits on the project network
(`masuk-waktu-net`) and reads its keys at run time from `KEYS_DIR/sentry.env` and `KEYS_DIR/cloudflare.env` (mode 600,
never in the image). `DATA_DIR` holds the JAKIM cache and the Neuron ledger, shared with the daily evaluation. After a
deploy, `/api/healthz` must answer 200, which it does only when the web container reaches the agent.

End-to-end tests against the deployed site instead of a local build and stub agent:
`E2E_BASE_URL=https://… E2E_USER=… E2E_PASS=… npx playwright test judge-path floor` (the real agent answers).

The Sentry issue alert and the "Masuk Waktu by release" dashboard are created by `scripts/sentry_setup.py --apply`
(found by name, so a second run changes nothing). To move, resize or change a widget, edit it in `agent/config/sentry.json` and run the
script again: without `--apply` it lists what would change.

## README pictures

`docs/images/logo.svg` is written by `npm run tokens` (the same mark as the favicon). The GIF and the two screenshots come
from the running site, never drawn: `node scripts/readme_media.mjs <base-url> <out-dir>` (set `E2E_USER`/`E2E_PASS` for a
site behind basic auth), then `python3 scripts/frames_to_gif.py <out-dir>/frames docs/images/demo.gif 800` (needs Pillow).
`tests/readme.test.mjs` fails when a number in the README prose is not in `docs/MEASUREMENTS.md`, or a file it points to is missing.
