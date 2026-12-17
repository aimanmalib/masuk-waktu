// Deploy floor, no Docker needed: `npm test`.
//  1. The compose service key is project-prefixed (on a shared network a bare `web` is a network-wide alias).
//  2. The Traefik route renders with no placeholder left, in both modes:
//     behind basic auth (everything but /post/ asks for a login) and public (no auth line survives).
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(fileURLToPath(import.meta.url), "..", "..");
// A fixture login, not a real one: apr1 hash shape with `$`, `/` and `.` in it, to exercise the sed delimiter.
const HASH = "judge:$apr1$fixture.$a/b.c0DeF1gH2iJ3kL4mN5oP6";

function route(withAuth) {
  const dir = mkdtempSync(join(tmpdir(), "route-"));
  try {
    const auth = join(dir, "basic.env");
    writeFileSync(auth, `BASIC_USER=judge\nBASIC_PASS=fixture\nBASIC_HTPASSWD=${HASH}\n`);
    const site = join(dir, "site.env");
    writeFileSync(site, `SITE_ID=demo\nSITE_URL=https://demo.example.org\nBASIC_AUTH_ENV=${withAuth ? auth : ""}\n`);
    return execFileSync("bash", [join(root, "deploy/deploy.sh"), "--print-route"], {
      env: { PATH: process.env.PATH, HOME: dir, SITE_ENV: site },
      encoding: "utf8",
    });
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

test("compose service key is prefixed with the project name", () => {
  const compose = readFileSync(join(root, "deploy/compose.yaml"), "utf8");
  const services = compose.split("\n").filter((l) => /^  [\w-]+:\s*$/.test(l)).map((l) => l.trim().slice(0, -1));
  assert.ok(services.length > 0);
  for (const name of services.filter((n) => !["coolify", "default"].includes(n))) assert.match(name, /^masuk-waktu-/);
  assert.match(compose, /cpus: 0\.5/);
  assert.match(compose, /mem_limit: 512m/);
  assert.match(compose, /entri:/);
});

test("route behind basic auth: login on the site, /post/ stays open", () => {
  const out = route(true);
  assert.doesNotMatch(out, /__[A-Z]+__|#auth/);
  assert.match(out, /middlewares: \[entri-demo-auth, entri-demo-compress\]/);
  assert.match(out, /entri-demo-post:\n[\s\S]*?PathPrefix\(`\/post\/`\)[\s\S]*?middlewares: \[entri-demo-compress\]/);
  assert.ok(out.includes(`users: ["${HASH}"]`), "the hash is copied byte for byte");
  assert.match(out, /Host\(`demo\.example\.org`\)/);
});

test("public route: no auth router or middleware is left", () => {
  const out = route(false);
  assert.doesNotMatch(out, /__[A-Z]+__|#auth|basicAuth|-post:|-auth/);
  assert.match(out, /middlewares: \[entri-demo-compress\]/);
});

// The agent (PRD §4.7): its own image, only on the project network, keys from env_file at run time, same limits as web.
test("agent service is internal, keyed at run time and limited", () => {
  const compose = readFileSync(join(root, "deploy/compose.yaml"), "utf8");
  const agent = compose.split("\nnetworks:")[0].split(/\n  (?=masuk-waktu-)/).find((block) => block.startsWith("masuk-waktu-agent:"));
  assert.ok(agent, "a masuk-waktu-agent service");
  assert.match(agent, /networks: \[default\]/);
  assert.doesNotMatch(agent, /coolify|ports:/);
  assert.match(agent, /env_file:\n\s+- \$\{KEYS_DIR[^}]*\}\/sentry\.env\n\s+- \$\{KEYS_DIR\}\/cloudflare\.env/);
  assert.match(agent, /MASUK_WAKTU_ENV: demo/);
  assert.match(agent, /cpus: 0\.5/);
  assert.match(agent, /mem_limit: 512m/);
  assert.match(agent, /read_only: true/);
  assert.match(compose, /AGENT_URL: http:\/\/\$\{SITE_ID\}-agent:8000/);
  const dockerfile = readFileSync(join(root, "agent/Dockerfile"), "utf8");
  assert.match(dockerfile, /--workers", "1"/);
  assert.doesNotMatch(dockerfile, /SENTRY_DSN|CF_API_TOKEN|torch/);
});
