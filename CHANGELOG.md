# Changelog

Notable changes to Masuk Waktu. Versions are deploy tags of the hosted demo; the agent versions (v1, v2, v3) are Sentry
releases and are described in the [README](README.md#how-it-works).

## Unreleased

- The README's stage picture is taken again from the live site, so its label matches the stage today.
- README measurements cover versions 2 and 3, the conversations and the live site, with a still of the home page's
  results; the stage label no longer calls the recorded version 2 answers wrong.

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
