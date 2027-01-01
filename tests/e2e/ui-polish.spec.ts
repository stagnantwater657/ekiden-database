import { test, expect } from "@playwright/test";

test("scoreboard header sorting survives refresh and section navigation, with signed movement and nulls last", async ({ page }) => {
  await page.goto("/editions/all-japan-2024?section=2");
  const table = page.getByRole("region", { name:"区间成绩表", exact:true });
  const rank = table.getByRole("columnheader", { name:/区间顺位/ });
  const cumulative = table.getByRole("columnheader", { name:/累计用时/ });
  const movement = table.getByRole("columnheader", { name:/顺位变化/ });
  const rowIds = () => table.locator("tbody tr").evaluateAll((rows) => rows.map((r) => r.getAttribute("data-result-id")));
  await expect(rank).toHaveAttribute("aria-sort", "ascending");
  await expect(table.getByRole("columnheader", {name:"综合顺位",exact:true})).toBeVisible();
  await expect(table.getByRole("columnheader", {name:"累计综合顺位",exact:true})).toHaveCount(0);
  await rank.getByRole("link").click();
  await expect(rank).toHaveAttribute("aria-sort", "descending");
  const ranks = (await table.locator("tbody tr td:first-child").allTextContents()).map(Number);
  expect(ranks).toEqual([...ranks].sort((a,b) => b-a));
  await movement.getByRole("link").click();
  await expect(movement).toHaveAttribute("aria-sort", "ascending");
  const signed = await table.locator("tbody tr td:nth-child(6) span").evaluateAll((spans) => spans.map((s) => {
    const label = s.getAttribute("aria-label")!;
    if (label === "无可比较顺位") return null;
    if (label === "顺位不变") return 0;
    return Number(label.match(/\d+/)![0]) * (label.startsWith("下降") ? -1 : 1);
  }));
  const values = signed.filter((n) => n !== null);
  expect(values.some((n) => n < 0)).toBe(true);
  expect(values.some((n) => n > 0)).toBe(true);
  expect(signed).toEqual([...[...values].sort((a,b) => a-b), ...Array(signed.length-values.length).fill(null)]);
  expect(signed.slice(-2)).toEqual([null,null]);
  const ascending = await rowIds();
  await movement.getByRole("link").focus();
  await page.keyboard.press("Enter");
  await expect(movement).toHaveAttribute("aria-sort", "descending");
  const descending = await rowIds();
  expect(descending).not.toEqual(ascending);
  await expect(table.locator("tbody tr").last()).toContainText("参考成绩");
  await page.reload();
  expect(await rowIds()).toEqual(descending);
  await page.goBack();
  await expect(movement).toHaveAttribute("aria-sort", "ascending");
  expect(await rowIds()).toEqual(ascending);
  await page.goForward();
  await expect(movement).toHaveAttribute("aria-sort", "descending");
  await page.getByRole("navigation",{name:"区间导航"}).getByRole("link",{name:"3区",exact:true}).click();
  await expect(page).toHaveURL(/section=3&sort=movement&direction=desc/);
  await expect(movement).toHaveAttribute("aria-sort", "descending");
  await cumulative.getByRole("link").click();
  await expect(cumulative).toHaveAttribute("aria-sort", "ascending");
  const times = (await table.locator("tbody tr td:nth-child(7)").allTextContents()).map((t) => t.split(":").reduce((total,n) => total*60+Number(n),0));
  expect(times).toEqual([...times].sort((a,b) => a-b));
  await cumulative.getByRole("link").click();
  await expect(cumulative).toHaveAttribute("aria-sort", "descending");
  await page.getByRole("navigation",{name:"区间导航"}).getByRole("link",{name:"最终综合",exact:true}).click();
  await expect(page.getByRole("region",{name:"正式综合成绩表",exact:true})).toBeVisible();
  await page.getByRole("navigation",{name:"区间导航"}).getByRole("link",{name:"3区",exact:true}).click();
  await expect(cumulative).toHaveAttribute("aria-sort", "descending");
});

