<p align="center"><img src="docs/images/logo.svg" width="112" height="112" alt="Masuk Waktu"></p>

<h1 align="center">Masuk Waktu</h1>

<p align="center"><img src="https://img.shields.io/badge/Sentry%20Agent%20Tracing%20Challenge-entry-ff2f00" alt="Sentry Agent Tracing Challenge entry"> <img src="https://img.shields.io/badge/licence-MIT-181818" alt="Licence: MIT"> <img src="https://img.shields.io/badge/Built%20with-Llama-181818" alt="Built with Llama"></p>

<p align="center"><b>My prayer-time agent was five minutes early.</b><br>
<a href="https://masuk-waktu.sasateguh.com">Live demo</a> · <a href="https://youtu.be/w8xq5ix_UJA">▶︎ video, 90 s</a> · <a href="https://masuk-waktu.sasateguh.com/stage">Three agents, one question</a> · <a href="docs/MEASUREMENTS.md">Measurements</a> · <a href="#run-it-yourself">Run it</a> · <a href="#limits">Limits</a><br>
Built in Malaysia by <a href="https://github.com/aimanmalib">Aiman Malib</a></p>

Version 1 answered 34 of 156 golden-set questions right (21.8 %), and 82 of its wrong answers named a real JAKIM zone code for the wrong place.

Asked about Langkawi with the same empty reply from JAKIM, it said in English that the time was not available (trace
`3f8441ae6ea745dcab0fbedae4e81d62`) and in Malay that Maghrib was at 19:30 (trace `230c03ec7dd54db2a9dd80a4007dfe59`).
With an empty reply for every zone, it made up a time for 15 of 26 Malay questions and 2 of 26 English ones.

<p align="center"><img src="docs/images/demo.gif" width="800" alt="The home page with a recorded version 1 answer: the agent said Maghrib was at 18:58, stamped five minutes early, and JAKIM's time is 19:03; the sun touches the horizon at 18:58 and is below it at 19:03"></p>

Masuk Waktu is a small bilingual (Malay and English) agent that answers prayer-time questions for places in Malaysia. It
uses JAKIM's public e-Solat data, and it is built on Pydantic AI with Sentry Agent Tracing on every run. It is also a
tracing case study, written for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02) on DEV.

The first version did everything a dashboard would call healthy. The model picked a zone code, the tool fetched JAKIM's
times with HTTP 200, and the model wrote a confident answer. For Johor Bahru it picked `JHR01`, which is two islands off
the coast, and the answer was five minutes early. No span failed. The only way to see the mistake was to read what the
spans carried: the tool's arguments, the bytes it returned and the tokens each model call used.

## Judges: quick start (2 minutes)

