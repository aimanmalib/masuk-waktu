// The DEV write-up (docs/submission/POST.md): the official template's sections in order, every measured number in
// docs/MEASUREMENTS.md, every trace id in a committed result file, images within the limit and from /post/.
// Placeholders `<<TBD …>>` mark what waits for the version 2 and 3 runs; the length limit applies once none is left.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { notIn, proseNumbers } from "./lib/prose.mjs";

const root = join(fileURLToPath(import.meta.url), "..", "..");
const read = (...p) => readFileSync(join(root, ...p), "utf8");
const post = read("docs", "submission", "POST.md");
const measurements = read("docs", "MEASUREMENTS.md");
const shots = read("docs", "submission", "SHOTS.md");
const results = readdirSync(join(root, "eval", "results")).filter((f) => f.endsWith(".jsonl")).map((f) => read("eval", "results", f)).join("");
const incident = readdirSync(join(root, "eval", "live", "incident")).map((f) => read("eval", "live", "incident", f)).join("");

// The template's sections (contest page, prefilled post), then our credits.
const SECTIONS = ["What I Built", "Demo", "Code", "How I Traced My Agent with Sentry", "What the Traces Showed",
  "Traces and Screenshots", "Bonus", "Credits"];
const TAGS = "devchallenge, sentrychallenge, ai, python";
// Facts of the data, not measurements: Malaysia's zone count.
const NOT_MEASURED = new Set(["60"]);
const WORDS = [1400, 1940];
const IMAGES_MAX = 12;
const SITE = "https://masuk-waktu.sasateguh.com/post/";

const [, frontMatter, body] = post.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/) ?? [];
const placeholders = (post.match(/<<TBD/g) ?? []).length;

export function words(markdown) {
  const text = markdown
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\{%[^%]*%\}/g, " ")
    .replace(/\]\([^)]*\)/g, "]")
    .replace(/https?:\/\/\S+/g, " ");
  return text.split(/\s+/).filter((w) => /[\p{L}\p{N}]/u.test(w)).length;
}

test("front matter: unpublished, the challenge tags, a cover from /post/", () => {
  assert.ok(frontMatter, "POST.md starts with front matter");
  assert.match(frontMatter, /^title: \S.+$/m);
  assert.match(frontMatter, /^published: false$/m);
  assert.match(frontMatter, new RegExp(`^tags: ${TAGS}$`, "m"));
  assert.match(frontMatter, new RegExp(`^cover_image: ${SITE}\\S+$`, "m"));
});

// DEV's editor refuses a post whose front matter has a key it does not know. Besides its standard keys the post carries
// exactly one more: the field DEV's editor knows by a name ending in `_level`, with a snake_case value.
const DEV_KEYS = ["title", "published", "description", "tags", "cover_image", "canonical_url", "series"];
test("front matter: one field beyond DEV's standard keys, under the name DEV's editor knows", () => {
  const keys = [...frontMatter.matchAll(/^([a-z_]+):/gm)].map((m) => m[1]);
  const extra = keys.filter((k) => !DEV_KEYS.includes(k));
  assert.equal(extra.length, 1, `one extra front-matter key, got ${extra.join(", ")}`);
  assert.match(extra[0], /^[a-z]+_[a-z]+_level$/);
  assert.match(frontMatter, new RegExp(`^${extra[0]}: [a-z]+(_[a-z]+)+$`, "m"));
});

