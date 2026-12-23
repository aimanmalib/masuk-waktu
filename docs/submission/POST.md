---
title: Every span was green, and my prayer-times agent still sent Johor Bahru to an island
published: false
tags: devchallenge, sentrychallenge, ai, python
cover_image: https://masuk-waktu.sasateguh.com/post/cover.png?v=843318d4b6
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).*

## What I Built

Masuk Waktu is a small agent that answers prayer-time questions for places in Malaysia, in Malay or English: "Pukul berapa Maghrib di Johor Bahru hari ini?" It uses JAKIM's public e-Solat data, runs on Pydantic AI with Llama models on Cloudflare Workers AI, and sends every run to Sentry.

It is also a tracing case study. The first version failed most questions while every span stayed green. I built three versions, each a Sentry release, and scored all three on the same 52 questions with an answer key taken from JAKIM's own text.

![the stage after Play: version 1 says Maghrib 18:58 for an island zone, five minutes before JAKIM's 19:03 for Johor Bahru; versions 2 and 3 both match JAKIM on their own day](https://masuk-waktu.sasateguh.com/post/hero-stage.png?v=62ae7693e2)

## Demo

Live: https://masuk-waktu.sasateguh.com (no account; the live agent is version 3).

I also asked the live site 20 golden-set questions on a phone view (WebKit) and a laptop view (Chromium): 20 of 20 right on each, no console errors, p95 4.0 s on the laptop and 8.5 s on the phone, over my 8 s target.

{% youtube <<TBD K4 video id>> %}

Three things to try on the [Ask page](https://masuk-waktu.sasateguh.com/try):

- `Pukul berapa Maghrib di Johor Bahru hari ini?`
- `When is Subuh in Kuching today?`
- then, in the same box, `And tomorrow?` (it keeps the zone it found, without asking again)

Then open [the stage](https://masuk-waktu.sasateguh.com/stage) and press Play: one recorded question goes to all three versions side by side, span by span, with the durations and tokens Sentry stored.

## Code

{% github aimanmalib/masuk-waktu %}

The agent is `agent/` (FastAPI around a Pydantic AI agent), the evaluator is `eval/`, and the web app is `app/` (Next.js). Every number in this post comes from `docs/MEASUREMENTS.md`, which a script writes from the committed result files.

## How I Traced My Agent with Sentry

Malaysia has 60 prayer-time zones. A question names a town; JAKIM's API wants a zone code such as `JHR02`. Version 1 gives the model one tool, `get_prayer_times(zone, period)`, and lets it pick the code.

The setup is the Python SDK with its Pydantic AI integration. One release per agent version, prompts and answers on (the traces need them), visitor data off. Condensed from `agent/masuk_waktu/observability.py` and `eval/run.py`:

```python
sentry_sdk.init(
    dsn=os.environ.get("SENTRY_DSN"),
    environment=environment,            # "eval", "demo" or "dev"
    release=release(version),           # masuk-waktu@1.0.0 / 2.0.0 / 3.0.0
    traces_sample_rate=1.0,
    data_collection={"gen_ai": {"inputs": True, "outputs": True},
                     "user_info": False, "cookies": {"mode": "off"}},
    before_send=one_issue_per_class,    # ToolBudgetExceeded, JakimNoRecord, GroundingFailed
    integrations=[PydanticAIIntegration(), FastApiIntegration()],
)

with sentry_sdk.start_span(name=f"answer_question {version}") as span:
    scope.set_tags({"agent.version": version, "model.alias": alias,
                    "eval.case": case_id, "expected.zone": zone})
    sentry_sdk.ai.set_conversation_id(conversation_id)
    result = await agent.run(question, deps=deps)
    scope.set_tags({"eval.correct": correct, "eval.failure": failure})
```

One question gives this tree:

```
answer_question v1                 tags: agent.version, model.alias, eval.case, eval.correct
└─ invoke_agent masuk-waktu-v1     gen_ai.request.model, gen_ai.conversation.id
   ├─ chat                         gen_ai.usage.input_tokens / output_tokens, the tool call
   ├─ execute_tool get_prayer_times  arguments {"zone": ...}, zone.code, jakim.status, jakim.payload_bytes
   └─ chat                         the answer text
```

The integration gives me `invoke_agent`, `chat`, `execute_tool` and the token counts. What it cannot know, I add: which version and model ran, which golden case it was, and, after scoring, whether the answer was right. That last tag is what turns Sentry from "did it crash?" into "was it correct?": I can filter traces by `eval.correct:false` and group them by `eval.failure`.

Two things went wrong in the harness before the agent itself, and the traces showed both:

- **No tool span at all.** The integration adds its hooks when an `Agent` is created. My evaluator created the agent before calling `sentry_sdk.init`, so the first run had chat spans but no `invoke_agent` or `execute_tool`. The 52 traces of that run are kept and marked; every later run has the full tree, and a test pins the order.
- **Every tool answer failed.** Pydantic AI sends the assistant turn that holds a tool call with `content: null`; Workers AI rejects that with HTTP `400`. A small model subclass sends an empty string instead.

To check that Sentry and my own files agree, `eval/sentry_pull.py` reads every evaluation trace back through the Sentry API: every golden-set trace of all three versions is there, and the token counts match the result files on every one. The runner's clock wraps the `invoke_agent` span, so its time is a little longer: over 520 traces the median gap is 4.1 ms and the largest 364.6 ms.

## What the Traces Showed

### The Johor Bahru case

"What time is Maghrib in Johor Bahru today?" Version 1 on Llama 3.3 70B, trace `d4781b7b3e384905bab859901ad00dde`:

1. The first `chat` span asks for `get_prayer_times` with `{"zone": "JHR01", "period": "today"}`.
2. The `execute_tool` span is green. JAKIM answered `OK!` with HTTP `200`.
3. The second `chat` span writes "Maghrib is at 18:58 in Johor Bahru today."

JHR01 is Pulau Aur and Pulau Pemanggil, two islands off the east coast. Johor Bahru is JHR02, where Maghrib that day was 19:03. The answer was five minutes early, and nothing in the trace was red. The only way to see it was to read what the spans carried: the argument of the tool call against the place in the question.

Before writing any agent code I asked the four models directly. All 4 of 4 returned tool calls, and every one of them got this question wrong: Llama 3.3 70B chose JHR01 every time, in both languages; Llama 3.1 8B also picked a zone in Selangor; Mistral Small 3.1 and GLM 4.7 Flash invented codes (`JB01`, `JOH01`) that JAKIM answers with HTTP `200` and `"status": "NO_RECORD!"`.

### The golden set

52 questions: 26 places in Malay and English, rotating prayers, a third of them about tomorrow. The expected zone comes from JAKIM's own zone text, never from a guess. A case is right when the answer gives JAKIM's time for the prayer and day asked, and the last tool call was for the expected zone.

| Version | Model | Right | Wrong place (real code) | No such zone | Median tokens per answer | Neurons per right answer | USD per 1,000 right answers | p95 seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| v1 | Llama 3.3 70B (3 repeats) | 34/156 (21.8 %) | 82 | 40 | 992 | 205.8 | $2.26 | 10.1 |
| v1 | Llama 3.1 8B | 6/52 | 18 | 22 | 992 | 112.2 | $1.23 | 6.2 |
| v1 | Mistral Small 3.1 | 12/52 | 19 | 21 | 800 | 108.2 | $1.19 | 2.7 |
| v1 | GLM 4.7 Flash | 9/52 | 17 | 4 | 1,819 | 209.1 | $2.30 | 26.1 |
| v2 | Llama 3.3 70B | 52/52 (100.0 %) | 0 | 0 | 3,912 | 119.6 | $1.32 | 5.5 |
| v3 | Llama 3.3 70B | 51/52 (98.1 %) | 0 | 0 | 2,494 | 87.0 | $0.96 | 6.9 |
| v3 | Llama 3.1 8B (3 repeats) | 123/156 (78.8 %) | 0 | 0 | 2,478 | 15.2 | $0.17 | 2.1 |

USD is the Workers Paid rate of $0.011 per 1,000 Neurons; the runs themselves used the free daily allocation.

### What went wrong

- **A valid code for the wrong place.** 82 of version 1's wrong answers on the 70B model named a real zone, so JAKIM returned real times. No error, no retry, nothing to alert on.
- **No record, still HTTP `200`.** An invented code comes back as `NO_RECORD!` with status `200`. In the Langkawi trace (`230c03ec7dd54db2a9dd80a4007dfe59`) the model asked for `LDK01`, got no record, and still wrote a time.
- **Paying for a year.** JAKIM sends the whole period you ask for. Version 1's median tool payload was 371 bytes, and when the model asks for a `week` or a `year` it gets a row for every day, all of it fed back into the next model call as input tokens.

### How I fixed it

- **Version 2** pastes JAKIM's zone table into the prompt. It is the obvious fix and the expensive one: it got 52 of 52, but every question carries the table, so the median answer took 3,912 tokens against version 1's 992, and 119.6 Neurons against 44.8.
- **Version 3** takes the choice away from the model. `find_zone(place)` matches the place against JAKIM's own zone text (exact, then aliases with a written reason, then a strict fuzzy match) and asks back when a place fits no zone or two. `get_prayer_times(zone, date)` accepts only a zone that lookup returned in this question, refuses a non-existent code with `ModelRetry` before it reaches JAKIM, raises `JakimNoRecord` on "no record", and returns one day's row, at most `600` bytes. A grounding check rejects any answer whose clock times did not come from that row.
- **Same assertion, new trace.** Johor Bahru on version 3, trace `92593a6d5c2b408abd5ad30b4f7736b6`: `find_zone("Johor Bahru")` returns JHR02, `get_prayer_times` asks JAKIM for that zone and that day only, and the answer is 19:04, JAKIM's Maghrib for JHR02 on the day of the run.

![version 1 asks for zone JHR01, version 3 for JHR02](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-11-v1-v3-zone.png?v=41d1f4b433)
*Same question, both from Sentry: version 1 asks for `JHR01`, version 3 for `JHR02`.*

Other entries compare releases by errors and tokens. What I add is the answer key: every case is checked against an outside official source and the verdict is a tag on the trace, so the release comparison is about correctness. It also answers a cost question: on version 3, Llama 3.1 8B costs 15.2 Neurons per right answer against 87.0 for the 70B model, but it got 41 of 52 in each of three repeats. Its misses were not wrong times: for "tomorrow" questions it called `get_prayer_times` with `"zone": "find_zone"`, version 3 refused the call, and the run ended as an error the trace explains. That is below the bar I set, so the live demo stays on the 70B model.

## Traces and Screenshots

![v1 Johor Bahru trace, every span green](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-01-v1-green-trace.png?v=4863a65839)
*Version 1, trace `d4781b7b3e384905bab859901ad00dde`: the whole tree is green while the answer is JHR01's Maghrib.*

![the execute_tool span with zone JHR01](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-02-tool-span.png?v=225b4cc13e)
*The same trace, tool span open: the model's argument is `JHR01`, and JAKIM said `OK!`.*

![tool span for LDK01 with NO_RECORD](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-03-no-record-200.png?v=557f11e80b)
*Trace `230c03ec7dd54db2a9dd80a4007dfe59`: a code that does not exist, a green span, and a time in the answer anyway.*

![AI Agents overview: LLM calls and tokens by model](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-04-agents-models.png?v=d8e6cbff83)
*Sentry's own AI Agents overview for the `eval` environment: model calls and tokens per model.*

![tool spans grouped by tool name](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-05-agents-tools.png?v=2acab127b4)
*Explore, Traces: `gen_ai.execute_tool` spans grouped by `gen_ai.tool.name`, so `get_prayer_times` and `find_zone` each get their calls, durations and failure rate.*

![ToolBudgetExceeded issue](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-06-issue-tool-budget.png?v=7bda297aca)
*`ToolBudgetExceeded`: one issue for every run that went past the tool-call limit, grouped by class. The latest event links to trace `3d6e2b07be8c4517a3a0f56fbe70bd8a`.*

![Conversations view, three turns](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-08-conversations.png?v=36985b26e4)
*One scripted conversation on version 3 with Llama 3.1 8B: three turns, one conversation id. "Esok?" keeps JHR02 without a new lookup; on the third turn the small model looked up Kuala Lumpur instead (trace `4e49b143a12c4a169307eaa9d5aa97fb`).*

![dashboard by release](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-09-dashboard.png?v=0cb08dba43)
*The dashboard "Masuk Waktu by release": answers judged correct, input tokens, p95 duration and tool errors per release.*

## Bonus

- **Conversations.** Follow-up questions share a `gen_ai.conversation.id`, and the agent keeps the zones it found per conversation, so "Esok?" after a Johor Bahru question uses JHR02 without asking again. Ten scripted conversations, five in Malay and five in English, three turns each: on Llama 3.3 70B, the demo model, 30 of 30 turns were right, 10 of 10 conversations were right in every turn, and 20 of 20 follow-ups were answered without a new place lookup. Read back from the Sentry API, all 30 turns have an `invoke_agent` span and each conversation carries one `gen_ai.conversation.id`.
- **Broken tool calls.** In version 1 a broken call looks like a working one: 40 answers used a code that does not exist and the tool span stayed green. Version 3 turns each kind into something Sentry can count: a non-existent code is a `ModelRetry`, a "no record" is a `JakimNoRecord` issue, an answer with an invented time is a `GroundingFailed` issue, and a loop is `ToolBudgetExceeded`. On version 3 no golden answer named a wrong place or an invented code: the 70B model's one miss and the 8B model's 33 were calls refused twice by `ModelRetry`, and the two-zone special case stopped at `ToolBudgetExceeded`.
- **Wasted tokens.** The `jakim.payload_bytes` attribute on every tool span shows what version 1 pulled back from JAKIM; version 3 caps it at one day. Version 2's zone table is paid for on every question: a median of 3,858 input tokens, against 2,418 for version 3 and 945 for version 1, with Sentry's token counts matching the result files on every trace.

## Credits

- Prayer times: JAKIM's public e-Solat data. Masuk Waktu is not an official JAKIM service and is not endorsed by JAKIM; it does not issue religious rulings.
- Tracing: Sentry and its Pydantic AI integration. Agent framework: Pydantic AI.
- Models on Cloudflare Workers AI: Llama 3.3 70B and Llama 3.1 8B (Built with Llama), Mistral Small 3.1, GLM 4.7 Flash.
- Web app: my own starter kit and a few shadcn/ui components (MIT). Fonts: Figtree and Geist Mono (SIL OFL 1.1). Details in `THIRD_PARTY.md`.
