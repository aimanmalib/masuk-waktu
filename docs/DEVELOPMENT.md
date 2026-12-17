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
| Agent versions, model, tool-call cap, conversation length | `agent/config/agent.json` |
| Workers AI model ids and Neuron rates | `agent/config/models.json` |
| Daily Neuron caps, question length, web rate limit | `agent/config/limits.json` |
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
