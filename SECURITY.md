# Security

## Reporting a vulnerability

Please report privately through GitHub: the **Security** tab of this repository, then **Report a vulnerability**. If that
button is not shown, open an issue that says only that you have a security report, with no details, and the maintainer
will arrange a private channel.

Include what you found, how to reproduce it and what an attacker could do with it. You will get a reply within seven days.

## Scope

- The web app and its `/api/ask` route, the agent service in `agent/`, and the deploy files in `deploy/`.
- Keys: the agent reads the Workers AI token and the Sentry DSN from environment files at run time; none are in the
  repository or the images. A key found in this repository's history is a vulnerability: report it.

Out of scope: JAKIM e-Solat, Cloudflare and Sentry themselves (report to them), and the free daily model allowance
running out, which the demo reports by design.

## Supported versions

Only the latest commit on `main` and the hosted demo are supported.
