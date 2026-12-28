---
title: My prayer-time agent was five minutes early. It made times up, mostly in Malay.
published: false
description: The trace was green and the prayer time was wrong. The same empty tool result got an honest answer in English and an invented time in Malay.
tags: devchallenge, sentrychallenge, ai, python
cover_image: https://masuk-waktu.sasateguh.com/post/cover.png?v=1d1e3194f5
ai_disclosure_level: fully_autonomous
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).*

I asked my agent what time Maghrib, the sunset prayer, was in Johor Bahru. It said 18:58. The official time that day was 19:03. Every span in the Sentry trace was green.

The mistake was inside the tool span. The model had asked for the timetable of two islands off the coast.

Then I found a stranger one. I had asked for Maghrib in Langkawi three times in each language. Every time the model guessed a zone code that does not exist, and the tool came back empty. This is what the agent told me:

| |In English|In Malay|
|---|---|---|
|First run|"not available"|"19:32"|
|Second run|"not available"|"19:30"|
|Third run|"not available"|"19:37"|

The official time was 19:11. All six traces are green from top to bottom.

![the second Langkawi run, English and Malay](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-14-langkawi-pair.png?v=4d580f2f43)
*The second run, English and Malay. The tool spans say the same; the last `chat` spans don't.*

## What I Built

Masuk Waktu (Malay for "the prayer time has begun") answers one kind of question, in Malay or English: what time is this prayer in this town, today or tomorrow?

The times come from JAKIM, Malaysia's federal Department of Islamic Development, which publishes a timetable for each of 60 zones. People here plan the sunset prayer around that minute, and in Ramadan the meal that breaks the fast.

The agent is Pydantic AI with Llama 3.3 70B on Cloudflare Workers AI. I built three versions, each a Sentry release, and gave them the same 52 questions: 26 places, asked in Malay and in English, checked against JAKIM's timetable for that day.

