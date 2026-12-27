import { expect, test, type Page } from "@playwright/test";

async function checkMobileWidth(page: Page) {
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
}

test("search links to a team and the archive has its official kit and lineup", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "搜索大学或选手" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("searchbox").fill("早稲田大学");
  await dialog.getByRole("link", { name: /早稲田大.*大学对比/ }).click();
  await expect(page.locator(".duel-side.left .duel-name")).toContainText("早稲田大");
  await page.locator("#rosters").getByRole("link", { name: /早稲田大/ }).click();
  await expect(page.locator(".archive-kit svg")).toBeVisible();
  await checkMobileWidth(page);
  await page.locator(".archive-actions").getByRole("link", { name: /模拟布阵/ }).click();
  await expect(page.getByRole("combobox", { name: "选择大学" })).toHaveValue("早稲田大");
});

test("historical university names use the same kit keys as current entries", async ({ page }) => {
  await page.goto("/compare/athletes?left=athlete-iz23-09-1&right=athlete-hk25-17-1");
  await expect(page.getByRole("button", { name: "法政大队服参考" })).toBeVisible();
  await expect(page.getByRole("button", { name: "専修大队服参考" })).toBeVisible();
  await expect(page.locator(".duel-side .duel-kit")).toHaveCount(2);
});

test("an unavailable comparison never substitutes a different athlete", async ({ page }) => {
  await page.goto("/compare/athletes?left=unknown-card");
  await expect(page.getByRole("link", { name: "重新选人" })).toBeVisible();
  await expect(page.locator(".duel-side")).toHaveCount(0);
});

test("university comparison shows the correct kit and saves a followed school", async ({ page }) => {
  await page.goto("/compare");
  await expect(page.locator(".duel-value")).toHaveText(["28:02.00", "28:09.86"]);
  await checkMobileWidth(page);
  await page.getByRole("button", { name: "中央大队服参考" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading")).toHaveText("中央大");
  await expect(dialog.locator("svg.uniform-detail")).toBeVisible();
  await expect(dialog.getByRole("link")).toHaveAttribute("href", "https://www.hakone-ekiden.jp/_assets/2025/img_univ_16.jpg");
  await dialog.getByRole("button", { name: "关闭" }).click();

  await page.getByRole("button", { name: "关注中央大", exact: true }).click();
  await expect(page.getByRole("button", { name: "取消关注中央大" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("link", { name: "我的关注", exact: true }).click();
  const school = page.getByRole("link", { name: "中央大", exact: true });
  await expect(school).toBeVisible();
  await page.reload();
  await expect(school).toHaveAttribute("href", "/universities/chuo");
  await checkMobileWidth(page);
});

test("grade filtering affects both rosters and a swapped lineup survives reload", async ({ page }) => {
  await page.goto("/compare");
  const chuo = page.locator("#rosters section").filter({ hasText: "中央大" });
  await chuo.getByRole("button", { name: /^1年/ }).click();
  await expect(page.locator("#rosters .squad-row small")).toHaveText(["1年", "1年", "1年"]);
  await chuo.getByRole("link", { name: "模拟布阵" }).click();
  await expect(page.getByRole("combobox", { name: "选择大学" })).toHaveValue("中央大");
  await page.getByRole("button", { name: "按万米补空位" }).click();
  const slots = page.locator(".lineup-slot b");
  await expect(slots).toHaveCount(10);
  await page.getByRole("button", { name: "1区 岡田開成", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: /藤田大智.*调自 2区/ }).click();
  await expect(slots.first()).toContainText("藤田大智");
  await expect(slots.nth(1)).toContainText("岡田開成");
  const saved = await slots.allTextContents();
  await page.reload();
  await expect(slots).toHaveText(saved);
  await checkMobileWidth(page);
});

test("switching Hakone sections updates the route, course and leaderboard", async ({ page }) => {
  await page.goto("/compare/sections");
  const tabs = page.getByRole("navigation", { name: "箱根区间选择" });
  await expect(tabs.getByRole("link", { name: /^5区/ })).toHaveAttribute("aria-current", "page");
  await tabs.getByRole("link", { name: /^2区/ }).click();
  await expect(page).toHaveURL(/\/compare\/sections\?section=2$/);
  await expect(page.getByRole("heading", { name: "鹤见 → 户塚" })).toBeVisible();
  const rows = page.locator(".record-columns tbody tr");
  await expect(rows).toHaveCount(103);
  await expect(rows.first()).toContainText("1:05:09");
  await checkMobileWidth(page);
});

test("athlete comparison separates 2026 season bests from same-leg meetings", async ({ page }) => {
  await page.goto("/compare/athletes");
  const events = page.getByRole("navigation", { name: "对比项目" });
  await expect(events.getByRole("link", { name: "5000 米" })).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".duel-caption")).toHaveText(["2026 赛季最佳", "2026 赛季最佳"]);
  await expect(page.locator(".duel-value")).toHaveText(["13:28.47", "13:28.45"]);
  await expect(page.locator(".duel-delta strong")).toHaveText("0.02 秒");
  const meetings = page.locator("section").filter({ hasText: "驿传同区交手" });
  await expect(meetings.getByText("4 次", { exact: true })).toBeVisible();
  await expect(meetings.getByText(/^\d{4} · \d+区$/)).toHaveCount(4);
  await checkMobileWidth(page);
});
