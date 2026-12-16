# Decisions

Short records of choices made while building Masuk Waktu. Each says why, and how to undo it.

## D1. Web on our starter kit, agent as a separate Python service (16 Dec 2026)

- **Decision:** the site (`/`, `/try`, `/stage`, `/dev`) is our own Next.js starter kit, copied at the start of the build
  (`THIRD_PARTY.md`, "Our own pre-event code"); every sample text, sample data file and sample product component was replaced.
  The agent will be a Python 3.12 service in `agent/` (Pydantic AI + Sentry Python SDK), called only by the web server
  (`app/api/ask/route.ts` → `http://agent:8000/ask`), never by the browser.
- **Why:** the kit already carries the design tokens, the judge-path and 320 px floor tests, and the deploy template, so build
  time goes to the agent and the traces. Pydantic AI is instrumented by Sentry's Python integration without hand-written spans.
- **Stack pinned:** Next 16.4.6, React 19.3.1, Tailwind 4.3.5 (`package-lock.json`); Python side pinned in `agent/uv.lock` when it lands.
- **Undo:** one FastAPI service that also serves static HTML, if the two-service setup gets in the way.

## D2. Until the agent exists, the site shows one recorded probe and says so (16 Dec 2026)

- **Decision:** the home page and `/stage` replay one run recorded on 13 Dec 2026 before the build began: Llama 3.3 70B asked
  for Maghrib in Johor Bahru, chose zone `JHR01` (Pulau Aur and Pulau Pemanggil) and answered 18:57, while JAKIM gives 19:01
  for Johor Bahru (`JHR02`). The values live in `data/demo.json`. `/try` says the live agent is not open yet and lists the
  questions it will take. The notice strip and the build table both say what is recorded and what is not built.
- **Why:** the problem sentence needs its evidence on the first screen, and nothing on the page may pretend to be live.
  Span replay pace (`ms` in `data/demo.json`) is presentation timing, not a measured duration, and is not shown as a number.
- **Undo:** replaced by real recorded runs (`data/stage.json` from `eval/export_stage.py`) and the live agent on `/try`.

## D3. Repository hygiene for a repository that will be public (16 Dec 2026)

- **Decision:** `.gitignore` keeps every line of the first commit and adds the kit's build outputs; `!.env.example` is the last
  line so the example file stays tracked. `.dockerignore` adds `eval/`, `docs/`, `video/` and `.git` on top of the same list.
- **Why:** local notes, secrets, raw evaluation output and build artefacts must never reach git or an image.
- **Undo:** edit the two files.

## D4. Private preview deploy behind basic auth (16 Dec 2026)

- **Decision:** the site runs at `https://masuk-waktu.sasateguh.com` (Cloudflare proxied, Traefik on the origin with its own
  Let's Encrypt certificate) behind HTTP basic auth until launch; `/post/` (images for the write-up) is a separate router with
  no login. `deploy.sh` reads an optional private login file named by `BASIC_AUTH_ENV` in the git-ignored `deploy/site.env`,
  parses it (never sources it: the hash contains `$`) and uses it for its own checks through a curl config on stdin. Launch =
  empty `BASIC_AUTH_ENV` and deploy: the route then renders with no auth line at all (tested both ways in `tests/deploy.test.mjs`).
  The compose service key is `masuk-waktu-web` (not `web`), capped at 0.5 CPU and 512 MB, labelled with the entry slug.
  The healthcheck probes every 2 s while starting and every 2 minutes after.
- **Why:** nothing half-built should be public before the write-up, yet the post images need a public URL. On a shared Docker
  network every compose service key is a network-wide alias, so a bare `web` would answer for other projects.
- **Undo:** `bash deploy/deploy.sh --rollback` (previous image is held by a stopped container); remove the route file from the
  proxy and the DNS record to take the site down.
