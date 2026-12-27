// Every shell script the README tells a reader to run (`bash x.sh` or `./x.sh`) is run by public CI under the
// bash 3.2 that macOS ships as /bin/bash, and every CI job stays off while the repository is private. `npm test`.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(fileURLToPath(import.meta.url), "..", "..");
const readme = readFileSync(join(root, "README.md"), "utf8");
const ci = readFileSync(join(root, ".github", "workflows", "ci.yml"), "utf8");

// Jobs as { name: body } from the two-space-indented keys under `jobs:`.
function jobs(yaml) {
  const body = yaml.split(/^jobs:\s*$/m)[1] ?? "";
  const out = {};
  let name = null;
  for (const line of body.split("\n")) {
    const m = line.match(/^ {2}([\w-]+):\s*$/);
    if (m) out[(name = m[1])] = "";
    else if (name) out[name] += line + "\n";
  }
  return out;
}

const readmeScripts = [...readme.matchAll(/(?:\bbash\s+|(?<![\w/.-])\.\/)([\w][\w./-]*\.sh)\b/g)].map((m) => m[1]);

test("the README points readers at shell scripts", () => {
  assert.ok(readmeScripts.includes("scripts/gate.sh"), `found ${readmeScripts.join(" ")}`);
});

test("a macOS job checks for bash 3.2 and runs every README script with /bin/bash", () => {
  const macos = Object.values(jobs(ci)).filter((b) => /runs-on:\s*macos-/.test(b));
  assert.equal(macos.length, 1);
  assert.match(macos[0], /BASH_VERSINFO.*= 3\.2/);
  for (const script of new Set(readmeScripts)) assert.ok(macos[0].includes(`/bin/bash ${script}`), script);
});

test("CI can be started by hand, because a repository made public without a push starts no run", () => {
  const on = ci.match(/^on:\n((?: .*\n|\n)+)/m)?.[1] ?? "";
  assert.match(on, /^ {2}workflow_dispatch:\s*$/m);
  assert.match(on, /^ {2}push:\s*$/m);
  assert.match(on, /^ {2}pull_request:\s*$/m);
});

test("every CI job is skipped while the repository is private", () => {
  const all = jobs(ci);
  assert.ok(Object.keys(all).length >= 3);
  for (const [name, body] of Object.entries(all)) {
    assert.match(body, /if: \$\{\{ !github\.event\.repository\.private \}\}/, name);
  }
});
