# Changelog

Notable changes to Masuk Waktu. Versions are deploys of the hosted demo; the agent versions (v1, v2, v3, v3.1, v3.2) are Sentry
releases and are described in the [README](README.md#how-it-works).

## Unreleased

## v1.0.14 (2026-12-28)

- Every answer card on the stage names the day its version was asked, in Malaysia's time. JAKIM's Maghrib for Johor Bahru was 19:03 on
  17 December and 19:04 on 18 December, and without the days the cards looked as if they disagreed.
- The write-up's opening picture is a new capture with those days on it, and its caption says them. The dashboard picture names its day, and the
  canary's one miss is put down to the canary's own cap, not the demo's.

## v1.0.13 (2026-12-28)

- When the live agent's free allowance is used up, `/api/ask` and the Ask page give a recorded answer of version 3.2: its date, its own question,
  JAKIM's time for that day, the tool calls and the trace ID. The status stays 503 and the error stays `budget`. The recordings are in
  `data/recorded.json`, written by `eval/export_recorded.py` from committed result files.
- The page no longer says at what hour the allowance comes back. That hour was wrong today.
- The demo's own cap counts the last 24 hours instead of the UTC day. The canary's cap is unchanged. The two evaluation scripts that borrow from
  the free allowance get none of it before 8 January 2027.
- The write-up counts six days of the canary: 71 of 72, 48 of 48 of them since JAKIM's weekly timetable failed.

## v1.0.12 (2026-12-28)

- On a phone the home page title keeps "prayer-time" on one line. A test measures the title at 320, 360 and 390 px.
- The home page says what the 100 % of version 2 leaves out: asked three questions that have no answer, it gave a time for all three. Version 3
  gave none, and one of its runs ended in an error. `eval/export_stage.py` counts this from the committed runs.

## v1.0.11 (2026-12-28)

- The stage has a second question, Maghrib in Langkawi, in English and in Malay. It replays the two traces the write-up quotes: JAKIM has no
  record for the zone code version 1 guessed, every span is ok, and the Malay answer makes up a time.
- An answer without a time is shown in the agent's own words, a zone code JAKIM does not have is named as such, and a time with no timetable
  behind it is stamped "Made up". `eval/stage_spec.json` can pin the run a question replays.
- `python -m eval.unsourced` lists every time given with no timetable behind it, from the committed result files. No key is needed.

## v1.0.10 (2026-12-28)

- New picture for the write-up, `masuk-waktu-shot-15-empty-by-language.png`: Sentry's own count of the run with an always-empty timetable, by
  arm, language and verdict. A test compares the table in `docs/submission/SHOTS.md` with the committed answers.
- The write-up shows both arms of that run as a table, and its title ends "It made times up, mostly in Malay."

## v1.0.9 (2026-12-28)

- New picture for the write-up, `masuk-waktu-shot-14-langkawi-pair.png`: the same question in English and in Malay, the same empty tool
  result, and two different answers. `scripts/post_shots.py` can now set two captures side by side.
- The write-up has a new second half to its title and a new finding: with the same empty tool result, version 1 said so in English and made up
  a time in 11 of 20 Malay runs. `eval/argument.py` writes the counts into `docs/MEASUREMENTS.md`, from the committed runs.
- `eval/sentry_cost.py` compares the cost Sentry shows for the evaluation's model calls with Cloudflare's rates for the same tokens.
- `eval/empty_tool.py` asked version 1 all 52 questions with a timetable that is always empty. As released it made up a time for 15 of 26 Malay
  questions and 2 of 26 English ones. With its prompt in Malay it was 6 and 7. The third arm, JAKIM's sentence in Malay, has not been run yet.

## v1.0.8 (2026-12-27)

- The home page shows the whole finding from its first paint: 18:58, "5 min early" and JAKIM's 19:03. It used to be empty until the replay
  had run. The first replay now moves only the sun, which no longer crosses the headline.
- The write-up opens with the wrong answer and a four-line summary, before "What I Built", and has a one-line description for link previews.
- The write-up and the README link to the new film (90 seconds, real Sentry screens and one unedited take of the live demo).
- The write-up links to Sentry's public page for the `AnsweredWithoutTool` issue, and counts five days of the canary: 59 of 60,
  36 of 36 of them since JAKIM's weekly timetable failed.
- The write-up says in one sentence that "The time is wrong" reaches Sentry on the answer's trace, and that the records so far are our tests.

## v1.0.7 (2026-12-25)

- The write-up's picture of the failed `get_prayer_times` call shows its fourth number whole; it was cut in half at the right edge. A test
  now refuses any numbered circle that does not fit in its picture.

## v1.0.6 (2026-12-25)

- The write-up's pictures: the Sentry dashboard after its new layout, with every release from 1.0.0 to 3.2.0 and the canary by day;
  version 3 on the very trace the text cites; and the failed `get_prayer_times` call from the day JAKIM's weekly timetable was down.

## v1.0.5 (2026-12-25)

- Under an answer on `/try`, "The time is right" / "The time is wrong" with an optional short note. It reaches Sentry as User Feedback on
  that answer's trace, with the zone and date; only an answer the agent gave takes it, once, and no name, e-mail or IP is sent.
- When that feedback cannot be sent, "Send it again" works: the agent no longer forgets the answer before Sentry has been given it.

## v1.0.4 (2026-12-25)

- Agent version 3.2, release `masuk-waktu@3.2.0`, is the live demo. Asked about a whole state, or with no town, it asks back with a
  fixed sentence that lists JAKIM's zones, instead of picking a town itself. It looks up only a place the visitor wrote.
- Measured before the switch: 52 of 52 on the golden set and 30 of 30 conversation turns. Asked through the public site after it: 24 of 24
  off-script questions, the set whose misses it was built against.

## v1.0.3 (2026-12-25)

- JAKIM's `bearing` reaches the model and Sentry with its degree and minute signs, not with HTML entities.
- The write-up's picture of the version 1 tool span no longer shows those entities, and the caption under the comparison of
  versions 1 and 3 names the version 3 trace in the picture.

## v1.0.2 (2026-12-25)

- The write-up tells how JAKIM's weekly timetable failed: the trace as Sentry has it, the alert, the fix and the same questions
  afterwards. `eval/incident.py --write` puts those numbers in the measurements page, and the gate checks them.
- The daily canary, and every other evaluation, reads the right time from another JAKIM period when the weekly one fails.
- One headline everywhere: "My prayer-time agent was five minutes early." on the home page (both languages), the share card, the
  write-up and its cover, the README and the video title. The line under it now gives the two times.
- `eval/incident.py` keeps the runs that failed while JAKIM's weekly timetable was down, as Sentry has them, next to the
  same kind of questions answered after the fix.
- The Sentry dashboard shows the verdicts of every release without scrolling, evaluation and canary told apart, and the canary
  as one bar a day. `scripts/sentry_setup.py --apply` now changes a widget that differs from the config, under its own id.

## v1.0.1 (2026-12-25)

Commit `0f92905`; no git tag.

- Agent version 3.1 is release `masuk-waktu@3.1.1`: a question about tomorrow, or any later day, is answered even while
  JAKIM's weekly timetable fails. The day is read from the month, or from JAKIM's one-day request, before the week.
- When a run fails, the site keeps the agent's reply, so the page shows what happened and the trace ID to find it in Sentry.

## v1.0.0 (2026-12-24)

- The write-up shows the e-mail Sentry sent when version 3.1 raised its first `AnsweredWithoutTool` issue.
- The README pictures show the home page as it is now, and the README links the demo video.

## v0.5.0 (2026-12-24)

Commit `81d91a9`; no git tag.


- The off-script questions were asked to version 3 and version 3.1 through the public site: 10 and 16 of 24 right. The write-up has
  a section on what the golden set missed, including what version 3.1 does worse.
- The demo film shows Sentry itself: the trace, the tool span with the zone it asked for, Explore and the dashboard. It ends on the
  live agent filmed on a phone screen in one take at its real speed. The narration is the same.
- The home page plays the wrong answer against a horizon: the sun is still on the line when the agent says it is Maghrib, and
  under it at the time JAKIM gives. It can be played again.
- Dark theme: the site follows the device, and a switch in the header overrides it.

## v0.4.0 (2026-12-24)

Commit `52ead48`; no git tag.

- Agent version 3.1, release `masuk-waktu@3.1.0`, is the live demo: an answer with no tool call behind it
  may only ask for a place or decline, anything else becomes a fixed sentence and one Sentry issue; answers follow the
  language of the question just asked; a whole state is asked about with one short list of places.
- Sentry receives a fixed server name instead of the machine's own.
- A set of 24 off-script questions and a runner that asks them to the live demo, once per release.

## v0.3.8 (2026-12-23)

- The write-up has a new title and says who the agent is for; the findings follow the template's three questions, and two
  screenshots stand next to the claims they support. The demo video is embedded.
- A new Sentry picture: every wrong evaluation answer in Explore, grouped by release and by kind of failure.
- The write-up reports the daily canary, including the question its own cap refused on the first day.

## v0.3.7 (2026-12-23)

- The write-up's Sentry screenshots are cut to the panel they are about, at most 1,000 px wide, with numbered marks and a
  one-line legend; rows that named the evaluation machine are gone.
- A new picture sets version 1's zone for Johor Bahru above version 3's.
- Image addresses in the write-up carry the hash of their file, so a changed picture is never served from an old cache.

## v0.3.6 (2026-12-23)

- The canary's daily cap is 1,600 Neurons, and the demo's 7,600: the first value stopped the last question of the first
  canary day. The measurements show budget refusals in a column of their own.

## v0.3.5 (2026-12-23)

- A daily canary: twelve golden-set questions asked to the live demo every morning and judged against JAKIM's times for
  that day, each one a trace in the Sentry environment `canary` with the verdict on its root span.
- The canary has its own cap of 1,200 Neurons a day; the demo's goes from 9,000 to 8,000.
- The write-up reports the live-site check: 20 of 20 right on each of the phone and laptop views, with their p95 times.
- The demo video gets a caption file, `video/demo.vtt`, written from the captions burned into the film.
- The README's stage picture is taken again from the live site, so its label matches the stage today.

## v0.3.4 (2026-12-20)

- README measurements cover versions 2 and 3, the conversations and the live site, with a still of the home page's
  results; the stage label and About no longer call the recorded version 2 answers wrong.

## v0.3.3 (2026-12-20)

- Eight Sentry screenshots in the write-up, each caption naming a trace id from a committed result file; two planned
  shots of events that never happened are left out.

## v0.3.2 (2026-12-20)

- Home shows each version's result on the whole golden set, from the same rows as `/stage`, with a link to the replay.
- The live-site check (20 golden-set questions through the public site on WebKit and Chromium) is recorded in the
  measurements: 40 of 40 right against JAKIM, no console errors.

## v0.3.1 (2026-12-20)

- The demo is public: basic auth is removed from the site.
- Tooling for the live-site check: questions asked through the deployed site, judged against JAKIM into the
  measurements, with the gate checking that section.

## v0.3.0 (2026-12-20)

- The last evaluation run (version 3 conversations on the 70B model, 30 of 30 turns) is scored and read back from Sentry.
- The demo gets 9,000 Neurons a day now that the evaluation runs are over; the eval cap is 0.
- Every evaluation trace is read back from the Sentry API and compared with its result file (`eval/sentry_pull.py`).
- README with a two-minute judge path, how it works, measurements, limits and a local `docker compose` setup.
- Community files, issue and pull request templates, and a CI workflow.
- CI also runs the gate on macOS under its bash 3.2; deploy versions below are git tags.
- The demo film (88 s) adds a scene with the golden-set results of versions 1, 2 and 3, and reads back from Sentry one row per version.
- README pictures captured again from the current stage (summary line "1 of 3").

## v0.2.0 (2026-12-17)

- The agent (version 3) runs next to the web app; `/try` asks it live, with per-step numbers.
- `/stage` replays recorded runs of all three versions with the spans Sentry stored.
- One Sentry issue alert for new demo issues and the "Masuk Waktu by release" dashboard, made by `scripts/sentry_setup.py`.
- Share card and write-up cover rendered from the site itself.

## v0.1.1 (2026-12-16)

- Site skeleton on the starter kit, deployed as a private preview.

## v0.1.0 (2026-12-16)

- First deploy of the skeleton.
