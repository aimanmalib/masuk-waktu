# Video script

The demo film, 90 seconds, 1920 × 1080, English narration with the same words burned in as captions. No music.
The pictures of the product are the running site, taken by a real browser with `video/record.mjs`: the home page, the stage, and `/try` asked live and filmed in one take at its real speed. The pictures of Sentry are cut from screenshots of its own pages with `video/cuts.py`. The numbers on screen are written into `video/filem.json` by `video/facts.mjs` from `docs/MEASUREMENTS.md`; `tests/video.test.mjs` checks them, and checks that every number spoken has a source.

| Time | Narration (and caption) | Picture |
| --- | --- | --- |
| 0:00.3–0:09.0 | I asked my agent the same question twice. In English it said: not available. In Malay it said: 19:30. The tool had returned nothing, both times. | Two traces in Sentry, side by side: Maghrib in Langkawi tomorrow, asked of version 1 in English and in Malay. Both tool spans show status NO_RECORD!. Under them the two answers: not available, and 19:30. Rows left out are shown by a dashed line. |
| 0:09.5–0:16.8 | It had done this before, more quietly. Maghrib in Johor Bahru: it said 18:58. JAKIM says 19:03. | The live home page: the recorded v1 answer, 18:58 for zone JHR01, stamped 5 min early, then JAKIM's 19:03 for Johor Bahru (JHR02). |
| 0:17.3–0:20.4 | In Sentry, every span of that run is green. | Sentry's own trace view of that run: 7 spans, 0 issues; then the model call, the tool call and the answer it gave, each marked as it is named. |
| 0:21.1–0:29.5 | But the tool span shows the zone the model picked: JHR01. A real code, for two islands off the coast. No error anywhere. | Sentry's tool span, close: status ok, the zone the model asked for (JHR01) marked, then JAKIM's status OK! marked. Rows left out are shown by a dashed line. |
| 0:29.9–0:40.7 | On 52 golden questions, asked three times, version 1 was right 34 times out of 156. 82 of the misses were a real zone in the wrong place. | Sentry Explore, wrong answers by release and kind, behind a card: a count runs up to 34/156 (21.8 %), version 1 on 70b; then one square per answer: 34 right, 82 a real zone in the wrong place, 40 no such zone. Explore counts every evaluation run, so its numbers are larger than the card's. |
| 0:41.3–0:48.1 | Version 3 takes the choice away from the model. A find-zone tool matches the town against JAKIM's own zone list. | The stage with all three recorded runs, then close on version 3's steps: find_zone(place="Johor Bahru"), status ok. |
| 0:48.6–0:56.7 | The time tool only takes a zone that was found, and the answer must quote the time the tool returned. Now the trace reads JHR02. | Down the same run: get_prayer_times(zone="JHR02"), then the answer card, 19:04, which matches JAKIM for that day, with its trace ID. |
| 0:57.5–1:10.7 | On the same 52 questions, version 2, with all 60 zones in its prompt, got 52. Version 3 got 51 on about two thirds of the tokens, and its one miss returned no answer at all. | The Sentry dashboard by release, behind a card with the golden set on 70b: version 1 34/156, version 2 52/52, version 3 51/52, each with its median tokens per answer: 992, 3,912, 2,494. |
| 1:11.2–1:16.6 | Every morning, twelve questions go to the live agent. Many of yesterday's right answers are wrong today. | The daily canary: a card with five mornings, 23 to 27 December, the release that answered and its score out of 12 (11/12 on the first day), beside Sentry's own chart of the first three. |
| 1:19.0–1:23.0 | Ask a follow-up, and it keeps the place. Try it in Malay or English. | The live agent on a phone-sized screen, filmed in one take at its real speed: Maghrib in Johor Bahru with its trace ID, then And tomorrow? typed and answered for the same zone. |
| 1:25.2–1:28.0 | Masuk Waktu. Traced end to end with Sentry. | Closing card: Masuk Waktu, masuk-waktu.sasateguh.com, Built with Llama. |

## How it is made

1. `node video/record.mjs <site> video/assets` takes the stills, films the phone clip (`video/mentah/try-phone.mp4`, not committed) and writes `video/assets/record.json` (questions, answers, zones, trace ids, and when each answer appears). `python3 video/cuts.py <captures>` cuts the Sentry pictures listed in `video/cuts.json`; it refuses rows that name the evaluation machine.
2. `node video/facts.mjs` writes the measured numbers, the recorded run's zone and trace, and the clip's start into `video/filem.json`.
3. The video kit turns `video/index.tmpl` into `video/index.html`, renders it with Hyperframes, sets loudness to −16.5 LUFS and writes `video/JANA.json` (hashes of the film and each voice line, and the loudness measured).

The film opens on the two Langkawi runs of version 1 that the write-up shows, then version 1's golden-set results, the same golden set for versions 1, 2 and 3 on 70b, a recorded version 3 run, five mornings of the daily canary, and the live agent (version 3.1 when it was filmed) answering. Every measured number on the cards comes from `docs/MEASUREMENTS.md`.

"Many of yesterday's right answers are wrong today" is checked too: from one canary morning to the next, half of the twelve expected times change.
