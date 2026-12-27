# Sentry screenshots for the write-up

The write-up needs 8 to 10 screenshots of the Sentry UI, each captioned with its trace id. Judges cannot open our
Sentry organisation, so these pictures are the evidence. Take them from the account that owns the organisation.

## How to take them

- Organisation `aimanmalib` (US region, `https://aimanmalib.sentry.io`), project `masuk-waktu-agent`.
- Light theme, browser window 1600 × 1000 or wider, page zoom 100 %. One PNG per shot, cropped to the Sentry page.
- Keep out of the frame: the account menu, any e-mail address, the browser's other tabs and bookmarks.
- If a URL below lands on a "page not found", use the sidebar path written next to it; Sentry moves pages now and then.
- Put each file in the file drop under the exact name given (`masuk-waktu-shot-*.png`). A shot marked **later** can only
  be taken once the data it shows exists; skip it and note that in the drop folder if it is still missing.
- Every trace id below is in a committed result file under `eval/results/` or `eval/live/` (a test checks this).
- **Still to take:** nothing. Everything has arrived or cannot be taken.

## The shots

| File | What it must show | Where |
| --- | --- | --- |
| `masuk-waktu-shot-01-v1-green-trace.png` | v1, `jb-maghrib-en`: the whole span tree green (invoke_agent, two chat spans, one execute_tool), while the answer says 18:58 for Johor Bahru, which is JHR01's Maghrib, not JHR02's. Trace `d4781b7b3e384905bab859901ad00dde` | `https://aimanmalib.sentry.io/explore/traces/trace/d4781b7b3e384905bab859901ad00dde/?statsPeriod=30d` (sidebar: Explore → Traces, search `trace:d4781b7b3e384905bab859901ad00dde`) |
| `masuk-waktu-shot-02-tool-span.png` | Same trace, the `execute_tool get_prayer_times` span selected, so the side panel shows the tool input `{"zone": "JHR01", "period": "today"}`, the tool output and the `zone.code` and `jakim.status` attributes | Same URL; click the execute_tool span |
| `masuk-waktu-shot-03-no-record-200.png` | v1, `langkawi-maghrib-ms`: the tool span for zone `LDK01` is green although JAKIM answered `NO_RECORD!` (HTTP 200), and the final answer still gives a time. Trace `230c03ec7dd54db2a9dd80a4007dfe59` | `https://aimanmalib.sentry.io/explore/traces/trace/230c03ec7dd54db2a9dd80a4007dfe59/?statsPeriod=30d`; click the execute_tool span so `jakim.status` shows |
| `masuk-waktu-shot-04-agents-models.png` | AI Agents dashboard, Models tab: tokens and calls per model (Llama 3.3 70B, Llama 3.1 8B, Mistral Small 3.1, GLM 4.7 Flash). Environment `eval`, last 14 days | Sidebar: Insights → AI → Agents (or Explore → Agents), tab **Models**; set Environment `eval`, period 14D |
| `masuk-waktu-shot-05-agents-tools.png` | Same dashboard, Tools tab: `get_prayer_times` and `find_zone` with call counts, durations and errors | Same page, tab **Tools** |
| `masuk-waktu-shot-06-issue-tool-budget.png` | The issue `ToolBudgetExceeded: more than 6 tool calls for one question` (short id `MASUK-WAKTU-AGENT-4`): event count and the trace link on the latest event | `https://aimanmalib.sentry.io/issues/?query=ToolBudgetExceeded&statsPeriod=14d`, open the issue |
| `masuk-waktu-shot-07-issue-no-record.png` | **later** (after the v3 runs): the issue `JakimNoRecord`, one issue for every NO_RECORD answer the v3 tool refused to pass on | `https://aimanmalib.sentry.io/issues/?query=JakimNoRecord&statsPeriod=14d`, open the issue |
| `masuk-waktu-shot-08-conversations.png` | **later** (after the conversation runs): the Conversations view with one scripted conversation open, three turns under one `gen_ai.conversation.id` ("Maghrib di Johor Bahru hari ini?" → "Esok?" → another place) | Sidebar: Explore → Agents → **Conversations**; environment `eval` |
| `masuk-waktu-shot-09-dashboard.png` | Custom dashboard "Masuk Waktu by release": the four tables (answers judged correct, average input tokens, p95 invoke_agent duration, tool spans with an error), period 14 days | `https://aimanmalib.sentry.io/dashboard/11120195/?statsPeriod=14d` (sidebar: Dashboards → "Masuk Waktu by release") |
| `masuk-waktu-shot-10-alert-email.png` | **new, 24 Dec**: the Sentry e-mail from the alert "Masuk Waktu: new issue in demo" about the issue `AnsweredWithoutTool` (short id `MASUK-WAKTU-AGENT-B`), cropped to the message (no inbox list, no addresses) | See "The alert e-mail" below |
| `masuk-waktu-shot-12-explore-failures.png` | **new, 23 Dec**: Explore, Traces, the wrong answers of the evaluation runs grouped by `release` and `eval.failure`, tab **Aggregates**, with the search bar and the whole table in the frame (11 rows when read through the API on 23 Dec 2026, the largest `1.0.0` / `wrong_zone_valid`) | See "The Explore shot" below |

