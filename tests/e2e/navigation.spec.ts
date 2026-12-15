import { test, expect, type Page } from "@playwright/test";

async function expectNoQueryDetails(page: Page) {
  await expect(
    page.getByRole("complementary", { name: /查询上下文|数据范围与来源/ }),
  ).toHaveCount(0);
}

async function expectFiltersOnly(page: Page) {
  await expect(page.getByRole("button", { name: "应用筛选" })).toBeVisible();
  await expect(page.getByRole("table")).toHaveCount(0);
  await expect(page.getByRole("status")).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "成绩分页" })).toHaveCount(0);
  await expectNoQueryDetails(page);
}

test("advanced search waits for submission even after switching views", async ({ page }) => {
  await page.goto("/results");
  await expectFiltersOnly(page);
  const university = page.getByRole("link", { name: "大学视图", exact: true });
  await university.click();
  await expect(university).toHaveAttribute("aria-current", "page");
  await expectFiltersOnly(page);

  await page.getByRole("button", { name: "应用筛选" }).click();
  const rows = page.locator("tr[data-result-id]");
  await expect(rows.first()).toBeVisible();
  await expectNoQueryDetails(page);
  await page.getByRole("link", { name: "下一页", exact: true }).click();
  await expect(page).toHaveURL(/page=2/);
  await page.reload();
  await expect(rows.first()).toBeVisible();
  await page.getByRole("link", { name: "重置筛选" }).click();
  await expect(page).toHaveURL("/results");
  await expectFiltersOnly(page);
});

test("team pages retain their results and source links", async ({ page }) => {
  await page.goto("/teams/team-japan-selection");
  await expect(page.locator("tr[data-result-id]").first()).toBeVisible();
  const source = page.getByRole("complementary", { name: "数据范围与来源" });
  await expect(source.getByRole("link").first()).toBeVisible();
});