1. Open the [live demo](https://masuk-waktu.sasateguh.com). The home page replays a recorded version 1
   answer next to JAKIM's time, then the three spans Sentry stored for it. Every one of them is green.
2. Go to [Ask the agent](https://masuk-waktu.sasateguh.com/try) and ask, in either language:
   - `Pukul berapa Maghrib di Johor Bahru hari ini?`
   - `When is Subuh in Kuching today?`
   - then a follow-up in the same box, such as `And tomorrow?`
   Each answer shows the zone it used, JAKIM's time and the steps the run took, with duration and tokens per step.
3. Open [the stage](https://masuk-waktu.sasateguh.com/stage) and press **Play**. One recorded question goes to all three
   versions side by side, span by span, with the numbers Sentry stored. Then pick **Langkawi** and play it in English and in Malay:
   the same empty reply from JAKIM, and only the Malay answer makes up a time.

No account is needed. The live agent is version 3.2 only; versions 1, 2 and 3 appear as recorded runs. When the free
allowance is used up, the Ask page says so and shows a recorded version 3.2 answer instead, with its date and trace ID
([Limits](#limits)).

<p align="center"><img src="docs/images/home-desktop.png" width="720" alt="Masuk Waktu home page on a desktop browser"> <img src="docs/images/stage-iphone.png" width="240" alt="The stage on an iPhone: version 1's spans for the Johor Bahru question, each with duration, tokens and status ok"></p>

## How it works

- **The agent** (`agent/`) is a FastAPI service around a Pydantic AI agent. The models are Meta's Llama 3 models on
  Cloudflare Workers AI. JAKIM is read through a small client with a shared pace and a SQLite cache.
- **Three versions**, each a Sentry release (`masuk-waktu@1.0.0`, `2.0.0`, `3.0.0`), scored on the same golden set:
  - *v1* gives the model one tool, `get_prayer_times(zone, period)`, and lets it choose the zone code itself.
  - *v2* keeps that tool and pastes JAKIM's whole zone table into the prompt.
  - *v3* adds `find_zone(place)`, which matches the place to JAKIM's own zone text before any model sees it. The time tool
    then accepts only a zone that lookup returned and sends back one day's row. Last, a grounding check refuses an answer
    whose times did not come from the tool.
  - *v3.1* (`3.1.0`, then `3.1.1`) is version 3 with one more check: an answer with no tool call behind it may only ask for a
    place or decline. It also answers in the language of the question.
  - *v3.2* (`3.2.0`, the live demo) looks up only a place the visitor wrote. For a whole state, an unknown place or no place,
    code ends the run with a fixed question back that lists JAKIM's zones, without a second model call.
- **What Sentry sees.** The spans (`invoke_agent`, `chat`, `execute_tool`, token usage) come from the SDK's Pydantic AI
  integration. My code adds the version, the model, the case and its expected zone to every span. After scoring, it adds
  the verdict, so "right" and "wrong place" can be filtered in Sentry. Failures I raise myself are grouped as one
  issue per class. Follow-up questions share a conversation id, so a three-turn chat is one conversation in Sentry.
- **The web app** (`app/`, Next.js) is the only thing a browser talks to. `/api/ask` forwards a question to the agent,
  with a rate limit per visitor. User info, cookies, headers and request bodies are not sent to Sentry, and IP addresses
  are not stored.

Why each choice was made, and how to undo it: [docs/02-DECISIONS.md](docs/02-DECISIONS.md).

## What I measured

Every number here and on the site comes from [the measurements page](docs/MEASUREMENTS.md). `eval/score.py` writes that
file from the result files in `eval/results/`, and the gate fails if the two disagree. A case is right when the answer
gives JAKIM's time for the prayer and day asked, and the last tool call was for the expected zone.

<p align="center"><img src="docs/images/home-versions.png" width="800" alt="The home page's results: version 1 right on 34 of 156 answers (21.8 %), version 2 on 52 of 52, version 3 on 51 of 52 (98.1 %), with Neurons per answer and p95 seconds for each; under them, version 2 gave a time for 3 of 3 questions that have no answer and version 3 for none"></p>

- **Version 1, Llama 3.3 70B, three repeats:** 34 right out of 156 answers (21.8 %). Of the wrong ones, 82 used a real
  zone code for the wrong place and 40 used a code that does not exist. Other models on the same 52 questions: Llama 3.1 8B
  got 6 right, GLM 4.7 Flash 9 and Mistral Small 3.1 12. Choosing the zone was the hard part for all of them.
- **Version 2, JAKIM's zone table in the prompt:** 52 of 52 right (100.0 %) on the 70B model. The price is the prompt: a
  median of 3,912 tokens per answer against 992 for version 1, and 119.6 Neurons per answer against 44.8. On the special
  cases it still gave Johor Bahru's time for a place outside Malaysia, and it did not ask back when no place was given.
- **Version 3, zone lookup and a grounding check:** 51 of 52 right (98.1 %) on the 70B model, at 85.4 Neurons per answer
  and 6.9 s at p95. The one miss was an error, not a wrong place. It declined the place outside Malaysia and asked back
  when no place was given; a name that fits two zones ended in an error instead of a question. On Llama 3.1 8B it got 123
  of 156 (78.8 %), and all 33 misses were errors, so the live demo runs the 70B model.
- **Conversations.** Version 3 on the 70B model got 30 of 30 turns right over 10 three-turn conversations, including 20 of
  20 follow-ups answered without a new place lookup.
- **Version 3.2, before it went live:** 52 of 52 right on the golden set at 86.3 Neurons per answer, and 30 of 30 conversation
  turns.
- **Sentry agrees with my own files.** Every evaluation trace was read back from the Sentry API (`eval/sentry_pull.py`).
  Token counts match the result files on every trace. Over 572 golden-set traces the result file's time is a median
  4.2 ms longer than the `invoke_agent` span, the largest gap 364.6 ms, and the gap is reported, not hidden.
- **The live site.** 20 golden-set questions asked through the public site, on a phone view (WebKit) and a laptop view
  (Chromium): 20 of 20 right on each, p95 4.0 s on the laptop and 8.5 s on the phone, above my 8 s target.

## Run it yourself

You need Docker, a Cloudflare account with Workers AI (the free plan is enough) and, if you want traces, a Sentry project.

```bash
git clone https://github.com/aimanmalib/masuk-waktu.git && cd masuk-waktu
cp .env.example .env    # CF_ACCOUNT_ID, CF_API_TOKEN, and SENTRY_DSN for traces
docker compose -f deploy/compose.local.yaml up --build
```

Then open <http://localhost:3000>. Without a DSN the agent still answers and sends nothing. Local runs use the `dev`
Neuron cap in `agent/config/limits.json`.

To repeat one finding with no key, no model call and no answer key, list every recorded answer that gives a time although no
timetable came back (you need [uv](https://docs.astral.sh/uv/)). It finds 11, all by version 1 and all to questions in Malay;
it counts the two runs where the timetable was always empty apart (13 and 17 of 52):

```bash
uv run --project agent python -m eval.unsourced
```

Prices, caps, prompts, zone aliases and every visible sentence live in config and message files, not in code. The table
in the [development notes](docs/DEVELOPMENT.md) says which file holds what.

## Tests

```bash
bash scripts/gate.sh          # agent tests, result-file checks, web static tests, production build
(cd agent && uv run pytest)   # agent only: offline, no keys, no network
npm run e2e                   # judge path and layout floor in WebKit (iPhone 13) and Chromium
```

The agent tests use Pydantic AI's test models, so they never call a real model. The evaluation itself
(`eval/run.py`) is the only thing that does, under a daily Neuron cap.

## Limits

- On 24 [off-script questions](docs/MEASUREMENTS.md#off-script-questions-what-the-golden-set-missed) (a whole state, no town, off topic) version 3 got 10 right, version 3.1
  16 and version 3.2 all 24. Version 3.2 was built against the misses of 3.1, so for it that set is a regression test: questions
  nobody has tried yet may still go wrong.
- Version 2 got 5 of those 24. It gave a time for 5 of the 15 questions that called for a question back or a refusal. The run is not a
  clean comparison: JAKIM's `week` timetable was failing that day, and 6 of the 24 ended in an error because of it.
- Places in Malaysia only, matched to JAKIM's prayer-time zones. A place that fits no zone, or fits two, should get a
  question back instead of a guess.
- Only days JAKIM publishes: today, tomorrow and dates near them.
- The live agent runs on a free daily allowance. When it is used up, it says so and shows an answer it gave earlier, with its date
  and trace ID.
- The v1 answers on the stage are recorded failures, kept on purpose. The v2 and v3 answers there are recordings too,
  with the times of the day they ran. Do not use any of them for prayer.
- Masuk Waktu does not issue religious rulings. Times come from JAKIM e-Solat for the zone shown; check with your local
  mosque or JAKIM if unsure. It is not an official JAKIM service and is not endorsed by JAKIM.

## Credits

- Prayer times: JAKIM's public [e-Solat](https://www.e-solat.gov.my) data.
- Tracing: [Sentry](https://sentry.io) and its Pydantic AI integration. Agent framework: [Pydantic AI](https://ai.pydantic.dev).
- Models: Cloudflare Workers AI (Llama, Mistral Small 3.1 and GLM 4.7 Flash in the evaluation; Llama 3.3 70B live). **Built with Llama**: Llama 3.3 70B and Llama 3.1 8B are licensed under the Llama 3.3 and
  Llama 3.1 Community Licenses, Copyright © Meta Platforms, Inc.
- Fonts: Figtree and Geist Mono (SIL OFL 1.1).

## Third-party code

The repository started from our own starter kit (design tokens, layout components, test floor, deploy template), copied
after the event began, and uses a few shadcn/ui components. What came from where, with versions and licences:
[THIRD_PARTY.md](THIRD_PARTY.md).

## Licence

[MIT](LICENSE). Contributions: [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md).
