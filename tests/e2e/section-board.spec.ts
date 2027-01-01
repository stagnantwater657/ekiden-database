import { expect, test } from "@playwright/test";

test("Hakone leg 9 keeps the award and record separate across the board, guide and race", async ({ page }) => {
  await page.goto("/results?race=hakone&section=9");
  const leaders = page.locator("#leaders");
  const shinoto = leaders.locator('[data-result-id="hakone-2008-team-chuo-gakuin-9"]');
  const fujikawa = leaders.locator('[data-result-id="hakone-2015-team-aoyama-gakuin-9"]');
  await expect(shinoto).toContainText("篠藤 淳");
  await expect(shinoto).toHaveAttribute("data-place", "7");
  await expect(shinoto.locator(".result-badge")).toHaveText(["区間賞", "区間新"]);
  await expect(fujikawa).toContainText("藤川 拓也");
  await expect(fujikawa.locator(".result-badge")).toHaveText(["区間賞"]);
  await page.setViewportSize({ width: 360, height: 800 });
  await expect(shinoto.locator(".result-badge--award")).toBeVisible();
  await expect(shinoto.locator(".result-badge--record")).toBeVisible();
  expect(await leaders.evaluate(e => e.scrollWidth <= e.clientWidth)).toBe(true);
  await shinoto.locator('a[href^="/editions/"]').click();
  await expect(page).toHaveURL(/hakone-2008\?section=9/);
  await expect(page.locator('tr[data-result-id="hakone-2008-team-chuo-gakuin-9"] .result-badge'))
    .toHaveText(["区間賞", "区間新"]);
  await page.locator(".source-reference summary").click();
  await expect(page.locator('.source-reference a[href="https://www.hakone-ekiden.jp/record/sections.php"]')).toBeVisible();
  await page.goto("/compare/sections/9?group=3");
  const runner = page.locator(".leg-contender").filter({ hasText: "篠藤 淳" });
  await expect(runner.locator(".leg-time .result-badge")).toHaveText(["区間賞", "区間新"]);
  const guideRow = page.locator('#hundred [data-result-id="hakone-2008-team-chuo-gakuin-9"]');
  await expect(guideRow.locator(".result-badge")).toHaveText(["区間賞", "区間新"]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("an inaugural Hakone result opens the right athlete and both historical starts", async ({ page }) => {
  await page.goto("/results?race=hakone&year=1920&section=1");
  await expect(page.getByRole("status")).toHaveText("共 4 条成绩");
  await expect(page.locator("tr[data-result-id]").filter({ hasText: "山下 馬之介" })
    .locator(".result-badge--award")).toHaveText("区間賞");
  const winner = page.locator('a[href="/athletes/athlete-history-hk-156"]').first();
  await expect(winner).toContainText("山下");
  await winner.click();
  await expect(page.locator(".athlete-facts a[href^='/universities/']")).toHaveText("東京高等師範学校");
  await expect(page.locator("main")).toContainText("1:25:00");
  await expect(page.locator("main")).toContainText("1921");
  await page.locator('a[href^="/editions/hakone-1920"]').first().click();
  await expect(page.locator("h1")).toContainText("1920 箱根駅伝第 1 届");
  await expect(page.locator("main")).not.toContainText("null km");
});

test("an edition link exposes its year, which can be changed without a stale edition filter", async ({ page }) => {
  await page.goto("/results?edition=hakone-2026&section=1");
  await expect(page.locator('[name="race"]')).toHaveValue("hakone");
  const year = page.getByRole("combobox", { name: "年份", exact: true });
  await expect(year).toHaveValue("2026");
  for (const [value, size] of [["2024", 23], ["2025", 21]] as const) {
    await year.selectOption(value);
    await page.getByRole("button", { name: "应用筛选" }).click();
    await expect(page).not.toHaveURL(/edition=/);
    await expect(page.locator("tr[data-result-id]")).toHaveCount(size);
    await expect(page.locator("tr[data-result-id]").first()).toHaveAttribute(
      "data-result-id", new RegExp("^hk" + value.slice(-2) + "-"),
    );
  }
  await page.locator("select[name=season]").selectOption("2025");
  await page.getByRole("button", { name: "应用筛选" }).click();
  await expect(page.getByText(/2025 年箱根驿传属于 2024–25 赛季/)).toBeVisible();
  await page.getByRole("link", { name: "按 2025 年查询" }).click();
  await expect(page).not.toHaveURL(/season=/);
  await expect(page.getByRole("status")).toHaveText("共 21 条成绩");
});

test("jump to an off-page edition and look up a confirmed historical spelling", async ({ page }) => {
  await page.goto("/results?race=hakone");
  const jumps = page.getByRole("navigation", { name: "直达届次" });
  await jumps.getByRole("link", { name: "2024" }).click();
  await expect(page.getByRole("status")).toHaveText("共 230 条成绩");
  await page.getByRole("textbox", { name: "选手姓名" }).fill("入浜輝大");
  await page.getByRole("button", { name: "应用筛选" }).click();
  await expect(page.locator('a[href="/athletes/athlete-aj24-11-4"]')).toBeVisible();
  await page.goto("/athletes?q=入浜輝大");
  await expect(page.locator('a[href="/athletes/athlete-aj24-11-4"]')).toBeVisible();
});

test("race plus section shows a top 100 with historical grades, independent places and ties", async ({ page }) => {
  await page.goto("/results");
  await page.locator("select[name=race]").selectOption("hakone");
  await page.locator("select[name=section]").selectOption("2");
  await page.getByRole("button", { name: "应用筛选" }).click();
  const board = page.locator("#leaders");
  const rows = board.locator("tr[data-place]");
  await expect(board).toContainText("1983–2026");
  await expect(board).toContainText("队伍中退不影响入榜");
  await expect(board.locator('[data-result-id="hakone-2008-team-tokai-2"]')).toHaveAttribute("data-place", "86");
  await expect(rows).toHaveCount(103);
  await expect(board.locator('[data-place="99"]')).toHaveCount(5);
  await expect(board.locator("thead th")).toHaveText(["榜位", "选手名", "年级", "大学", "届次", "成绩", "区间排名"]);
  const first = rows.first();
  await expect(first.locator("th")).toContainText("キムタイ");
  await expect(first.locator("td").nth(1)).toHaveText("4年");
  await expect(first.locator("td").nth(2)).toContainText("城西大");
  await expect(first.locator("td").nth(3)).toContainText("第102回");
  await expect(first.locator("td").nth(4)).toHaveText("1:05:09");
  await expect(first.locator("td").last()).toContainText("1位");
  await page.getByRole("link", { name: "按成绩", exact: true }).click();
  await expect(rows).toHaveCount(101);
  await page.reload();
  await expect(board.locator('[data-place="100"]')).toHaveCount(2);
  await expect(rows.last().locator("td").last()).toContainText("12位");
  await page.getByRole("link", { name: "区间视图", exact: true }).click();
  await expect(board).toHaveCount(0);
  await expect(page.getByRole("status")).toHaveText("共 1557 条成绩");
  await page.getByRole("link", { name: "区间历代 100 杰", exact: true }).click();
  await expect(rows).toHaveCount(103);
  await page.locator("select[name=year]").selectOption("2025");
  await page.getByRole("button", { name: "应用筛选" }).click();
  await expect(board).toHaveCount(0);
  await expect(page.getByRole("status")).toHaveText("共 21 条成绩");
});

test("legacy paginated queries stay in the original view when returning to page one", async ({ page }) => {
  await page.goto("/results?race=hakone&section=2&page=2");
  await page.getByRole("link", { name: "上一页" }).click();
  await expect(page).toHaveURL(/page=1/);
  await expect(page.locator("#leaders")).toHaveCount(0);
  await expect(page.getByRole("status")).toHaveText("共 1557 条成绩");
  await expect(page.locator("tr[data-result-id]")).toHaveCount(25);
});

test("ranking deep links work on narrow screens, with gaps in the archive left visible", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/races/izumo");
  await page.getByRole("link", { name: "6区历代 100 杰", exact: true }).click();
  const board = page.locator("#leaders");
  await expect(board).toContainText("2001–2013、2015–2019、2021–2026");
  await expect(board.locator("tr[data-place]").first()).toBeVisible();
  expect(await board.evaluate(e => e.scrollWidth <= e.clientWidth)).toBe(true);
  await board.locator('a[href^="/editions/"]').first().click();
  await expect(page).toHaveURL(/izumo-\d+\?section=6/);
  await page.getByRole("link", { name: "本区历代 100 杰" }).click();
  await expect(board).toBeVisible();
});
