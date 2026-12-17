# Third-party code

Code and assets in this repository that we did not write. Everything else was written for this entry.

## Copied into the repository

| Path | Source | Licence | Changes |
|---|---|---|---|
| `components/ui/{badge,button,input,label,sonner}.tsx` | [shadcn-ui/ui](https://github.com/shadcn-ui/ui) @ `0e5b2e621a9ee4cf6a604bbe6c5c0d5b70561eb4`, added with `shadcn` CLI 4.23.1 (style `new-york`) | MIT, © 2023 shadcn (`components/ui/LICENSE-shadcn.md`) | Sizes raised to the 44 px touch floor; colours limited to tokens; dark-mode classes and `next-themes` removed (one theme). `label.tsx` is unchanged. |
| `public/fonts/figtree-latin.woff2` | [Figtree](https://github.com/erikdkennedy/figtree) | SIL OFL 1.1 (`public/fonts/OFL-Figtree.txt`) | Latin subset, variable weight |
| `public/fonts/geist-mono-latin.woff2` | [Geist Mono](https://github.com/vercel/geist-font) | SIL OFL 1.1 (`public/fonts/OFL-GeistMono.txt`) | Latin subset, variable weight |

## Installed from npm (not copied)

| Package | Version | Licence |
|---|---|---|
| next | 16.4.6 | MIT |
| react, react-dom | 19.3.1 | MIT |
| tailwindcss, @tailwindcss/postcss | 4.3.5 | MIT |
| motion | 14.14.0 | MIT |
| radix-ui | 1.8.1 | MIT |
| cn | 0.5.2 | MIT |
| class-variance-authority | 0.7.1 | Apache-2.0 |
| lucide-react | 1.83.0 | ISC |
| sonner | 2.0.8 | MIT |
| @playwright/test (tests only) | 1.65.1 | Apache-2.0 |
| typescript (build only) | 5.9.3 | Apache-2.0 |

Licences were read from each package's `package.json` in `node_modules` at install time.

## Installed from PyPI (not copied)

| Package | Version | Licence |
|---|---|---|
| pydantic-ai-slim (with the `openai` extra) | 2.81.0 | MIT |
| sentry-sdk | 3.1.0 | MIT |
| fastapi | 0.168.1 | MIT |
| uvicorn | 0.57.0 | BSD-3-Clause |
| httpx | 0.29.0 | BSD-3-Clause |
| pytest (tests only) | 9.2.0 | MIT |

Direct dependencies only; `agent/uv.lock` pins the full tree.

## Data

| File | Source | Changes |
|---|---|---|
| `agent/data/zones.json` | Zone list on JAKIM's [prayer-time page](https://www.e-solat.gov.my/index.php?siteId=24&pageId=24), read 2026-12-16 | JAKIM's text is kept in `text`; `places` is the same text split into single names |
| `agent/data/aliases.json` | Written for this entry; each row names its source in `sumber` | |

## Our own pre-event code

This repository started from our own starter kit (`mula/app` at kit commit `11799f28398b2f0e8bb349bbae3a26566248f57b`, copied 2026-12-16): design tokens, `components/kit`, the test floor, the deploy template and a sample product (`components/product`, `messages/`, `data/demo.json`).
Replaced during the event: the sample product (`components/product/*`, `lib/run.ts`, `lib/config.ts`, `data/demo.json`),
every sentence in `messages/en.json` and `messages/ms.json`, the pages under `app/(site)/`, the share card text, the judge-path and
floor tests (`tests/e2e/`), `kit.config.json`, `.gitignore`, `.dockerignore`, `scripts/gate.sh` and the play-button lookup in `scripts/shots.mjs`. Unchanged from the kit: design
tokens and their generator (which now also writes the README logo `docs/images/logo.svg`), `components/kit` (one line in `stepper.tsx` lets long span names wrap), `components/ui`, `deploy/`, `Dockerfile`.
