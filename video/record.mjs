// Pictures for the demo film, taken from the running site by a real browser: the home page after its recorded v1 demo,
// the stage after Play, and /try on a phone-sized screen, asked live and filmed in real time. Nothing is drawn.
//   node video/record.mjs <base-url> <out-dir> [stills|phone]
// Writes home.png and stage.png, the clip video/mentah/try-phone.mp4 (not committed: it is a raw take) and
// record.json (what was asked, the answers and trace ids shown, and when each moment happens in the clip).
// Needs ffmpeg for the clip. A site behind HTTP basic auth: set E2E_USER and E2E_PASS, as for the e2e suite.
import { chromium } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const [base = "http://127.0.0.1:3000", out = "video/assets", only = ""] = process.argv.slice(2);
const here = fileURLToPath(new URL(".", import.meta.url));
const en = JSON.parse(readFileSync(join(here, "..", "messages", "en.json"), "utf8"));
const { stills, phone } = JSON.parse(readFileSync(join(here, "clips.json"), "utf8"));
const auth = process.env.E2E_USER ? { httpCredentials: { username: process.env.E2E_USER, password: process.env.E2E_PASS ?? "" } } : {};
mkdirSync(out, { recursive: true });

const file = join(out, "record.json");
const record = { base, ...(existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : {}) };
async function takeStills() {
  const browser = await chromium.launch({ args: ["--hide-scrollbars"] });
  const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: stills.scale, colorScheme: "light", ...auth });
  const home = await context.newPage();
  const stage = await context.newPage();
  await Promise.all([
    (async () => {
      await home.goto(base + "/", { waitUntil: "networkidle" });
      await home.waitForTimeout(stills.home.settle_ms);
      await home.screenshot({ path: join(out, "home.png") });
    })(),
    (async () => {
      await stage.goto(base + "/stage", { waitUntil: "networkidle" });
      await stage.getByRole("button", { name: en.stage.play, exact: true }).click();
      await stage.waitForTimeout(stills.stage.settle_ms);
      await stage.screenshot({ path: join(out, "stage.png"), fullPage: true });
    })(),
  ]);
  record.stills = { at: new Date().toISOString() };
  await browser.close();
}

/** Films the page through the browser's own screencast: every frame it paints, with the moment it was painted. */
async function film(page) {
  const cdp = await page.context().newCDPSession(page);
  const frames = [];
  cdp.on("Page.screencastFrame", ({ data, metadata, sessionId }) => {
    frames.push({ at: metadata.timestamp * 1000, data });
    cdp.send("Page.screencastFrameAck", { sessionId }).catch(() => {});
  });
  const { width, height } = phone.viewport;
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 95, maxWidth: width * phone.scale, maxHeight: height * phone.scale });
  return async (path) => {
    const end = Date.now();
    await cdp.send("Page.stopScreencast");
    const dir = mkdtempSync(join(tmpdir(), "try-phone-"));
    try {
      const list = frames.map((f, i) => {
        writeFileSync(join(dir, `${i}.jpg`), Buffer.from(f.data, "base64"));
        return `file '${i}.jpg'\nduration ${((frames[i + 1]?.at ?? end) - f.at) / 1000}`;
      });
      writeFileSync(join(dir, "list.txt"), [...list, `file '${frames.length - 1}.jpg'`].join("\n"));
      mkdirSync(join(path, ".."), { recursive: true });
      execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-i", join(dir, "list.txt"), "-vf", `fps=${phone.fps},format=yuv420p`,
        "-c:v", "libx264", "-crf", "14", "-g", String(phone.fps / 2), "-threads", "2", "-movflags", "+faststart", path]);
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
    return frames[0].at;
  };
}

async function takePhone() {
  // The screencast ignores an emulated scale, so the browser itself runs at the clip's scale.
  const browser = await chromium.launch({ args: ["--hide-scrollbars", `--force-device-scale-factor=${phone.scale}`] });
  const context = await browser.newContext({ viewport: phone.viewport, deviceScaleFactor: phone.scale, isMobile: true, hasTouch: true, colorScheme: "light", ...auth });
  const page = await context.newPage();
  await page.goto(base + "/try", { waitUntil: "networkidle" });
  const turns = page.getByTestId("turn");
  const box = page.getByLabel(en.try.label);
  const scroll = async (target, block) => {
    await target.evaluate((el, at) => el.scrollIntoView({ behavior: "smooth", block: at }), block);
    await page.waitForTimeout(phone.scroll_ms);
  };
  await box.fill(phone.questions[0]);
  const stop = await film(page);
  await page.waitForTimeout(phone.lead_ms);
  const asked = [];
  for (const [i, question] of phone.questions.entries()) {
    if (i) {
      await page.waitForTimeout(phone.hold_ms);
      await scroll(box, "center");
      await box.focus();
      await box.pressSequentially(question, { delay: phone.key_ms });
    }
    const sent = Date.now();
    await page.getByRole("button", { name: en.try.ask, exact: true }).tap();
    const turn = turns.nth(i);
    await turn.and(page.locator("[data-state]:not([data-state=pending])")).waitFor({ timeout: phone.answer_ms });
    asked.push({ question, sent, shown: Date.now() });
    await scroll(turn, "start");
  }
  await page.waitForTimeout(phone.tail_ms);
  const start = await stop(join(here, "mentah", "try-phone.mp4"));
  const text = async (turn, id) => (await turn.getByTestId(id).textContent().catch(() => null))?.trim() ?? null;
  record.phone = { at: new Date(start).toISOString(), turns: [] };
  for (const [i, a] of asked.entries()) {
    const turn = turns.nth(i);
    record.phone.turns.push({
      question: a.question,
      asked_s: Number(((a.sent - start) / 1000).toFixed(2)),
      answered_s: Number(((a.shown - start) / 1000).toFixed(2)),
      state: await turn.getAttribute("data-state"),
      answer: await text(turn, "answer"),
      zone: await turn.getByTestId("answer-card").getAttribute("data-zone").catch(() => null),
      traceId: await text(turn, "trace-id"),
    });
  }
  await browser.close();
}

if (only !== "phone") await takeStills();
if (only !== "stills") await takePhone();
writeFileSync(file, JSON.stringify(record, null, 1) + "\n");
console.log(JSON.stringify(record.phone, null, 1));
