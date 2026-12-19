# Video script

The demo film, 88 seconds, 1920 × 1080, English narration with the same words burned in as captions. No music.
Every picture of the product is the running site, taken by a real browser with `video/record.mjs` (the home page, the stage, and `/try` asked live). The numbers on screen are written into `video/filem.json` by `video/facts.mjs` from `docs/MEASUREMENTS.md`; `tests/video.test.mjs` checks them, and checks that every number spoken has a source.

| Time | Narration (and caption) | Picture |
| --- | --- | --- |
| 0:00.4–0:07.2 | I asked my prayer-times agent for Maghrib in Johor Bahru. It said 18:58. JAKIM says 19:03. | The live home page: the recorded v1 answer, 18:58 for zone JHR01, beside JAKIM's 19:03 for Johor Bahru (JHR02), stamped 5 min early. |
| 0:08.2–0:13.9 | In Sentry, every span of that run is green. The model call, the tool call, the answer. | The stage, version 1: three spans, each ticked with status ok, with its model, time and tokens. |
| 0:14.8–0:24.7 | But the tool span shows the zone the model picked: JHR01. A real code, for two islands off the coast. Valid code, wrong place, and no error anywhere. | Close on the tool span get_prayer_times(zone="JHR01"), then the answer card: Zone JHR01, Pulau Aur dan Pulau Pemanggil. |
| 0:25.6–0:36.4 | On 52 golden questions, asked three times, version 1 was right 34 times out of 156. 82 of the misses were a real zone in the wrong place. | A count runs up to 34/156 (21.8 %), version 1 on 70b; then one square per answer: 34 right, 82 a real zone in the wrong place, 40 no such zone. |
| 0:37.4–0:44.2 | Version 3 takes the choice away from the model. A find-zone tool matches the town against JAKIM's own zone list. | The live /try page, asked now: the answer card says Maghrib 19:03, Zone JHR02: Johor Bahru, Kota Tinggi, Mersing, Kulai. |
| 0:45.0–0:53.1 | The time tool only takes a zone that was found, and the answer must quote the time the tool returned. Now the trace reads JHR02. | What happened for that live run: find_zone(place="Johor Bahru") found, then get_prayer_times(zone="JHR02"), then the answer, with its trace ID. |
| 0:54.2–1:07.4 | On the same 52 questions, version 2, with all 60 zones in its prompt, got 52. Version 3 got 51 on about two thirds of the tokens, and its one miss returned no answer at all. | Three columns, the golden set on 70b: version 1 34/156 (21.8 %), version 2 52/52 (100.0 %), version 3 51/52 (98.1 %), each with its median tokens per answer: 992, 3,912, 2,494. |
| 1:08.6–1:15.6 | Every run is scored by a script, and every trace is read back from Sentry. The tokens matched on every one. | The measurements: traces in Sentry for v1 70b, v2 70b, v3 70b and v3 8b, all found, tokens Sentry / file equal in every row. |
| 1:17.0–1:21.0 | Ask a follow-up, and it keeps the place. Try it in Malay or English. | The live /try page: And tomorrow? answered for Johor Bahru, 19:04, zone JHR02, with no zone lookup in its trace. |
| 1:23.0–1:25.8 | Masuk Waktu. Traced end to end with Sentry. | Closing card: Masuk Waktu, masuk-waktu.sasateguh.com, Built with Llama. |

## How it is made

1. `node video/record.mjs <site> video/assets` takes the stills and writes `video/assets/record.json` (questions, answers, zones, trace ids).
2. `node video/facts.mjs` writes the measured numbers into `video/filem.json`.
3. The video kit turns `video/index.tmpl` into `video/index.html`, renders it with Hyperframes, sets loudness to −16.5 LUFS and writes `video/JANA.json` (hashes of the film and each voice line, and the loudness measured).

The film shows version 1's golden-set results, the same golden set for versions 1, 2 and 3 on 70b, and version 3 answering live. Every row comes from `docs/MEASUREMENTS.md`.
