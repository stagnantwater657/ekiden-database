import { expect, test } from "@playwright/test";

test("鈴木芽吹 defaults to post-graduation results and keeps each race's actual team", async ({ page }) => {
  await page.goto("/athletes/athlete-aj23-01-7");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/鈴木\s*芽吹/);
  const section = page.getByRole("region", { name: "赛事经历" });
  const corporate = section.getByRole("button", { name: /^实业团\s*13$/ });
  const university = section.getByRole("button", { name: /^大学\s*\d+$/ });
  await expect(corporate).toHaveAttribute("aria-pressed", "true");
  await expect(university).toHaveAttribute("aria-pressed", "false");

  const table = section.getByRole("table", { name: "实业团时期比赛成绩" });
  const rows = table.locator("tbody tr");
  await expect(rows).toHaveCount(13);
  await expect(table.getByRole("columnheader", { name: "参赛单位" })).toBeVisible();
  await expect(table).not.toContainText("有效完赛");
  const toyota = rows.filter({ hasText: "2025-11-22" });
  await expect(toyota).toContainText("27:05.92");
  await expect(toyota).toContainText("トヨタ自動車");
  const japan = rows.filter({ hasText: "2025-05-27" });
  await expect(japan).toContainText("28:43.84");
  await expect(japan).toContainText("日本代表");

  const dates = rows.locator("td:first-child");
  const ascending = (await dates.allTextContents()).sort();
  await expect(dates).toHaveText([...ascending].reverse());
  const event = section.getByLabel("比赛项目");
  const order = section.getByLabel("日期排序");
  await event.selectOption("10000m");
  await expect(rows).toHaveCount(8);
  const tens = (await dates.allTextContents()).sort();
  await order.selectOption("asc");
  await expect(dates).toHaveText(tens);

  await university.click();
  await expect(university).toHaveAttribute("aria-pressed", "true");
  await expect(table).toHaveCount(0);
  const [count] = await university.locator("span").allTextContents();
  await expect(section.locator("tbody tr")).toHaveCount(Number(count));
  if (Number(count)) {
    await expect(event).toHaveValue("");
    await expect(section.getByRole("table", { name: "普通比赛成绩" })).toBeVisible();
  } else {
    await expect(section.getByText("暂无大学时期赛事记录。")).toBeVisible();
  }

  await page.setViewportSize({ width: 360, height: 800 });
  await corporate.click();
  await expect(event).toHaveValue("");
  await expect(order).toHaveValue("asc");
  await expect(dates).toHaveText(ascending);
  await toyota.getByText("来源详情").click();
  await expect(toyota.getByRole("link", { name: "官方原始成绩" })).toHaveAttribute("href", /^https?:/);
  await expect(toyota.getByText(/^原文定位\s+\S/)).toBeVisible();
  await expect(toyota).not.toContainText("JSON定位");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(await table.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
});

test("other alumni can compare seasons and see separate heats while students keep one table", async ({ page }) => {
  await page.goto("/athletes/athlete-aj24-08-2");
  const section = page.getByRole("region", { name: "赛事经历" });
  await expect(section.locator("tbody tr").filter({ hasText: "2026-04-18" })).toHaveCount(2);
  await expect(section.getByRole("table")).toContainText("大阪ガス");
  const pb = page.getByRole("region", { name: "个人 PB" });
  await pb.getByRole("button", { name: "历年最佳" }).click();
  await pb.getByRole("button", { name: "赛季", exact: true }).click();
  await expect(pb.getByRole("button", { name: "赛季", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.goto("/athletes/athlete-aj26-03-1");
  await expect(section.getByRole("heading", { name: "赛事经历" })).toBeVisible();
  await expect(section.getByRole("group", { name: "参赛阶段" })).toHaveCount(0);
  await expect(section.getByRole("table", { name: "普通比赛成绩" })).toBeVisible();
});
