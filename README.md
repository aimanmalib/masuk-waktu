# Masuk Waktu

**Every span was green. The prayer time was still wrong.**

Masuk Waktu is a small bilingual (Malay/English) agent that answers prayer-time questions for places in Malaysia, using
JAKIM's public e-Solat data. It is also a tracing case study: the agent can call every tool successfully, get HTTP 200 back,
pick a valid zone code, and still answer for the wrong place.

Built for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02) on DEV.

## Status

Work in progress. The first commit was made after the Entry Period began (9 December 2026). The site skeleton is up;
the agent comes next. How to run and test it: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md). Decisions: [docs/02-DECISIONS.md](docs/02-DECISIONS.md).

## Licence

Code: [MIT](LICENSE).
