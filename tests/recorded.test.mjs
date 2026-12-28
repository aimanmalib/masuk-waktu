// The recorded answer /api/ask sends when the free allowance is used up: this very question, else the page language's default.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { pickRecorded } from "../lib/recorded.ts";

const root = join(fileURLToPath(import.meta.url), "..", "..");
const data = JSON.parse(readFileSync(join(root, "data/recorded.json"), "utf8"));

test("the same question finds its own recording, whatever the page language, case, spacing or closing mark", () => {
  for (const kept of data.recordings) {
    for (const asked of [kept.question, `  ${kept.question.toUpperCase().replace(/ /g, "  ")} `, kept.question.replace(/[?.]+$/, "")]) {
      for (const lang of ["en", "ms"]) {
        const found = pickRecorded(asked, lang, data);
        assert.equal(found.traceId, kept.traceId, asked);
        assert.equal(found.version, data.version);
      }
    }
  }
});

test("a question with no recording gets the default in the page's language, never a near match", () => {
  const near = data.recordings[0].question.replace(/\?$/, " please?");
  for (const lang of ["en", "ms"]) {
    for (const asked of [near, "Subuh in Atlantis?", "?"]) {
      const found = pickRecorded(asked, lang, data);
      assert.equal(found.case, data.defaults[lang]);
      assert.equal(found.lang, lang);
    }
  }
  assert.equal(pickRecorded("Subuh in Atlantis?", "fr", data), undefined);
});