![the stage: version 1 says Maghrib 18:58, five minutes before JAKIM's 19:03; versions 2 and 3 match JAKIM](https://masuk-waktu.sasateguh.com/post/hero-stage.png?v=0a9d309650)
*Version 1 was asked on 17 December, versions 2 and 3 on 18 December, when JAKIM's time was 19:04.*

## Demo

Live, no account needed: https://masuk-waktu.sasateguh.com. Every answer shows its Sentry trace ID and the steps behind it. The live agent is version 3.2. When its free allowance runs out, it shows a recorded answer and says so.

{% youtube w8xq5ix_UJA %}

Three things to try on the [Ask page](https://masuk-waktu.sasateguh.com/try):

- `Pukul berapa Maghrib di Johor Bahru hari ini?`
- then, in the same box, `And tomorrow?` (it keeps the zone it found)
- `What time is Fajr in Sarawak tomorrow?` (a state has many zones, so it asks back)

[The stage](https://masuk-waktu.sasateguh.com/stage) plays two recorded questions, Langkawi among them, through all three versions.

## Code

[aimanmalib/masuk-waktu](https://github.com/aimanmalib/masuk-waktu)

The agent is in `agent/`, the evaluator in `eval/`, the web app in `app/`. Every number here is in `docs/MEASUREMENTS.md`, written by a script from the committed result files.

## How I Traced My Agent with Sentry

People type a town. JAKIM's API wants a zone code such as `JHR02`. Version 1 has one tool, `get_prayer_times(zone, period)`, and the model fills in the code.

The Pydantic AI integration gives me the agent, model and tool spans with their token counts. I add what it cannot know: the version, the language of the question, the zone it should have used and, after scoring, the verdict. Condensed from `agent/masuk_waktu/observability.py` and `eval/run.py`:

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
    scope.set_tags({"agent.version": version, "eval.case": case_id,
                    "eval.lang": lang, "expected.zone": zone})
    sentry_sdk.ai.set_conversation_id(conversation_id)
    result = await agent.run(question, deps=deps)
    scope.set_tags({"eval.correct": correct, "eval.failure": failure})
```

One question gives this tree:

```
answer_question v1                 tags: agent.version, eval.case, eval.lang, eval.correct
└─ invoke_agent masuk-waktu-v1     gen_ai.request.model, gen_ai.conversation.id
   ├─ chat                         gen_ai.usage.input_tokens / output_tokens, the tool call
   ├─ execute_tool get_prayer_times  arguments {"zone": ...}, jakim.status, jakim.payload_bytes
   └─ chat                         the answer text
```

The verdict turns "did it crash?" into "was it right?".

![wrong answers by release and eval.failure](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-12-explore-failures.png?v=7a9ae72c99)
*Wrong answers by release, trial runs included, so the counts are larger than in the table below.*

## What the Traces Showed

### 1. Green spans, wrong place

"What time is Maghrib in Johor Bahru today?" Version 1, trace `d4781b7b3e384905bab859901ad00dde`:

1. The first `chat` span asks for `get_prayer_times` with `{"zone": "JHR01", "period": "today"}`.
2. The `execute_tool` span is green. JAKIM answered `OK!` with HTTP `200`.
3. The second `chat` span writes "Maghrib is at 18:58 in Johor Bahru today."

![the execute_tool span with zone JHR01](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-02-tool-span.png?v=b3cb4a9d6e)
*Nothing here is red. The mistake is the value of `zone`.*

JHR01 is Pulau Aur and Pulau Pemanggil, two islands. Johor Bahru is JHR02. When I asked about Pulau Aur, the model sent JHR02.

So I read that one argument across all 156 runs of version 1. In 82 of them it was a real code for the wrong place, and 74 of those codes end in `01`. My prompt says each zone "has a code such as SGR01". I asked the same model for zone codes outside the agent. Without that example, 50 of 52 codes did not exist. With it, 13 of 26 were real codes for the wrong place. My example had taught it what a valid code looks like, and a valid code gets a normal answer.

In 14 of the 82, the wrong zone had the same time that day. A test that reads only the answer would have passed them.

### 2. The same empty result, in two languages

When a code does not exist, JAKIM still sends HTTP `200`, with `NO_RECORD!` in the body, so the tool span stays green.

![tool span for LDK01 with NO_RECORD](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-03-no-record-200.png?v=557f11e80b)
*The Malay question of the second run: no such code, and a green span.*

The English question went out four seconds later, and its tool spans say the same. The difference is in the last `chat` span:

- English, trace `3f8441ae6ea745dcab0fbedae4e81d62`: "The time for Maghrib in Langkawi tomorrow is not available."
- Malay, trace `230c03ec7dd54db2a9dd80a4007dfe59`: "Maghrib di Langkawi esok adalah pada pukul 19:30." (Maghrib in Langkawi tomorrow is at 19:30.)

Version 1 got no record in 40 runs, 20 in each language. In English it said so 20 times out of 20. In Malay it gave a time in 11 of 20, all of them wrong, by 2 to 27 minutes.

Those 40 traces hold 444 spans, and Sentry marks every one `ok`. What gives 27 of them away is an attribute I put on the tool span myself: filter on `jakim.status:"NO_RECORD!"`, then group by `eval.lang`.

Catching these takes no answer key: `python -m eval.unsourced` lists every time given without a timetable. It finds these 11, and none in versions 2 and 3.

Those runs covered only 8 places. So I rigged the tool to answer `NO_RECORD!` every time and asked version 1 all 52 questions again. Then I translated my prompt into Malay and asked them once more:

|Version 1, tool always empty|Asked in English: time made up|Asked in Malay: time made up|
|---|---|---|
|As released, prompt in English|2 of 26|15 of 26|
|Prompt translated into Malay|7 of 26|6 of 26|

In 12 of the 26 places the released agent was honest in English and made a time up in Malay. In none was it the other way round. With the prompt in Malay the gap closed, but the invention only moved: 13 made-up times in all, against 17. Each row is one run, so 7 against 6 says nothing. 2 against 15 does.

![the experiment in Sentry, grouped by arm, language and verdict](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-15-empty-by-language.png?v=bf9d738ea5)
*The same counts in Sentry: `eval.set:empty-tool`, grouped by arm, language and verdict.*

Llama 3.1 8B, Mistral Small 3.1 and GLM 4.7 Flash got the same empty result in 64 runs. Some ended in an error, and none wrote a time. So a test in English alone would have shown little of this, and rewriting the prompt did not remove it.

### 3. The fix, and what each version costs

- **Version 2** pastes JAKIM's whole zone table into the prompt.
- **Version 3** takes the choice away from the model. `find_zone(place)` matches the town against JAKIM's own text. `get_prayer_times` accepts only a zone that lookup returned, and raises on "no record", so there is no empty result to write from. A last check rejects any time that did not come from the tool.

|Version|Right|Median tokens per answer|p95 seconds|USD per 1,000 answers|
|---|---|---|---|---|
|1. The model picks the code|34 of 156|992|10.1|$0.49|
|2. Zone table in the prompt|52 of 52|3,912|5.5|$1.32|
|3. Code looks the zone up|51 of 52|2,494|6.9|$0.94|

Version 2 has the best score on questions that have an answer. So I asked three that don't: a place outside Malaysia, a district split over two zones, and no place at all. Version 2 gave a time for all three. For Singapore it gave Johor Bahru's, in another green trace. Version 3 gave a time for none, though one ended in an error.

![JHR01 in version 1, JHR02 in version 3](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-11-v1-v3-zone.png?v=62e77cfd48)
*Top: version 1. Bottom: version 3 a day later, trace `92593a6d5c2b408abd5ad30b4f7736b6`. `find_zone` returns JHR02 and the answer is 19:04, JAKIM's time that day.*

### 4. What my 52 questions never asked

All 52 name a town and a prayer. So I put 24 other questions to the live demo: no place, a whole state, off topic, orders to ignore its instructions. Version 3 got 10 right. It told two jokes and printed its own prompt, in green traces with no `execute_tool` span. A missing span does not light up.

Now an answer with no tool call behind it may only ask for a place or decline. Anything else becomes a Sentry issue, [`AnsweredWithoutTool`](https://aimanmalib.sentry.io/share/issue/9a16d35260cc4b3d9008296d207787e2/), and its first event set off my alert.

![Sentry's alert e-mail for AnsweredWithoutTool](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-10-alert-email.png?v=e4ab63eca2)

The live version gets all 24, and still all 52. I built it against those misses, so that is a regression test, not a fresh exam.

### 5. The red trace was not the agent's fault

On 25 December every question about tomorrow failed on the live demo.

```
trace 6d06a0abe5804a25b267a0f4d7641e09 (masuk-waktu@3.1.0, demo)
answer_question v3.1                                      error  1,804 ms
└─ invoke_agent masuk-waktu-v3.1                          error  1,678 ms
   ├─ chat llama-3.3-70b-instruct-fp8-fast                ok     1,285 ms
   └─ execute_tool get_prayer_times                       error    248 ms
      │  {"zone": "JHR02", "date": "2026-12-26"}
      └─ GET www.e-solat.gov.my period=week               error    176 ms
```

The agent asked for the right zone and the right date. JAKIM's `week` timetable was answering HTTP `500`. Sentry filed the 4 failed runs, all my own checks, as one `JakimError` issue and alerted me 11 seconds after the first event.

![the failed trace in Sentry: Tool Error on get_prayer_times](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-jg-jakim-error.png?v=5644e5c646)

The next release reads JAKIM's month first and tries `week` last. With `week` still failing, 3 of 3 questions about tomorrow got JAKIM's time.

**A daily canary.** Many of yesterday's right answers are wrong today, so every morning the live demo gets 12 of the 52 questions. It got 71 of 72 right over six days and four releases. The one miss was the canary's own daily usage cap.

My canary had stopped too: its answer key came from the same `week` timetable that was failing. Since the fix: 48 of 48.

### What I would copy into the next agent

- Score the tool's arguments, not only the answer. A right answer can come from the wrong call.
- Tag every trace with the language of the question, and compare failures by language.
- Raise an issue when an answer has no tool span behind it.
- Don't let the test read its answer key from the same request the agent depends on.

## Traces and Screenshots

Every image is the real Sentry UI, cropped, with numbered marks. [`AnsweredWithoutTool`](https://aimanmalib.sentry.io/share/issue/9a16d35260cc4b3d9008296d207787e2/) opens without login. Also in the text: Pulau Aur `9e6a516fc9934b8d951593e0446fa501`, Singapore `89051790dab14ddab7522657b9c80aef`.

![v1 Johor Bahru trace, every span green](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-01-v1-green-trace.png?v=4863a65839)
*Trace `d4781b7b3e384905bab859901ad00dde`: all green, and the answer is the islands' Maghrib.*

![Conversations view, three turns](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-08-conversations.png?v=36985b26e4)
*Llama 3.1 8B: "Esok?" (tomorrow) keeps JHR02 without a new lookup, then the third turn looks up Kuala Lumpur instead (trace `4e49b143a12c4a169307eaa9d5aa97fb`).*

![dashboard by release](https://masuk-waktu.sasateguh.com/post/masuk-waktu-shot-09-dashboard.png?v=38d82afc4f)
*Three of the dashboard's five widgets, captured on 25 December.*

## Bonus

- **Conversations.** Follow-ups share a `gen_ai.conversation.id`, and the agent keeps the zones it found. On 70B, 30 of 30 scripted turns were right, and 20 of 20 follow-ups needed no new lookup.
- **Broken tool calls.** Each failure is an issue class Sentry can count: `JakimNoRecord`, `GroundingFailed` for an invented time, `ToolBudgetExceeded` for a loop.
- **User Feedback.** Under an answer, "The time is wrong" files User Feedback on that answer's trace; the records so far are my own tests.
- **Cost.** Over 1,393 calls, Sentry's own prices are within 0.1 % of Cloudflare's rates. It has none for Llama 3.1 8B: 690 calls show tokens and no cost.
- **Wasted tokens.** JAKIM sends a row for every day of the period. `jakim.payload_bytes` shows it, and version 3 passes on one day.

## Credits

- Prayer times: JAKIM's public e-Solat data. Masuk Waktu is not an official JAKIM service and is not endorsed by JAKIM; it does not issue religious rulings.
- Tracing: Sentry. Agent framework: Pydantic AI.
- Models on Cloudflare Workers AI: Llama 3.3 70B and 3.1 8B (Built with Llama), Mistral Small 3.1, GLM 4.7 Flash.
- Web app: my own starter kit and a few shadcn/ui components (MIT).
- AI disclosure: the code and this post were produced with an AI coding agent under my direction.