test("overview keeps explicit co-awards, non-winning record badges and the pre-race record", async ({page}) => {
  await page.goto("/editions/all-japan-2026?section=2");
  const overview = page.getByRole("region",{name:"本区间成绩概览"});
  const awards = overview.locator("div").filter({has:page.getByRole("heading",{name:"区间赏",exact:true})});
  await expect(awards.locator(".result-badge--award")).toHaveCount(2);
  for (const name of ["増子 陽太", "楠岡 由浩"]) await expect(awards.getByRole("link",{name,exact:true})).toBeVisible();
  await expect(awards.locator('a[href="/universities/waseda"]')).toHaveText("早稲田大");
  await expect(awards.locator('a[href="/universities/teikyo"]')).toHaveText("帝京大");
  await expect(awards).toContainText("30:51");
  const record = overview.locator("div").filter({has:page.getByRole("heading",{name:"区间纪录",exact:true})});
  await expect(record).toContainText("31:01");
  await expect(record).toContainText("共同纪录保持者");
  await expect(record).not.toContainText("30:51");
  await expect(page.locator('tr[data-result-id="aj26-result-01-2"] .result-badge--record')).toHaveText("区間新");
  await page.goto("/editions/izumo-2023?section=5");
  // Use the revised section rank without inferring a retroactive ceremony.
  await expect(awards.locator(".result-badge--award")).toHaveCount(1);
  await expect(awards.getByRole("link",{name:"安原 太陽",exact:true})).toBeVisible();
  await expect(awards).toContainText("17:51");
  await expect(awards).not.toContainText("創価大");
});

for (const width of [1280, 740, 390]) {
  test(`homepage gutters and number-first statistics, archive details at ${width}px`, async ({page}) => {
    await page.setViewportSize({width,height:900});
    await page.goto("/");
    const panel = page.getByRole("region", { name: "数据库收录范围" });
    await expect(panel.locator("dt")).toHaveText(["位选手", "条驿传记录", "条场地成绩"]);
    const numbersFirst = await panel.locator("dl > div").evaluateAll(items =>
      items.map(item => item.querySelector("dd")!.getBoundingClientRect().bottom <=
        item.querySelector("dt")!.getBoundingClientRect().top));
    expect(numbersFirst).toEqual([true, true, true]);
    const hero = await page.locator(".hakone-hero").boundingBox();
    const stats = await panel.boundingBox();
    expect(stats!.y + stats!.height).toBeLessThanOrEqual(hero!.y);
    expect(stats!.x).toBe(hero!.x);
    expect(stats!.width).toBe(hero!.width);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.goto("/editions/all-japan-2024?section=2");
    await expect(page.getByRole("region",{name:"本区间成绩概览"})).toBeVisible();
    await page.getByRole("columnheader",{name:/顺位变化/}).getByRole("link").click();
    await expect(page.getByRole("columnheader",{name:/顺位变化/})).toHaveAttribute("aria-sort","ascending");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.goto("/universities/aoyama-gakuin");
    await expect(page.getByRole("columnheader",{name:"综合顺位",exact:true})).toBeVisible();
    await expect(page.getByRole("columnheader",{name:"总成绩",exact:true})).toBeVisible();
  });
}

test("Hakone dashboard preserves roster scope, accolades and separate entry bands", async ({page}) => {
  await page.goto("/");
  const track = page.locator("#ek-track-stars a").first();
  for (const text of ["飯田翔大", "3年", "4组1位", "6区 区间4位", "全日本大学驿传"]) {
    await expect(track).toContainText(text);
  }
  await expect(page.locator("#ek-relay-stars a").first().locator(".result-badge--award")).toHaveCount(2);
  await expect(page.locator("#ek-relay-stars a").first().locator(".result-badge--record")).toHaveCount(2);
  await expect(page.locator(".hk-ranking li").first()).toContainText("13:32.57");
  const sports = page.getByRole("group", {name: "参赛校对比项目"});
  await sports.getByRole("button", {name:"万米"}).click();
  await expect(page.locator(".hk-ranking li").first()).toContainText("28:02.00");
  const chart = page.locator(".hk-chart");
  await expect(chart.locator(".donut")).toContainText("320");
  await chart.getByRole("combobox").selectOption({label:"全部 21 队"});
  await expect(chart.locator(".donut")).toContainText("336");
  const counts = chart.getByRole("button", {name:/28 分台/});
  await expect(counts).toBeDisabled();
  await expect(counts).toContainText("148");
  await chart.locator(".donut").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.locator("li")).toHaveCount(336);
  await expect(dialog.locator("li a")).toHaveCount(335);
  await expect(dialog.getByLabel("报名成绩区间")).not.toContainText("28 分台");
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await sports.getByRole("button", {name:"半马"}).click();
  await expect(page.locator(".hk-individual .subhour")).toContainText("59:49");
  await page.locator(".hk-individual .hk-more").click();
  await expect(page.locator(".hk-individual li:not(.subhour)")).toHaveCount(19);
  await expect(page.locator(".hk-ranking li").first()).toContainText("1:01:03.8");
});
