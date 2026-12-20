// Demo film floor: the numbers on screen are the ones video/facts.mjs reads from docs/MEASUREMENTS.md and the live
// capture, every number the narration says is in a source file, and docs/submission/VIDEO-SCRIPT.md carries each line.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { facts } from "../video/facts.mjs";

const root = join(fileURLToPath(import.meta.url), "..", "..");
const read = (...p) => readFileSync(join(root, ...p), "utf8");
const film = JSON.parse(read("video", "filem.json"));
const { baris } = JSON.parse(read("video", "skrip.json"));

test("the film's on-screen numbers are what facts.mjs reads from the measurements and the live capture", () => {
  const want = facts(root);
  for (const [k, v] of Object.entries(want)) assert.equal(film.teks[k], v, `filem.json teks.${k} (run: node video/facts.mjs)`);
});

test("every number the narration says is in the measurements, the stage data or the live capture", () => {
  const sources = read("docs", "MEASUREMENTS.md") + read("data", "stage.json") + read("video", "assets", "record.json");
  for (const b of baris) {
    // "version 1", "version 3" name the agent versions, not measurements.
    const said = b.sari.replace(/\bversion \d\b/gi, " ");
    for (const n of said.match(/[A-Z]{3}\d\d|\d+(?::\d\d)?/g) ?? []) assert.ok(sources.includes(n), `${b.id}: "${n}" has no source`);
  }
});

test("every voice line is timed in the film and written in VIDEO-SCRIPT.md", () => {
  const script = read("docs", "submission", "VIDEO-SCRIPT.md");
  const timed = new Set(film.suara.map((s) => s.id));
  for (const b of baris) {
    assert.ok(timed.has(b.id), `${b.id} has no start time in filem.json`);
    assert.ok(script.includes(b.sari), `VIDEO-SCRIPT.md is missing the line "${b.id}"`);
  }
});

test("table() reads a markdown table by its first header and a column it must have", async () => {
  const { table } = await import("../video/facts.mjs");
  const md = "x\n| Version | Model | Answers |\n| --- | --- | --- |\n| v1 | 70b | 156 |\n\nafter";
  assert.deepEqual(table(md, "Version", "Answers"), [{ Version: "v1", Model: "70b", Answers: "156" }]);
  assert.throws(() => table(md, "Version", "Traces"));
});

test("video/demo.vtt is the burned-in captions: every narration line, in order, no two cues on screen at once", async () => {
  const { cues, vtt } = await import("../video/captions.mjs");
  const list = cues(read("video", "index.html"));
  assert.equal(read("video", "demo.vtt"), vtt(list), "video/demo.vtt is out of date (run: node video/captions.mjs)");
  const said = list.map((c) => c.text).join(" ");
  assert.equal(said, baris.map((b) => b.sari).join(" "), "the captions do not read as the narration in skrip.json");
  list.forEach((c, i) => {
    assert.ok(c.end > c.start, `cue ${i + 1} has no length`);
    if (i) assert.ok(c.start >= list[i - 1].end, `cue ${i + 1} starts before cue ${i} ends`);
  });
  assert.ok(list.at(-1).end <= film.tempoh, "the last caption runs past the film");
});

test("cues() ends a caption where the next starts and decodes entities", async () => {
  const { cues, vtt } = await import("../video/captions.mjs");
  const html = '<div id="cap-a-0" class="clip cap" data-start="0.5" data-duration="2" data-track-index="30"><span>Bahru &amp; JAKIM&#39;s</span></div>' +
    '<div id="cap-a-1" class="clip cap" data-start="2" data-duration="1" data-track-index="30"><span>list.</span></div>';
  assert.deepEqual(cues(html), [{ start: 0.5, end: 2, text: "Bahru & JAKIM's" }, { start: 2, end: 3, text: "list." }]);
  assert.match(vtt(cues(html)), /^WEBVTT\n\n1\n00:00:00\.500 --> 00:00:02\.000\nBahru & JAKIM's\n/);
});
