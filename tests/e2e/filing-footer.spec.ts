import { test, expect } from "@playwright/test";

const routes = [
  "/", "/races", "/races/hakone", "/editions/hakone-2026",
  "/athletes", "/athletes/athlete-aj24-05-2", "/universities",
  "/universities/aoyama-gakuin", "/teams/team-japan-selection",
  "/results", "/missing-filing-test-page",
];

test("one filing footer across all page families, including not found", async ({ page }) => {
  for (const route of routes) {
    const response = await page.goto(route);
    expect(response?.status()).toBe(route === "/missing-filing-test-page" ? 404 : 200);
    const footer = page.getByRole("contentinfo");
    await expect(footer).toHaveCount(1);
    await expect(footer).toContainText("备案网站名称：跑步笔记");
    const filing = footer.getByRole("link", { name: "浙ICP备2026106618号-1", exact: true });
    await expect(filing).toHaveCount(1);
    await expect(filing).toHaveAttribute("href", "https://beian.miit.gov.cn/");
    await expect(filing).toHaveAttribute("target", "_blank");
    await expect(filing).toHaveAttribute("rel", "noopener noreferrer");
    await expect(footer).not.toContainText(/公网安备|公安备案/);
    await expect(page).toHaveTitle("Ekiden Database | 日本大学驿传数据库");
    await expect(page.locator('meta[name="description"]')).toHaveAttribute(
      "content", "记录赛道上的每一段接力。日本大学驿传赛事、大学与选手数据。",
    );
  }
});

for (const width of [1280, 390, 320]) {
  test(`filing is centered, visible and does not replace branding at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await expect(page.getByRole("link", { name: "Ekiden Database 首页", exact: true })).toContainText("EKIDEN DATABASE");
    await expect(page.locator(".wordmark-icon")).toHaveText("駅");
    await expect(page.locator("h1")).toHaveText("每一程，都有迹可循。");
    await expect(page.locator(".site-nav")).toBeVisible();
    const footer = page.getByRole("contentinfo");
    const link = footer.getByRole("link", { name: "浙ICP备2026106618号-1", exact: true });
    await link.scrollIntoViewIfNeeded();
    await expect(link).toBeVisible();
    const bounds = await link.boundingBox();
    expect(bounds).not.toBeNull();
    expect(Math.abs(bounds!.x + bounds!.width / 2 - width / 2)).toBeLessThan(2);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await link.focus();
    await expect(link).toBeFocused();
    await page.screenshot({ path: testInfo.outputPath(`footer-${width}.png`), fullPage: true });
    await testInfo.attach(`footer-${width}`, { path: testInfo.outputPath(`footer-${width}.png`), contentType: "image/png" });
  });
}
