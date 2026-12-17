import { expect, test } from "@playwright/test";
import { config, demo, en, fill, ms, ownVisitor, watch } from "./helpers";

// The path a judge takes in their first two minutes. If this file is green on both engines, the entry can be judged.
const probe = demo.probe;
const frameLabel = fill(en.hero.frameLabel, { answer: probe.answer.time, place: probe.place, truth: probe.truth.time });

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

test("stage: one recorded run, walked by hand then played, the other versions say they are not recorded", async ({ page }) => {
  const log = watch(page);
  await page.goto("/stage");
  const caption = page.getByTestId("caption");
  await expect(caption).toHaveText(en.stage.captionIdle);

  await page.getByRole("button", { name: en.stage.next }).click();
  await expect(page.locator(`[data-version=v1] [data-step=${probe.spans[0].id}][data-state=active]`)).toBeVisible();
  await expect(caption).toHaveText(fill(en.stage.captionRunning, { step: 1, total: probe.spans.length }));

  await page.getByRole("button", { name: en.stage.play }).click();
  await expect(page.locator("[data-version=v1] [data-phase=done]")).toBeVisible();
  await expect(page.locator("[data-version=v1] [data-state=done]")).toHaveCount(probe.spans.length);
  await expect(page.locator("[data-version=v1] [data-outcome=wrong] [data-stamp]")).toBeVisible();
  await expect(caption).toHaveText(en.stage.captionDone);

  for (const v of demo.versions.filter((x: { state: string }) => x.state === "pending")) {
    await expect(page.locator(`[data-version=${v.id}]`)).toContainText(en.stage.pending);
  }
  await page.getByRole("button", { name: en.stage.again }).click();
  await expect(caption).toHaveText(en.stage.captionIdle);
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