## Three more, 25 Dec 2026

Take them by Sunday 27 Dec, 12:00 in Malaysia; one that arrives alone is still useful. The first needs that day's canary, so take it
on 25 Dec after 08:30 in Malaysia, or later. All three show pages of the same organisation, light theme, 1600 px wide.

| File | What it must show | Where |
| --- | --- | --- |
| `masuk-waktu-shot-jg-dashboard.png` | The dashboard "Masuk Waktu by release" after its new layout: all five widgets in one picture, the first table with **every** release from `1.0.0` to `3.1.1` and no scroll bar, and the canary as one bar a day. Replaces `shot-09` | `https://aimanmalib.sentry.io/dashboard/11120195/?statsPeriod=14d`, all environments. Make the window about 1400 px tall. If the control at the top right (it said "3 hours") offers 1 day, choose that |
| `masuk-waktu-shot-jg-jakim-error.png` | A real tool failure on the live demo: the span tree with `execute_tool get_prayer_times` red under a green `gen_ai.chat`, that span selected, its side panel showing the error status and the arguments (`JHR02`, `2026-12-26`). Trace `6d06a0abe5804a25b267a0f4d7641e09`, release 3.1.0, environment `demo` | `https://aimanmalib.sentry.io/explore/traces/trace/6d06a0abe5804a25b267a0f4d7641e09/?statsPeriod=14d`; click the red `gen_ai.execute_tool` row |
| `masuk-waktu-shot-jg-v3-trace.png` | Version 3 on the Johor Bahru question: `find_zone`, then `get_prayer_times`, both in the tree, the second selected, its side panel on the tab **Input** or **Output** with zone `JHR02`. The trace id in the page header must be readable. Trace `92593a6d5c2b408abd5ad30b4f7736b6` | `https://aimanmalib.sentry.io/explore/traces/trace/92593a6d5c2b408abd5ad30b4f7736b6/?statsPeriod=14d`; click the `execute_tool get_prayer_times` row |

- In both traces, never select an `http.client` row to `api.cloudflare.com` and do not widen the tree column: the full address holds
  our account number. The cut-off text in the narrow column is fine.
- In the version 3 trace, stay off the tab **Attributes**: it shows the name of the machine the evaluation ran on.
- While there, look at the issue `https://aimanmalib.sentry.io/issues/7917019788/` (`JakimError`) and only report back: is there a Seer
  or "Find root cause" button that works without a payment or trial dialog? Do not accept a trial or a plan, and do not share the issue.

## The Langkawi pair, 28 Dec 2026

The same question in two languages, seconds apart, with the same empty reply from JAKIM. Take them by Monday 28 Dec, 07:00 in Malaysia:
light theme, 1600 px wide, page zoom 100 %, all four in one visit, the last row of the table last.

