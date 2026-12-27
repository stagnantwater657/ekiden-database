import { test, expect } from "@playwright/test";

const school = "/universities/aoyama-gakuin";
const boardUrl = (event: string, year: number, spec: string) =>
  `${school}?event=${event}&season=${year}&spec=${spec}#university-season-bests`;

test("school SB filters persist through reload and back, with personal pages and original sources", async ({ page }) => {
  await page.goto(school);
  const board = page.getByRole("region", { name: "大学赛季最佳" });
  const runner = board.locator("tbody tr").filter({ hasText: "榅山 一颯" });
  await expect(runner).toContainText("13:57.30");
  await expect(runner).not.toContainText("13:47.73");
  await expect(board.getByRole("link", { name: "本榜链接" })).toHaveAttribute("href", boardUrl("5000m", 2026, "unknown"));
  await board.getByRole("link", { name: "2025/26" }).click();
  await expect(page).toHaveURL(boardUrl("5000m", 2025, "unknown"));
  await page.reload();
  await expect(board.getByRole("link", { name: "2025/26" })).toHaveAttribute("aria-current", "page");
  await expect(runner).toContainText("13:49.89");
  await board.getByRole("link", { name: "10000m" }).click();
  await expect(page).toHaveURL(boardUrl("10000m", 2025, "unknown"));
  await page.goBack();
  await expect(runner).toContainText("13:49.89");
  await board.getByRole("link", { name: "2026/27" }).click();
  await expect(runner).toContainText("13:57.30");
  await runner.locator("summary").click();
  await expect(runner).toContainText("2026-09-26");
  await expect(runner).toContainText("絆記録挑戦会");
  await expect(runner.getByRole("link", { name: /成绩来源/ })).toHaveAttribute("href", /^https?:\/\//);
  await runner.getByRole("link", { name: "榅山 一颯" }).click();
  await expect(page).toHaveURL("/athletes/athlete-aj26-03-1");
});

test("mobile venue changes keep the original list available and fit narrow screens", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto(boardUrl("5000m", 2026, "unknown"));
  const board = page.getByRole("region", { name: "大学赛季最佳" });
  await board.getByRole("link", { name: "室外" }).click();
  await expect(page).toHaveURL(boardUrl("5000m", 2026, "outdoor"));
  const row = board.locator("tbody tr").filter({ hasText: "坂本 康太" });
  await expect(row).toContainText("14:16.96");
  await row.locator("summary").click();
  await expect(row.getByRole("link", { name: /成绩来源/ })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("navigation", { name: "大学档案导航" }).getByRole("link", { name: "普通比赛参赛选手" }).click();
  await expect(page).toHaveURL(/#ordinary-finishers$/);
  const list = page.getByRole("region", { name: "普通比赛参赛选手" });
  await expect(list.getByRole("link", { name: "榅山 一颯" })).toHaveAttribute("href", "/athletes/athlete-aj26-03-1");
  await expect(list).toContainText("次完赛");
});

test("stale or incompatible school links do not show a different result as a match", async ({ page }) => {
  await page.goto(boardUrl("5000m", 2026, "road"));
  const board = page.getByRole("region", { name: "大学赛季最佳" });
  await expect(board.getByRole("table")).toHaveCount(0);
  await board.getByRole("link", { name: "查看最新榜单" }).click();
  await expect(board.getByRole("table")).toBeVisible();
});
