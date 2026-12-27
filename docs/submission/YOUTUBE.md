# YouTube upload

The file is `video/demo.mp4` (90 seconds, 1920 × 1080). Its hash and loudness are in `video/JANA.json`.

The film linked now: https://youtu.be/lSMxflsQs68, uploaded 25 Dec 2026 from the file with sha256
`a3661121e5935ca858a222bd0465e328e85282fe3841ac091a036c52c6d9453f`. The write-up and the README link to this one. The earlier film stays
at its old address, and nothing links to it.

To upload: the film of 28 Dec 2026, sha256 `095136a7fbfc29620e1e1e72b2a077dbfe0dce14c78f510e0d2d780b094c494d`.
It opens on the two Langkawi traces (D79). The write-up and the README link to it once it has an address; until then they keep the film above.

| Field | Value |
| --- | --- |
| Title | My prayer-time agent was five minutes early (Masuk Waktu, Sentry Agent Tracing Challenge) |
| Visibility | Unlisted |
| Audience | No, it's not made for kids |
| Altered or synthetic content | Yes (the narration voice is synthesized) |
| Category | Science & Technology |
| Captions | Burned into the picture, and upload `video/demo.vtt` as the English subtitle track (same words and times, written by `node video/captions.mjs`) |

## Description

```
A prayer-times agent for Malaysia, traced end to end with Sentry Agent Tracing.

The same question, asked twice: in English version 1 said the time was not available, in Malay it said 19:30. Its tool had returned nothing, both times.

Version 1 let the model choose JAKIM's zone code. For Johor Bahru it chose JHR01, two islands off the coast: every span was ok, and the answer was 5 minutes early. Version 3 finds the zone in code, checks the answer against the tool, and every trace is read back from Sentry and compared with the result files.

Try it: https://masuk-waktu.sasateguh.com
Code: https://github.com/aimanmalib/masuk-waktu

Times come from JAKIM e-Solat. Not an official JAKIM service. Built with Llama.
Entry for the Sentry Agent Tracing Challenge on DEV.
```
