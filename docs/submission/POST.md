---
title: My prayer-time agent was five minutes early. The answer key expires every midnight.
published: false
tags: devchallenge, sentrychallenge, ai, python
cover_image: https://masuk-waktu.sasateguh.com/post/cover.png?v=1d1e3194f5
ai_disclosure_level: fully_autonomous
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).*

## What I Built

Masuk Waktu (Malay for "the prayer time has begun") answers one kind of question for places in Malaysia, in Malay or English: "Pukul berapa Maghrib di Johor Bahru hari ini?" What time is the sunset prayer in Johor Bahru today? It uses JAKIM's public e-Solat data, runs on Pydantic AI with Llama models on Cloudflare Workers AI, and sends every run to Sentry.

It is for people here who would rather ask than open a timetable. They plan the sunset prayer, and in Ramadan the meal that breaks the fast, around that minute. An answer that is five minutes early is wrong, and nobody finds out from an error page.

That is what the first version did. It got most questions wrong while every span stayed green. I built three versions, each a Sentry release, and scored all three on the same 52 questions against an answer key read from JAKIM's own timetable for that day.

![the stage: version 1 says Maghrib 18:58, five minutes before JAKIM's 19:03; versions 2 and 3 match JAKIM](https://masuk-waktu.sasateguh.com/post/hero-stage.png?v=62ae7693e2)

## Demo

Live: https://masuk-waktu.sasateguh.com (no account; the live agent is version 3.1). Every answer shows its Sentry trace ID and the steps behind it.

{% youtube QQrXkKCJmR4 %}

Three things to try on the [Ask page](https://masuk-waktu.sasateguh.com/try):

- `Pukul berapa Maghrib di Johor Bahru hari ini?`
- `When is Subuh in Kuching today?`
- then, in the same box, `And tomorrow?` (it keeps the zone it found)

Then press Play on [the stage](https://masuk-waktu.sasateguh.com/stage): one recorded question goes to all three versions side by side.

## Code

[aimanmalib/masuk-waktu](https://github.com/aimanmalib/masuk-waktu)

The agent is `agent/` (FastAPI around a Pydantic AI agent), the evaluator is `eval/`, and the web app is `app/` (Next.js). Every number in this post comes from `docs/MEASUREMENTS.md`, which a script writes from the committed result files.

## How I Traced My Agent with Sentry

Malaysia has 60 prayer-time zones. A question names a town; JAKIM's API wants a zone code such as `JHR02`. Version 1 gives the model one tool, `get_prayer_times(zone, period)`, and lets it pick the code.

One release per agent version, prompts and answers on (the traces need them), visitor data off. Condensed from `agent/masuk_waktu/observability.py` and `eval/run.py`:

```python
sentry_sdk.init(
    dsn=os.environ.get("SENTRY_DSN"),
    environment=environment,
    release=release(version),  # masuk-waktu@3.0.0
    traces_sample_rate=1.0,
    data_collection={"gen_ai": {"inputs": True, "outputs": True},
                     "user_info": False, "cookies": {"mode": "off"}},
    before_send=one_issue_per_class,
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

The integration gives me the inner spans and the token counts. I add what it cannot know: the version, the model, the golden case and, after scoring, whether the answer was right. That last tag turns "did it crash?" into "was it correct?".

![wrong answers by release and eval.failure](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-12-explore-failures.png?v=7a9ae72c99)
*Wrong answers in every evaluation run, harness trials included, so the counts are larger than in the table below.*

Two things went wrong in the harness first, and the traces showed both:

- **No tool span at all.** The integration adds its hooks when an `Agent` is created. My evaluator created the agent before calling `sentry_sdk.init`. A test now pins the order.
- **Every tool answer failed.** Pydantic AI sends the assistant turn that holds a tool call with `content: null`; Workers AI rejects that with HTTP `400`. A small model subclass sends an empty string instead.

`eval/sentry_pull.py` reads the traces back through the Sentry API: every golden-set trace is there, with the same token counts as my result files.

## What the Traces Showed

### 1. How the agent performs

52 questions: 26 places in Malay and English, rotating prayers, a third of them about tomorrow. A case is right when the answer gives JAKIM's time for the prayer and day asked, and the last tool call was for the expected zone.

|Version|Model|Right|Wrong place (real code)|No such zone|Median tokens per answer|Neurons per right answer|USD per 1,000 right answers|p95 seconds|
|---|---|---|---|---|---|---|---|---|
|v1|Llama 3.3 70B (3 repeats)|34/156 (21.8 %)|82|40|992|205.8|$2.26|10.1|
|v1|Llama 3.1 8B|6/52|18|22|992|112.2|$1.23|6.2|
|v1|Mistral Small 3.1|12/52|19|21|800|108.2|$1.19|2.7|
|v1|GLM 4.7 Flash|9/52|17|4|1,819|209.1|$2.30|26.1|
|v2|Llama 3.3 70B|52/52 (100.0 %)|0|0|3,912|119.6|$1.32|5.5|
|v3|Llama 3.3 70B|51/52 (98.1 %)|0|0|2,494|87.0|$0.96|6.9|
|v3|Llama 3.1 8B (3 repeats)|123/156 (78.8 %)|0|0|2,478|15.2|$0.17|2.1|

USD is the Workers Paid rate of $0.011 per 1,000 Neurons; the runs themselves used the free daily allocation. Through the public site, 20 golden-set questions were 20 of 20 right on a phone view and a laptop view, with p95 4.0 s on the laptop and 8.5 s on the phone (my target was 8 s).

### 2. What went wrong

"What time is Maghrib in Johor Bahru today?" Version 1 on Llama 3.3 70B, trace `d4781b7b3e384905bab859901ad00dde`:

1. The first `chat` span asks for `get_prayer_times` with `{"zone": "JHR01", "period": "today"}`.
2. The `execute_tool` span is green. JAKIM answered `OK!` with HTTP `200`.
3. The second `chat` span writes "Maghrib is at 18:58 in Johor Bahru today."

![the execute_tool span with zone JHR01](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-02-tool-span.png?v=225b4cc13e)
*The tool span of that trace: the model's argument is `JHR01`, and JAKIM said `OK!`.*

JHR01 is Pulau Aur and Pulau Pemanggil, two islands off the east coast. Johor Bahru is JHR02, where Maghrib that day was 19:03. Nothing in the trace was red. The only way to see it was to compare the tool call's argument with the place in the question.

It was not one model. Asked directly, all 4 of 4 models got this question wrong: two picked real zones for other places, and Mistral Small 3.1 and GLM 4.7 Flash invented codes (`JB01`, `JOH01`).

- **A valid code for the wrong place.** 82 of version 1's wrong answers on the 70B model named a real zone, so JAKIM returned real times.
- **No record, still HTTP `200`.** An invented code comes back as `NO_RECORD!` with status `200`. In the Langkawi trace (`230c03ec7dd54db2a9dd80a4007dfe59`) the model asked for `LDK01`, got no record, and still wrote a time.
- **Paying for a year.** JAKIM sends a row for every day of the period, all of it input tokens for the next model call.

![tool span for LDK01 with NO_RECORD](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-03-no-record-200.png?v=557f11e80b)
*Trace `230c03ec7dd54db2a9dd80a4007dfe59`: a code that does not exist, a green span, and a time in the answer anyway.*

### 3. How I fixed it

- **Version 2** pastes JAKIM's zone table into the prompt. It got 52 of 52, but the median answer took 3,912 tokens against version 1's 992.
- **Version 3** takes the choice away from the model. `find_zone(place)` matches the place against JAKIM's own zone text and asks back when a place fits no zone or two. `get_prayer_times(zone, date)` accepts only a zone that lookup returned in this question, refuses a non-existent code with `ModelRetry` before it reaches JAKIM, raises `JakimNoRecord` on "no record", and returns one day's row, at most `600` bytes. A grounding check rejects any answer whose clock times did not come from that row.
- **Same assertion, new trace.** Johor Bahru on version 3, trace `92593a6d5c2b408abd5ad30b4f7736b6`: `find_zone("Johor Bahru")` returns JHR02, `get_prayer_times` asks JAKIM for that zone and that day only, and the answer is 19:04, JAKIM's Maghrib for JHR02 on the day of the run.

![JHR01 in version 1, JHR02 in version 3](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-11-v1-v3-zone.png?v=41d1f4b433)
*Version 1 and version 3, asked in English and Malay, on different days and models.*

**A daily canary.** Every morning the live demo gets 12 golden-set questions, judged against JAKIM's times for that day: a test suite whose expected values expire every midnight. Day one got 11 of 12; the canary's own Neuron cap, set too low, refused the twelfth. Day two got 12 of 12.

The verdict tag also prices the models. On version 3, Llama 3.1 8B costs 15.2 Neurons per right answer against 87.0 for the 70B model, but it got 41 of 52 in each of three repeats: it called `get_prayer_times` with `"zone": "find_zone"`, and version 3 refused. The live demo stays on the 70B model.

### 4. What the golden set missed

Every golden question names a town and a prayer. So I asked the live demo 24 off-script questions: no place, a whole state, off topic, orders to ignore its instructions. Version 3 got 10 of 24. It told two jokes and printed its own prompt, in green traces with no `execute_tool` span.

In version 3.1, an answer without a tool call may only ask for a place or decline. Anything else becomes a fixed sentence and a Sentry issue, `AnsweredWithoutTool`, whose first event set off my alert. It got 16 of 24.

![Sentry's alert e-mail for AnsweredWithoutTool](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-10-alert-email.png?v=e4ab63eca2)
*Sentry's e-mail about that first event.*

It also got worse at one thing: when no town was named, it picked one itself and gave a time, 4 times against version 3's 1.

### 5. The failure that was not the agent's

On the morning of 25 December I checked the live demo, and every question about tomorrow failed. JAKIM's `week` period was answering HTTP `500`. I don't know why.

```
trace 6d06a0abe5804a25b267a0f4d7641e09 (masuk-waktu@3.1.0, demo)
answer_question v3.1                                      error  1,804 ms
└─ invoke_agent masuk-waktu-v3.1                          error  1,678 ms
   ├─ chat llama-3.3-70b-instruct-fp8-fast                ok     1,285 ms
   └─ execute_tool get_prayer_times                       error    248 ms
      │  {"zone": "JHR02", "date": "2026-12-26"}
      └─ GET www.e-solat.gov.my period=week               error    176 ms
```

The model call is green, with the right zone and date. The tool span and the JAKIM request under it are red. All 4 failed runs were my own checks; Sentry filed them as one `JakimError` issue, and the alert fired 11 seconds after the first event.

The page told me less than the trace did. My web app passed the failure on as a `502`, which lost the trace ID on the way to the browser. That one is my bug. It now sends a `503` with the ID in it, so far proven only in tests.

Release 3.1.1 looks for the day in JAKIM's month first, then asks for that single day, and only then tries `week`. I asked again while `week` was still failing: 3 of 3 questions about tomorrow got JAKIM's time.

The same fault had stopped my canary before its first question that morning: it read its right answers from `week` and nowhere else. With that fixed too, I started it again and it got 12 of 12 on release 3.1.1, three of them about tomorrow.

## Traces and Screenshots

Every image is the real Sentry UI for this project, cropped, with my numbered marks.

![v1 Johor Bahru trace, every span green](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-01-v1-green-trace.png?v=4863a65839)
*Trace `d4781b7b3e384905bab859901ad00dde`: all green, and the answer is JHR01's Maghrib.*

![calls and tokens by model](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-04-agents-models.png?v=d8e6cbff83)
*Sentry's AI Agents overview, environment `eval`.*

![tool spans grouped by tool name](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-05-agents-tools.png?v=2acab127b4)
*Explore: `gen_ai.execute_tool` spans grouped by `gen_ai.tool.name`.*

![ToolBudgetExceeded issue](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-06-issue-tool-budget.png?v=7bda297aca)
*One issue for every run past the tool-call limit; latest trace `3d6e2b07be8c4517a3a0f56fbe70bd8a`.*

![Conversations view, three turns](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-08-conversations.png?v=36985b26e4)
*Three turns on version 3 with Llama 3.1 8B. "Esok?" keeps JHR02 without a new lookup; on the third turn the small model looked up Kuala Lumpur instead (trace `4e49b143a12c4a169307eaa9d5aa97fb`).*

![dashboard by release](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-09-dashboard.png?v=0cb08dba43)
*Correct answers, input tokens, p95 duration and tool errors per release.*

## Bonus

- **Conversations.** Follow-ups share a `gen_ai.conversation.id`, and the agent keeps the zones it found, so "Esok?" (tomorrow) after a Johor Bahru question uses JHR02. Ten scripted conversations, three turns each: on the 70B model 30 of 30 turns were right, and 20 of 20 follow-ups were answered without a new place lookup.
- **Broken tool calls.** Version 3 turns each failure into an issue class Sentry can count: `JakimNoRecord`, `GroundingFailed` for an invented time, `ToolBudgetExceeded` for a loop. The one that broke for real was `JakimError`, in section 5 above.
- **Wasted tokens.** The `jakim.payload_bytes` attribute shows what each call pulled back from JAKIM; version 3 caps it at one day. Version 2's zone table is paid for on every question: a median of 3,858 input tokens, against 2,418 for version 3 and 945 for version 1.

## Credits

- Prayer times: JAKIM's public e-Solat data. Masuk Waktu is not an official JAKIM service and is not endorsed by JAKIM; it does not issue religious rulings.
- Tracing: Sentry and its Pydantic AI integration. Agent framework: Pydantic AI.
- Models on Cloudflare Workers AI: Llama 3.3 70B and Llama 3.1 8B (Built with Llama), Mistral Small 3.1, GLM 4.7 Flash.
- Web app: my own starter kit and a few shadcn/ui components (MIT). Fonts: Figtree and Geist Mono (SIL OFL 1.1). Details in `THIRD_PARTY.md`.
- AI disclosure: the code and this post were produced with an AI coding agent under my direction. The runs, the traces and every number are real and come from the committed result files.
