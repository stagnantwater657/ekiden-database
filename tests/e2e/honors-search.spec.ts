import { expect, test } from "@playwright/test";

const id = "athlete-07c3d6a7-328d-5e2b-bfef-0eba05216424";
const card = `a[href="/athletes/${id}"]`;

test("name variants share an archive, advanced search, comparison and live suggestions", async ({ page }) => {
  for (const query of ["西泽侑真", "西澤　侑真", "西沢侑真"]) {
    await page.goto("/athletes?q=" + encodeURIComponent(query));
    await expect(page.locator("main").getByRole("status")).toHaveText("找到 1 份档案");
    await expect(page.locator("main").locator(card)).toContainText("西澤 侑真");
  }
  await page.goto("/results?q=西泽侑真");
  await expect(page.locator("tr[data-result-id]")).toHaveCount(8);
  await expect(page.locator('[data-result-id="hk23-result-02-10"]').locator(card)).toBeVisible();
  await page.goto("/compare/athletes?pick=left&q=西泽侑真");
  await expect(page.getByRole("dialog").locator(`a[href*="${id}"]`)).toContainText("西澤侑真順天堂大");

  await page.setViewportSize({width: 390, height: 844});
  await page.goto("/");
  await page.getByRole("button", { name: "搜索大学或选手" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("searchbox").fill("西泽侑真");
  await expect(dialog.locator(card)).toContainText("西澤 侑真");
  await dialog.getByRole("searchbox").fill("鸟井健太");
  await expect(dialog.locator(card)).toHaveCount(0);
  await expect(dialog.locator('a[href="/athletes/athlete-aj26-03-8"]')).toHaveCount(1);
  await dialog.getByRole("searchbox").fill("西沢侑真");
  await dialog.locator(card).click();
  await expect(page).toHaveURL("/athletes/" + id);
});

test("an unavailable suggestions endpoint does not block full directory searches", async ({page}) => {
  await page.route("**/api/athlete-suggestions?*", route => route.fulfill({ status: 503 }));
  await page.goto("/");
  await page.getByRole("button", {name: "搜索大学或选手"}).click();
  const dialog = page.getByRole("dialog");
  const request = page.waitForResponse(r => r.url().includes("/api/athlete-suggestions?"));
  await dialog.getByRole("searchbox").fill("西泽侑真");
  await request;
  await dialog.getByRole("button", {name: "全库检索"}).click();
  await expect(page.locator("main").locator(card)).toBeVisible();
});

test("both joint leaders show both honors on the matchup, record holders and section guide", async ({page}) => {
  await page.setViewportSize({width: 360, height: 800});
  await page.goto("/compare/athletes?left=athlete-aj26-05-2&right=athlete-aj24-08-6");
  const meeting = page.getByText("2026 · 2区", {exact: true}).locator("xpath=../..");
  await expect(meeting.locator(".result-badge--award")).toHaveCount(2);
  await expect(meeting.locator(".result-badge--record")).toHaveCount(2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.goto("/compare/sections/all-japan/2");
  await expect(page.locator(".leg-holder .result-badge")).toHaveText(["区間賞","区間新","区間賞","区間新"]);
  await page.goto("/races/all-japan");
  for (const name of ["増子 陽太","楠岡 由浩"]) {
    await expect(page.locator("td").filter({hasText: name}).locator(".result-badge")).toHaveText(["区間賞","区間新"]);
  }
});

test("non-winning records are visible outside winner and top-three columns", async ({page}) => {
  await page.goto("/editions/hakone-2001?section=10");
  const overview = page.getByRole("region", {name:"本区间成绩概览"});
  await expect(overview.locator("p").filter({hasText:"鈴木 陽介"}).locator(".result-badge")).toHaveText("区間新");
  await expect(overview.locator("p").filter({hasText:"真名子 圭"}).locator(".result-badge")).toHaveText(["区間賞","区間新"]);
  await page.goto("/compare/sections/izumo/3");
  const other = page.locator(".leg-history article").first().locator(".leg-other-honors");
  await expect(other).toContainText("三宅");
  await expect(other.locator(".result-badge--tie")).toBeVisible();
  await expect(other.locator(".result-badge--award")).toHaveCount(0);
});