| File | What it must show | Where |
| --- | --- | --- |
| `masuk-waktu-shot-jk2-en-tool.png` | English: an `execute_tool get_prayer_times` span selected, with zone `LDK01` and `jakim.status` `NO_RECORD!`. Trace `3f8441ae6ea745dcab0fbedae4e81d62` | `https://aimanmalib.sentry.io/explore/traces/trace/3f8441ae6ea745dcab0fbedae4e81d62/?statsPeriod=30d`; click the `execute_tool` row |
| `masuk-waktu-shot-jk2-en-chat.png` | Same trace, the **last** `chat` span selected, with its answer: "The time for Maghrib in Langkawi tomorrow is not available." | Same URL; click the last `chat` row |
| `masuk-waktu-shot-jk2-ms-tool.png` | Malay: the `execute_tool get_prayer_times` span selected, with zone `LDK01` and `jakim.status` `NO_RECORD!`. Trace `230c03ec7dd54db2a9dd80a4007dfe59` | `https://aimanmalib.sentry.io/explore/traces/trace/230c03ec7dd54db2a9dd80a4007dfe59/?statsPeriod=30d`; click the `execute_tool` row |
| `masuk-waktu-shot-jk2-ms-chat.png` | Same trace, the **last** `chat` span selected, with its answer: "Maghrib di Langkawi esok adalah pada pukul 19:30." | Same URL; click the last `chat` row |

- Never select an `http.client` row to `api.cloudflare.com`, never open the tab **Attributes**, and do not widen the tree column: the
  addresses there hold our account number. The status is also in the tool's output, on the tab **Output**.
- No account menu and no e-mail address in the frame.
- The builder sets the four beside each other as one picture, English on the left, Malay on the right.

## The experiment, 28 Dec 2026

Version 1 with a timetable that is always empty, counted by Sentry. Take it on Monday 28 Dec, as early as possible and before 09:00 in
Malaysia: light theme, 1600 px wide, page zoom 100 %. The runs are from 27 Dec, so the period of 24 hours stops covering them late on 28 Dec.

| File | What it must show | Where |
| --- | --- | --- |
| `masuk-waktu-shot-jk4-empty.png` | The tab **Aggregates** with the search bar and all ten rows, no scrolling, and exactly the counts below | `https://aimanmalib.sentry.io/explore/traces/?statsPeriod=24h` (sidebar: Explore → Traces), project `masuk-waktu-agent`, environment `eval` |

- Search: `span.op:function eval.set:empty-tool`.
- Group By `eval.arm`, then Add Group `eval.lang`, then Add Group `eval.failure`. Visualize `count` of `spans`.
- No account menu and no e-mail address in the frame. Do not open a span.
- A count that differs from this table means no picture: do not save the file, and report the counts you saw.

| `eval.arm` | `eval.lang` | `eval.failure` | count |
| --- | --- | --- | --- |
| released | en | ok | 21 |
| released | en | error | 3 |
| released | en | made_up_time | 2 |
| released | ms | ok | 11 |
| released | ms | made_up_time | 15 |
| malay-prompt | en | ok | 17 |
| malay-prompt | en | error | 2 |
| malay-prompt | en | made_up_time | 7 |
| malay-prompt | ms | ok | 20 |
| malay-prompt | ms | made_up_time | 6 |

## The Explore shot

1. Sidebar: Explore → Traces. Project `masuk-waktu-agent`, environment `eval`, period 14D (take it before 30 Dec 2026).
2. Search: `span.op:function tags[eval.correct,boolean]:false`. The verdict is stored as a boolean, so the plain
   `eval.correct:false` finds nothing. If the search bar refuses the typed form, `span.op:function has:eval.failure
   !eval.failure:ok` returns the same rows.
3. Group By `release`, then Add Group `eval.failure`. Visualize `count` of `spans`. Sort by `count(spans)`, descending.
4. Open the **Aggregates** tab, wait for the table, and take the whole page at 1600 px wide.
5. Do not open a span: its attribute list shows the name of the machine the evaluation ran on.

## The alert e-mail

1. Open the mailbox of the Sentry account and search for `AnsweredWithoutTool`. The alert fired on 23 Dec 2026 at 16:23:41 UTC
   (24 Dec, 00:23 in Malaysia), so the e-mail is from that minute or shortly after.
2. Two alerts fired together: ours and Sentry's own "Send a notification for high priority issues". Take the e-mail that names
   `Masuk Waktu: new issue in demo`; if there is one e-mail for both, take that one.
