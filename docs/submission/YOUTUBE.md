# YouTube upload

The file is `video/demo.mp4` (88 seconds, 1920 × 1080). Its hash and loudness are in `video/JANA.json`.

| Field | Value |
| --- | --- |
| Title | Every span was green. The prayer time was wrong. (Masuk Waktu, Sentry Agent Tracing Challenge) |
| Visibility | Unlisted |
| Audience | No, it's not made for kids |
| Altered or synthetic content | Yes (the narration voice is synthesized) |
| Category | Science & Technology |
| Captions | Burned into the picture, and upload `video/demo.vtt` as the English subtitle track (same words and times, written by `node video/captions.mjs`) |

## Description

```
A prayer-times agent for Malaysia, traced end to end with Sentry Agent Tracing.

Version 1 let the model choose JAKIM's zone code. For Johor Bahru it chose JHR01, two islands off the coast: every span was ok, and the answer was 5 minutes early. Version 3 finds the zone in code, checks the answer against the tool, and every trace is read back from Sentry and compared with the result files.

Try it: https://masuk-waktu.sasateguh.com
Code: https://github.com/aimanmalib/masuk-waktu

Times come from JAKIM e-Solat. Not an official JAKIM service. Built with Llama.
Entry for the Sentry Agent Tracing Challenge on DEV.
```