// DEV cannot save a post whose `{% github %}` embed points at a repository it cannot read, and the repository is
// private until submission day: the code section links to it in plain markdown instead.
test("no GitHub embed; the repository is a plain link", () => {
  assert.doesNotMatch(post, /\{%\s*github\b/);
  assert.match(body, /\[aimanmalib\/masuk-waktu\]\(https:\/\/github\.com\/aimanmalib\/masuk-waktu\)/);
});

test("the template's sections, in order, and nothing else at that level", () => {
  assert.deepEqual([...body.matchAll(/^## (.+)$/gm)].map((m) => m[1]), SECTIONS);
});

test("every measured number in the prose is in docs/MEASUREMENTS.md", () => {
  const numbers = proseNumbers(body).filter((n) => !NOT_MEASURED.has(n));
  assert.ok(numbers.length >= 20, `expected measured numbers, found ${numbers.join(" ")}`);
  assert.deepEqual(notIn(numbers, measurements), []);
});

test("every trace id is in a committed result file", () => {
  const ids = new Set(post.match(/(?<!\/share\/issue\/)\b[0-9a-f]{32}\b/g) ?? []); // a share address is not a trace
  assert.ok(ids.size > 0);
  assert.deepEqual([...ids].filter((id) => !results.includes(`"trace_id": "${id}"`) && !incident.includes(`"${id}"`)), []);
});

// The failed run is quoted span by span: the quote is the one eval/incident.py writes from what Sentry returned.
test("the quoted trace is the one in docs/MEASUREMENTS.md, word for word", () => {
  const quotes = body.match(/^```\ntrace [\s\S]*?\n```$/gm) ?? [];
  assert.equal(quotes.length, 1);
  assert.ok(measurements.includes(quotes[0]), "run eval.incident --write and copy the block");
});

test("images: at most twelve, all from /post/, each already there or on the screenshot list", () => {
  const images = [...body.matchAll(/!\[[^\]]*\]\(([^)]+)\)/g)].map((m) => m[1].split("?")[0]);
  assert.ok(images.length > 0 && images.length <= IMAGES_MAX, `${images.length} images`);
  assert.deepEqual(images.filter((src) => !src.startsWith(SITE)), []);
  const unknown = images.map((src) => src.slice(SITE.length))
    .filter((name) => !existsSync(join(root, "public", "post", name)) && !shots.includes(`\`${name}\``));
  assert.deepEqual(unknown, []);
  if (placeholders === 0) {
    assert.deepEqual(images.map((src) => src.slice(SITE.length)).filter((n) => !existsSync(join(root, "public", "post", n))), []);
  }
});

// A label drawn on a picture names the start of a trace id: a reader must find that id in the text around the picture.
test("every trace named on a picture is named in full in the write-up, the version 3 one in the caption", () => {
  const { shots: cuts } = JSON.parse(read("design", "post-shots.json"));
  const labelled = Object.entries(cuts).flatMap(([name, shot]) =>
    shot.panels.flatMap(({ label }) => [label ?? ""].flat().flatMap((words) =>
      [...words.matchAll(/trace ([0-9a-f]{8})/g)].map((m) => [name, m[1], words]))));
  assert.ok(labelled.length > 0);
  for (const [name, start, label] of labelled) {
    assert.match(body, new RegExp(`\\b${start}[0-9a-f]{24}\\b`), `${name}: ${start}`);
    if (!label.startsWith("Version 3")) continue;
    const caption = body.slice(body.indexOf(`/post/${name}`)).split("\n")[1];
    assert.ok(caption.includes(start), `${name}: the caption does not name ${start}`);
  }
});

// One entry, one sentence: whoever comes from the gallery, the video or a shared link reads the same headline (D54).
test("the write-up, the home page, the README, the design notes and the video share one headline", () => {
  const { hero } = JSON.parse(read("messages", "en.json"));
  const headline = hero.title.replace(/\.$/, "");
  assert.ok(frontMatter.includes(`\ntitle: ${headline}.`) || frontMatter.startsWith(`title: ${headline}.`), "write-up title");
  assert.ok(read("README.md").includes(`<b>${headline}.</b>`), "README");
  assert.ok(read("DESIGN.md").includes(`"${headline}."`), "DESIGN.md");
  assert.ok(read("docs", "submission", "YOUTUBE.md").includes(`| Title | ${headline} (`), "video title");
});

// The CDN keeps an image for hours: a changed picture needs a changed address (scripts/post_shots.py stamp).
test("every image address carries the hash of the file it shows", () => {
  const images = [...body.matchAll(/!\[[^\]]*\]\(([^)]+)\)/g)].map((m) => new URL(m[1]))
    .filter((url) => existsSync(join(root, "public", url.pathname)));
  assert.ok(images.length > 0);
  for (const url of images) {
    const hash = createHash("sha256").update(readFileSync(join(root, "public", url.pathname))).digest("hex");
    assert.equal(url.searchParams.get("v"), hash.slice(0, 10), `${url.pathname}: run scripts/post_shots.py stamp`);
  }
});

test("length: within the gallery's range once no placeholder is left, never over it", () => {
  const count = words(body);
  assert.ok(count <= WORDS[1], `${count} words, over ${WORDS[1]}`);
  if (placeholders === 0) assert.ok(count >= WORDS[0], `${count} words, under ${WORDS[0]}`);
});

// D48: one issue may be public; a trace never is, and an /issues/ address asks the judge for a login.
test("Sentry links: only the public page of the one shared issue, as recorded in SHOTS.md", () => {
  const links = [...new Set(post.match(/https:\/\/[a-z0-9.-]*sentry\.io[^\s)]*/g) ?? [])];
  assert.equal(links.length, 1, links.join(" "));
  assert.match(links[0], /\/share\/issue\/[0-9a-f]{32}\/$/);
  assert.ok(shots.includes(`\`${links[0]}\``), "not the link SHOTS.md records");
});

// The canary grows by a day at a time: its count in the prose is the total eval/canary.py wrote.
test("the canary's count is the generated total", () => {
  const [, days, right] = measurements.match(/^Days: (\d+)\. Right answers: (\d+ of \d+)\.$/m);
  const names = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
  const canary = body.split("\n").find((line) => line.startsWith("**A daily canary.**"));
  assert.ok(canary.includes(`${names[days] ?? days} days`) && canary.includes(right), `the measurements say ${days} days, ${right}`);
  const releases = new Set(measurements.match(/^\| \d{4}-\d\d-\d\d \| masuk-waktu@[\d.]+ \|/gm).map((row) => row.split("|")[2].trim())).size;
  assert.ok(canary.includes(`${names[releases] ?? releases} releases`), `the measurements name ${releases} releases`);
  const [, since] = measurements.match(/^Since JAKIM's weekly timetable failed.*: (\d+ of \d+)\.$/m);
  const stopped = body.split("\n").find((line) => line.startsWith("My canary had stopped too"));
  assert.ok(stopped.includes(`Since the fix: ${since}.`), `the measurements say ${since} since the fix`);
});

// D65: the sentence quotes a button that feedback.json can hide, and must keep saying whose records they are.
test("the feedback sentence quotes the button as it is, only while it is on, and says the records are our own tests", () => {
  const { enabled } = JSON.parse(read("agent", "config", "feedback.json"));
  const label = read("messages", "en.json").match(/"wrong": "(The time is [^"]+)"/)[1];
  const sentence = body.split("\n").find((line) => line.includes("User Feedback"));
  assert.equal(Boolean(sentence), enabled, "feedback.json and the write-up disagree on whether there are buttons");
  if (sentence) assert.ok(sentence.includes(`"${label}"`) && sentence.includes("are my own tests"), sentence);
});

test("the wording the project promised about JAKIM is there", () => {
  assert.match(post, /JAKIM's public e-Solat data/);
  assert.match(post, /not an official JAKIM service and is not endorsed by JAKIM/);
});

test("word count skips code, images, embeds and link targets", () => {
  assert.equal(words("Two words\n```\nnot these\n```\n![alt](x.png) {% youtube abc %} [link](https://a.b/c)"), 3);
});