test("home → race archive → edition → athlete → university → advanced results", async ({
  page,
}) => {
  await page.goto("/");
  await page.locator('a[href="/races/all-japan"]').first().click();
  await page.locator('a[href="/editions/all-japan-2024"]').first().click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("2024");
  await expect(
    page
      .getByRole("navigation", { name: "区间导航" })
      .getByRole("link", { name: "1区", exact: true }),
  ).toHaveAttribute("aria-current", "page");
  await page.getByRole("link", { name: "嘉数 純平", exact: true }).click();
  await expect(page).toHaveURL(/athletes\/athlete-aj24-01-1/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("嘉数 純平");
  await expect(page.getByRole("button", { name: "应用筛选" })).toHaveCount(0);
  await page
    .getByRole("link", { name: "國學院大", exact: true })
    .first()
    .click();
  await expect(page).toHaveURL(/universities\/kokugakuin/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("國學院大");
  await expect(page.getByRole("button", { name: "应用筛选" })).toHaveCount(0);
  await page
    .locator('a[href^="/results?"][href*="university=kokugakuin"]')
    .first()
    .click();
  await page
    .getByRole("combobox", { name: "赛事", exact: true })
    .selectOption("all-japan");
  await page
    .getByRole("combobox", { name: "年份", exact: true })
    .selectOption("2024");
  await page.getByRole("button", { name: "应用筛选" }).click();
  await expect(page.getByRole("status")).toHaveText("共 8 条成绩");
  await page.getByRole("link", { name: "6区 · 12.8 km" }).first().click();
  await expect(page).toHaveURL(/section=6/);
  await expect(page.getByRole("status")).toHaveText("共 27 条成绩");
  await page.locator('a[href="/editions/all-japan-2024"]').first().click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("56");
});
test("GET filters, sort, pagination, reload, sharing and back/forward", async ({
  page,
}) => {
  await page.goto("/results?race=all-japan&year=2024");
  await page
    .getByRole("combobox", { name: "每页", exact: true })
    .selectOption("10");
  await page.getByRole("button", { name: "应用筛选" }).click();
  await page.getByRole("link", { name: "下一页", exact: true }).click();
  await expect(page).toHaveURL(/page=2/);
  await expect(page.locator("tr[data-result-id]")).toHaveCount(10);
  await page.reload();
  await expect(
    page.getByRole("navigation", { name: "成绩分页" }),
  ).toContainText("第 2 / 22 页");
  await page
    .getByRole("columnheader", { name: /成绩/ })
    .getByRole("link")
    .click();
  await expect(page).toHaveURL(/sort=time/);
  await expect(
    page.getByRole("columnheader", { name: /成绩/ }),
  ).toHaveAttribute("aria-sort", "ascending");
  await page.goBack();
  await expect(page).toHaveURL(/page=2/);
  await page.goForward();
  await expect(page).toHaveURL(/sort=time/);
  const shared = page.url();
  await page.goto("/");
  await page.goto(shared);
  await expect(
    page.getByRole("combobox", { name: "排序", exact: true }),
  ).toHaveValue("time");
  await page
    .getByRole("combobox", { name: "大学", exact: true })
    .selectOption("kokugakuin");
  await page
    .getByRole("combobox", { name: "区间", exact: true })
    .selectOption("6");
  await page.getByRole("button", { name: "应用筛选" }).click();
  await expect(page.getByRole("status")).toHaveText("共 1 条成绩");
  await expect(page.locator("tbody")).toContainText("山本 歩夢");
});
test("empty filters, invalid IDs and mobile table", async ({ page }) => {
  await page.goto("/results?q=不存在的选手");
  await expect(
    page.getByText("筛选无结果，请调整条件或重置筛选。"),
  ).toBeVisible();
  await expectNoQueryDetails(page);
  await page.getByRole("link", { name: "重置筛选" }).click();
  await expect(page).toHaveURL("/results");
  await expectFiltersOnly(page);
  await page.goto("/athletes/unknown");
  await expect(page.getByRole("heading", { name: "暂无此档案" })).toBeVisible();
  await page.getByRole("link", { name: "返回区间成绩查询" }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("button", { name: "应用筛选" })).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});

test("five columns, time warning and edition link survive the simplified results layout", async ({
  page,
}) => {
  await page.goto(
    "/results?race=all-japan&year=2024&pageSize=10&page=2&sort=time&direction=desc",
  );
  await expect(
    page.getByText("正在跨区间按用时排序：不同区间距离不可直接比较。"),
  ).toBeVisible();
  await expect(page.locator("thead th")).toHaveText([
    "区间 ↕",
    "区间顺位 ↕",
    "大学名称 ↕",
    "选手 ↕",
    "成绩 ↓",
  ]);
  await expect(page.locator("table")).not.toContainText("官方 ↗");
  await expectNoQueryDetails(page);
  await expect(page.locator('a[href="/editions/all-japan-2024"]')).toBeVisible();
  await page.getByRole("link", { name: "大学视图", exact: true }).click();
  await expect(page).toHaveURL(/view=university/);
  await expect(page).toHaveURL(/sort=default/);
  await expect(page).toHaveURL(/page=1/);
  const rows = page.locator("tr[data-result-id]");
  await expect(rows.first()).toContainText("國學院大");
  await expect(rows.first()).toContainText("综合 1");
  await expect(rows.nth(7)).toContainText("8区");
  await expect(rows.nth(8)).toContainText("駒澤大");
  await page.reload();
  await expect(
    page.getByRole("link", { name: "大学视图", exact: true }),
  ).toHaveAttribute("aria-current", "page");
  await page.getByRole("link", { name: "下一页", exact: true }).click();
  await expect(page).toHaveURL(/page=2/);
  await expect(
    page.getByRole("navigation", { name: "成绩分页" }),
  ).toContainText("第 2 / 22 页");
  await page.getByRole("link", { name: "区间视图", exact: true }).click();
  await expect(page).toHaveURL(/page=1/);
  await expect(rows.first()).toContainText("平島 龍斗");
  await expect(rows.first().locator("td").nth(1)).toHaveText("1");
  await page.goBack();
  await expect(page).toHaveURL(/view=university/);
  await expect(page).toHaveURL(/page=2/);
  await page.goForward();
  await expect(page).toHaveURL(/view=section/);
  await expectNoQueryDetails(page);
});

test("manual ordering and filtering reset page while retaining view and entity scope", async ({
  page,
}) => {
  await page.goto(
    "/results?university=kokugakuin&race=all-japan&year=2024&view=university&page=9",
  );
  await page
    .getByRole("columnheader", { name: /成绩/ })
    .getByRole("link")
    .click();
  await expect(page).toHaveURL(/page=1/);
  await expect(page).toHaveURL(/view=university/);
  await expect(page.getByRole("status")).toHaveText("共 8 条成绩");
  await page
    .getByRole("combobox", { name: "区间", exact: true })
    .selectOption("6");
  await page.getByRole("button", { name: "应用筛选" }).click();
  await expect(page).toHaveURL(/view=university/);
  expect(new URL(page.url()).searchParams.get("page")).toBeNull();
  await expect(page.getByRole("status")).toHaveText("共 1 条成绩");
  await expect(
    page.getByRole("combobox", { name: "区间", exact: true }),
  ).toHaveValue("6");
  await expect(
    page.getByRole("combobox", { name: "大学", exact: true }),
  ).toHaveValue("kokugakuin");
});

test("university header clearly sorts names; official standing is a separate control", async ({
  page,
}) => {
  await page.goto(
    "/results?race=all-japan&year=2024&view=university&pageSize=10&page=2",
  );
  await page
    .getByRole("columnheader", { name: /大学名称/ })
    .getByRole("link")
    .click();
  await expect(page).toHaveURL(/sort=university/);
  await expect(page).toHaveURL(/page=1/);
  await expect(
    page.getByRole("combobox", { name: "排序", exact: true }),
  ).toHaveValue("university");
  await expect(
    page.getByRole("columnheader", { name: /大学名称/ }),
  ).toHaveAttribute("aria-sort", "ascending");
  await page
    .getByRole("combobox", { name: "排序", exact: true })
    .selectOption("finalRank");
  await page.getByRole("button", { name: "应用筛选" }).click();
  await expect(page).toHaveURL(/sort=finalRank/);
  await expect(
    page.getByRole("combobox", { name: /方向/ }),
  ).toHaveValue("asc");
  await expect(
    page.getByRole("columnheader", { name: /大学名称/ }),
  ).toHaveAttribute("aria-sort", "none");
  await expect(page.locator("tr[data-result-id]").first()).toContainText(
    "國學院大",
  );
  await page.reload();
  await expect(
    page.getByRole("combobox", { name: "排序", exact: true }),
  ).toHaveValue("finalRank");
  await page.getByRole("link", { name: "大学视图", exact: true }).click();
  await expect(page).toHaveURL(/sort=default/);
  await expect(page.locator("tr[data-result-id]").first()).toContainText(
    "综合 1",
  );
});