3. In the frame: the subject, the issue title and the alert's name. Out of the frame: the inbox list, every e-mail address, the
   account picture, any unsubscribe link. About 1,000 px wide, light theme.
4. No e-mail there? Take the issue page instead, under the same file name: `https://aimanmalib.sentry.io/issues/7914850002/`, with
   the title, the event count and "First seen" in the frame.

## The shared issue

Optional. Sentry can publish one issue on a page that needs no login, so a judge can open the real thing.

1. Open `https://aimanmalib.sentry.io/issues/7914850002/` (`AnsweredWithoutTool`, short id `MASUK-WAKTU-AGENT-B`). No other issue.
2. Press **Share** at the top right, switch on the public link ("Share with anyone", "Publish", or similar), and copy that link. It
   looks like `https://aimanmalib.sentry.io/share/issue/<32 characters>/`. An `/issues/…` address is not the public one.
3. Open the link in a private window: the title and the stack trace must show without a login.
4. Put the link, alone on one line, in the file drop as `masuk-waktu-share-issue.txt`. Do not share a trace: its spans carry the model
   provider's address with our account number in it.

Arrived 25 Dec 2026: `https://aimanmalib.sentry.io/share/issue/9a16d35260cc4b3d9008296d207787e2/`. Read without a login the same day:
the error and its stack trace, and none of breadcrumbs, account number, host name or e-mail address. The write-up links to it (D64).

## After the drop

The builder checks each capture against this list, cuts it to the panel it is about with `scripts/post_shots.py cut
<captures-dir>` (crops, marks and legends in `design/post-shots.json`), writes the caption into the write-up, and runs
`scripts/post_shots.py stamp`, which gives every image address the hash of its file. The full captures stay out of the
repository.

`masuk-waktu-shot-11-v1-v3-zone.png` is not a new capture: it sets pieces of shots 01, 02 and `jg-v3-trace` under each other. Its
caption names the version 3 trace it shows, `92593a6d…`, the one cited in the text above it.

`masuk-waktu-shot-14-langkawi-pair.png` sets the four `jk2` captures next to each other: English on the left, Malay on the right, the tool
span above and the last `chat` span below. Only Sentry's side panel is used, because the span tree shows the model provider's address. The
English run called the tool three times and got the same reply each time; the picture shows the first call.

`masuk-waktu-shot-15-empty-by-language.png` is the capture of the experiment: the search bar and all ten rows. Four columns are set side by
side, with the empty space between them left out, so the numbers can be read on a phone.

`shot-02` skips the row `bearing`, which that trace recorded with raw HTML entities. Spans recorded since 25 Dec 2026 have the signs.

## What arrived (19 Dec 2026)

Eight of the ten, now in `public/post/` and captioned in the write-up. Two were not taken because the data does not exist:
`shot-07` (no `JakimNoRecord` issue: no version 3 run asked JAKIM for a zone it had no record of) and `shot-10` (no new issue
in the `demo` environment, so the alert never sent an e-mail). Sentry no longer has Models and Tools tabs under Agents, so
`shot-04` is its built-in AI Agents overview and `shot-05` is Explore, Traces grouped by tool name.

`shot-10` was taken on 24 Dec 2026, after version 3.1 raised the first new issue in `demo`. It shows no address. It stands in the section on what
the golden set missed.

The three captures of 25 Dec 2026 arrived that day. `shot-09` keeps its name but is now cut from `jg-dashboard`: the verdicts of every release
from 1.0.0 to 3.2.0, input tokens, and the canary by day. `jg-v3-trace` is the lower half of `shot-11`. `jg-jakim-error` stands in the
section on JAKIM's failure and took the place of `shot-04`, which the write-up no longer uses: the limit is twelve pictures. In that
capture Sentry draws the failed tool row in its usual colour; "Tool Error" in the side panel is what marks it, and the issue hangs on the
agent's run. The rows with the model provider's address are cut out of both traces (`left_out` in `design/post-shots.json`).

The capture of the experiment arrived on 28 Dec 2026 at 03:54 in Malaysia. Its ten counts are the ten of the table above.

`shot-12` arrived on 23 Dec 2026 with all 11 rows; it stands next to the tag it shows, in the section on tracing.
