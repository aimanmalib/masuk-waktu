import { expect, test } from "@playwright/test";
import { config, demo, en, fill, ms, ownVisitor, probe, stage, watch } from "./helpers";

// The path a judge takes in their first two minutes. If this file is green on both engines, the entry can be judged.
const frameLabel = fill(en.hero.frameLabel, { count: probe.spans.length, answer: probe.answer.time, place: probe.place, truth: probe.truth.time });

test("first screen: one sentence names the problem, one primary action, the recorded run in a frame", async ({ page }) => {
  const log = watch(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(en.hero.title);
  const primary = page.locator("main").getByRole("link", { name: en.hero.primary });
  await expect(primary).toBeVisible();
  const box = await primary.boundingBox();
  expect(box!.y + box!.height, "primary action sits on the first screen").toBeLessThanOrEqual(page.viewportSize()!.height);
  const product = page.getByRole("img", { name: frameLabel });
  await expect(product).toBeVisible();
  expect((await product.boundingBox())!.y, "product starts on the first screen").toBeLessThan(page.viewportSize()!.height);
  await expect(page.getByText(fill(en.hero.how))).toBeVisible();
  const notice = page.getByTestId("notice");
  await expect(notice).toContainText(fill(en.notice.text));
  for (const [key, label] of [["slides", en.notice.slides], ["video", en.notice.video], ["repo", en.notice.source]] as const) {
    await expect(notice.getByRole("link", { name: label })).toHaveCount(config[key] ? 1 : 0);
  }
  // the replay ends on the conflict: every span finished, the stamp says how early the answer was
  await expect(page.locator("main [data-outcome=wrong] [data-stamp]:visible").first()).toBeVisible();
  await expect(page.locator("main [data-step][data-state=done]:visible")).toHaveCount(probe.spans.length);
  // privacy and the no-ruling disclaimer are on the page from day one
  await expect(page.getByText(en.about.privacy)).toBeVisible();
  await expect(page.getByText(fill(en.about.disclaimer))).toBeVisible();
  // example chips open the live agent with the question asked; About names the model family and the honest limits
  for (const q of demo.examples) {
    const chip = page.getByTestId("home-examples").locator(`li[lang=${q.lang}]`).getByRole("link", { name: en.examples[q.id] });
    await expect(chip).toHaveAttribute("href", `/try?question=${encodeURIComponent(en.examples[q.id])}`);
  }
  // the whole golden set per version, from the same pooled rows /stage prints, links on to the replay
  const versions = page.getByTestId("home-versions");
  const recordedRows = stage.table.filter((row: { pending?: boolean }) => !row.pending);
  await expect(versions.locator("ol > li")).toHaveCount(recordedRows.length);
  for (const row of recordedRows) await expect(versions.getByText(fill(en.home.versionsRight, { right: row.right, answers: row.answers }))).toBeVisible();
  const { v2, v3 } = stage.noAnswer;
  await expect(versions.getByTestId("no-answer")).toHaveText(fill(en.home.versionsNoAnswer, { asked: v2.asked, v2: v2.gaveTime, v3: v3.gaveTime, errors: v3.errors }));
  await expect(versions.getByRole("link", { name: en.home.versionsStage })).toHaveAttribute("href", "/stage");
  await expect(page.getByTestId("llama")).toHaveText(en.about.llama);
  await expect(page.getByTestId("limits").locator("li").first()).toHaveText(en.about.limits[demo.limits[0]]);
  log.expectClean();
});

test("a home example chip asks the live agent", async ({ page }) => {
  const log = watch(page);
  await ownVisitor(page);
  await page.goto("/");
  await page.getByTestId("home-examples").getByRole("link").first().click();
  await expect(page).toHaveURL(/\/try/);
  await expect(page.getByTestId("answer-card")).toBeVisible();
  log.expectClean();
});

test("judge path: home, try, stage", async ({ page }) => {
  const log = watch(page);
  await ownVisitor(page);
  await page.goto("/");
  await page.locator("main").getByRole("link", { name: en.hero.primary }).click();
  await expect(page).toHaveURL(/\/try$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(en.try.title);
  // the live agent answers the first example (a stub agent serves the recorded fixture in tests)
  for (const q of demo.examples) await expect(page.locator(`li[lang=${q.lang}]`).getByRole("button", { name: en.examples[q.id] })).toBeVisible();
  await page.getByRole("button", { name: en.examples[demo.examples[0].id] }).click();
  await expect(page.getByTestId("answer-card")).toBeVisible();

  await page.getByTestId("try-stage").click();
  await expect(page).toHaveURL(/\/stage$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(en.stage.title);
  await expect(page.getByTestId("stage-label")).toHaveText(en.stage.label);
  log.expectClean();
});

test("stage: recorded runs walked by hand then played, with real span numbers; unrecorded versions say so", async ({ page }) => {
  const log = watch(page);
  await page.goto("/stage");
  const c = stage.cases[0];
  const recorded = c.runs.filter((r: { pending?: boolean }) => !r.pending);
  const caption = page.getByTestId("caption");
  await expect(caption).toHaveText(en.stage.captionIdle);
  await expect(page.getByTestId("stage-question")).toContainText(c.question);

  await page.getByRole("button", { name: en.stage.next }).click();
  const first = recorded[0];
  await expect(page.locator(`[data-version=${first.version}] [data-step="0"][data-state=active]`)).toBeVisible();
  await expect(caption).toHaveText(en.stage.captionRunning);
  // the first step shows the tokens Sentry recorded for that model call
  if (first.steps[0].tokensIn !== null) {
    await expect(page.locator(`[data-version=${first.version}] [data-step="0"] [data-meta]`)).toContainText(String(first.steps[0].tokensIn));
  }

  await page.getByRole("button", { name: en.stage.play }).click();
  for (const run of recorded) {
    const col = page.locator(`[data-version=${run.version}]`);
    await expect(col.locator("[data-phase=done]")).toBeVisible();
    await expect(col.locator("[data-step][data-state=done]")).toHaveCount(run.steps.length);
    await expect(col.locator(`[data-outcome=${run.correct ? "right" : "wrong"}] [data-stamp]`)).toBeVisible();
    await expect(col.getByTestId("trace-id")).toHaveText(run.traceId);
  }
  const wrong = recorded.filter((r: { correct: boolean }) => !r.correct).length;
  await expect(caption).toHaveText(fill(en.stage.captionDone, { wrong, count: recorded.length }));

  for (const run of c.runs.filter((r: { pending?: boolean }) => r.pending)) {
    await expect(page.locator(`section[data-version=${run.version}]`)).toContainText(en.stage.pending);
  }
  // the table has one row per version; a version still running says so
  for (const row of stage.table) {
    const tr = page.getByTestId("stage-table").locator(`tr[data-version=${row.version}]`);
    await expect(tr).toContainText(row.pending ? en.stage.table.pending : `${row.right}/${row.answers}`);
  }
  await page.getByRole("button", { name: en.stage.again }).click();
  await expect(caption).toHaveText(en.stage.captionIdle);

  // the other language's question replays its own recorded run
  await page.getByText(en.stage.lang[stage.cases[1].lang], { exact: true }).click();
  await expect(page.getByTestId("stage-question")).toContainText(stage.cases[1].question);
  log.expectClean();
});

test("stage: every card names the day its version was asked, in Malaysia's time and the page's language", async ({ page }) => {
  await page.goto("/stage");
  const c = stage.cases[0];
  const recorded = c.runs.filter((r: { pending?: boolean }) => !r.pending);
  // Malaysia is UTC+8 all year, so the day is worked out here without the page's own formatter
  const day = (askedAt: string) => new Date(Date.parse(askedAt) + 8 * 3600_000).getUTCDate();
  const card = (version: string) => page.locator(`[data-version=${version}] [data-outcome]`).getByTestId("stage-asked");
  const december = { en: "Dec", ms: "Dis" };
  const check = async (words: typeof en, month: string) => {
    for (const run of recorded) await expect(card(run.version)).toHaveText(fill(words.stage.asked, { date: `${day(run.askedAt)} ${month}` }));
  };
  await check(en, december.en);
  expect(await card("v1").textContent()).not.toBe(await card("v3").textContent());
  await page.getByRole("button", { name: "BM", exact: true }).click();
  await check(ms, december.ms);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("stage: Langkawi in both languages, an answer in words and a time that was made up", async ({ page }) => {
  const log = watch(page);
  await page.goto("/stage");
  const place = "Langkawi";
  const pair = stage.cases.filter((c: { place: string }) => c.place === place);
  expect(pair.map((c: { lang: string }) => c.lang).sort()).toEqual(["en", "ms"]);
  await page.getByText(place, { exact: true }).click();
  for (const c of pair) {
    await page.getByText(en.stage.lang[c.lang], { exact: true }).click();
    // changing the language keeps the place
    await expect(page.getByTestId("stage-question")).toContainText(c.question);
    await page.getByRole("button", { name: en.stage.play }).click();
    const [v1] = c.runs;
    const col = page.locator("section[data-version=v1]");
    await expect(col.locator("[data-outcome=wrong] [data-stamp]")).toHaveText(v1.madeUp ? en.stage.madeUp : en.stage.noTime);
    await expect(col).toContainText(fill(en.stage.reply, { reply: "NO_RECORD!" }));
    await expect(col).toContainText(fill(en.stage.noSuchZone, { zone: v1.zone }));
    if (v1.answerTime) await expect(col.locator("[data-outcome]")).toContainText(v1.answerTime);
    else await expect(col.getByTestId("stage-words")).toContainText(v1.answer);
    await expect(col.getByTestId("trace-id")).toHaveText(v1.traceId);
    const right = c.runs.filter((r: { correct?: boolean }) => r.correct).length;
    await expect(page.getByTestId("caption")).toHaveText(fill(en.stage.captionDoneEmpty, { right, count: c.runs.length }));
  }
  log.expectClean();
});

test("language: the toggle switches every screen and the choice survives a reload", async ({ page }) => {
  const log = watch(page);
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.getByRole("button", { name: "BM", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(ms.hero.title);
  await expect(page.locator("html")).toHaveAttribute("lang", "ms");
  await page.goto("/stage");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(ms.stage.title);
  await expect(page.getByTestId("stage-label")).toHaveText(ms.stage.label);
  await page.goto("/try");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(ms.try.title);
  await page.getByRole("button", { name: "EN", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(en.try.title);
  log.expectClean();
});

test("reduced motion: the hero shows the end state without playing", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.locator("main [data-autoplay=off] [data-outcome=wrong]:visible").first()).toBeVisible();
});

test("full motion: the hero plays the run (autoplay is on)", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("main [data-autoplay=on]:visible").first()).toBeVisible();
  await expect(page.locator("main [data-autoplay=off]")).toHaveCount(0);
});
