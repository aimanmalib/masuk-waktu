// `npm run build` starts with `node scripts/tokens.mjs --check`. The Docker build context leaves out docs/
// (.dockerignore), so the check must pass there without docs/images/logo.svg, and still catch a stale logo in the repo.
import { test } from "node:test";
import assert from "node:assert/strict";
import { cpSync, mkdtempSync, rmSync, symlinkSync, writeFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const root = join(fileURLToPath(import.meta.url), "..", "..");
const BUILD_INPUTS = ["scripts/tokens.mjs", "design/tokens.json", "kit.config.json", "app/tokens.css", "app/icon.svg"];

function copy(withDocs) {
  const dir = mkdtempSync(join(tmpdir(), "tokens-check-"));
  for (const file of BUILD_INPUTS) cpSync(join(root, file), join(dir, file));
  if (withDocs) cpSync(join(root, "docs/images/logo.svg"), join(dir, "docs/images/logo.svg"));
  return dir;
}

const check = (dir) => spawnSync(process.execPath, [join(dir, "scripts/tokens.mjs"), "--check"], { encoding: "utf8" });

test("the check passes in a build context without docs/, like the Docker image", () => {
  const dir = copy(false);
  try {
    assert.ok(!existsSync(join(dir, "docs")));
    const run = check(dir);
    assert.equal(run.status, 0, run.stderr);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("the check still fails on a stale README logo when docs/ is there", () => {
  const dir = copy(true);
  try {
    assert.equal(check(dir).status, 0);
    writeFileSync(join(dir, "docs/images/logo.svg"), "<svg/>\n");
    assert.equal(check(dir).status, 1);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("a stale logo is caught through a linked folder too, like the temporary folder on macOS", () => {
  const dir = copy(true);
  const links = mkdtempSync(join(tmpdir(), "tokens-link-"));
  try {
    symlinkSync(dir, join(links, "repo"));
    writeFileSync(join(dir, "docs/images/logo.svg"), "<svg/>\n");
    assert.equal(check(join(links, "repo")).status, 1);
  } finally {
    rmSync(links, { recursive: true, force: true });
    rmSync(dir, { recursive: true, force: true });
  }
});
