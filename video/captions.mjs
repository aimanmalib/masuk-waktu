// Writes video/demo.vtt, the sidecar captions for video/demo.mp4, from the caption clips the film already burns into
// the picture (video/index.html, the `cap` clips). Same words, same times; a cue ends where the next one starts so two
// captions never show at once. `node video/captions.mjs --check` fails when the committed file is out of date.
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const here = join(fileURLToPath(import.meta.url), "..");

const decode = (s) =>
  s.replace(/<[^>]+>/g, "").replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();

export function cues(html) {
  const out = [];
  const re = /<div id="cap-[^"]*" class="clip cap" data-start="([\d.]+)" data-duration="([\d.]+)"[^>]*>([\s\S]*?)<\/div>/g;
  for (const m of html.matchAll(re)) out.push({ start: Number(m[1]), end: Number(m[1]) + Number(m[2]), text: decode(m[3]) });
  out.sort((a, b) => a.start - b.start);
  for (let i = 0; i + 1 < out.length; i++) out[i].end = Math.min(out[i].end, out[i + 1].start);
  return out;
}

const stamp = (s) => {
  const ms = Math.round(s * 1000);
  const p = (n, w = 2) => String(n).padStart(w, "0");
  return `${p(Math.floor(ms / 3600000))}:${p(Math.floor(ms / 60000) % 60)}:${p(Math.floor(ms / 1000) % 60)}.${p(ms % 1000, 3)}`;
};

export function vtt(list) {
  return ["WEBVTT", "", ...list.flatMap((c, i) => [String(i + 1), `${stamp(c.start)} --> ${stamp(c.end)}`, c.text, ""])].join("\n");
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const want = vtt(cues(readFileSync(join(here, "index.html"), "utf8")));
  const file = join(here, "demo.vtt");
  if (process.argv.includes("--check")) {
    let have = "";
    try { have = readFileSync(file, "utf8"); } catch {}
    if (have !== want) { console.error("video/demo.vtt is out of date: run node video/captions.mjs"); process.exit(1); }
  } else writeFileSync(file, want);
}
