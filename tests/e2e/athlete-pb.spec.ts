import { test, expect } from "@playwright/test";

const firstBatch = [
  "athlete-aj25-02-7", // 佐藤 圭汰
  "athlete-aj24-03-4", // 黒田 朝日
  "athlete-aj24-02-3", // 伊藤 蒼唯
  "athlete-aj24-05-2", // 山口 智規
  "athlete-aj24-12-1", // 溜池 一太
];

const events = ["1500m", "3000m", "5000m", "10000m", "半马", "全马"];

test("ordinary-only athletes open their own results and show real seasons", async ({ page }) => {
  await page.goto("/athletes/athlete-55b0b113-d0fa-5dfd-b329-2f1c9fe237ee");
  const header = page.locator(".athlete-hero");
  await expect(header.getByRole("link", { name: /驿传检索/ })).toHaveCount(0);
  await expect(header.locator("dd")).toHaveText(["46", "6", "2021—2026"]);
  await header.getByRole("link", { name: /赛事经历/ }).click();
  await expect(page).toHaveURL(/#ordinary-results$/);
  await expect(page.getByRole("table", { name: "实业团时期比赛成绩" }).locator("tbody tr")).toHaveCount(4);
  await page.getByRole("button", { name: /大学\s*42/ }).click();
  await expect(page.getByRole("table", { name: "普通比赛成绩" }).locator("tbody tr")).toHaveCount(42);
  await expect(header.locator("dd").first()).toHaveText("46");
});

test("an alumni result opens the original meet sheet and the relay link keeps the athlete filter", async ({ page }) => {
  await page.goto("/athletes/athlete-aj23-15-2");
  await expect(page.getByRole("link", { name: /驿传检索/ })).toHaveAttribute("href", /athlete=athlete-aj23-15-2/);
  const pb = page.getByRole("region", { name: "个人 PB" });
  await pb.getByRole("button", { name: /3000m 本站最佳 7:57.25/ }).click();
  await expect(pb.getByRole("link", { name: /7:57.25 · 成绩来源/ })).toHaveAttribute("href", /\.pdf#page=7$/);
  await expect(pb.getByText("p.7 M-3000m 決勝 6058 1位")).toBeVisible();
});

test("selected athletes have six PB slots and retain their race history", async ({ page }) => {
  for (const id of firstBatch) {
    await page.goto(`/athletes/${id}`);
    const section = page.getByRole("region", { name: "个人 PB" });
    await expect(section.locator("dt")).toHaveText(events);
    await expect(section.locator("dd").filter({ has: page.locator(".pb-time") })).toHaveCount(6);
    await expect(page.getByRole("heading", { name: /三大驿传战绩/ })).toBeVisible();
    await expect(section).not.toContainText(/不使用驿传区间用时推算|尚未收录|暂无正式成绩/);
  }
});

test("PB rows stack vertically below the profile on desktop and mobile", async ({ page }) => {
  await page.goto("/athletes/athlete-aj24-03-4");
  const pb = page.getByRole("region", { name: "个人 PB" });
  await expect(page.locator("main h2")).toHaveText([/基本档案/, /个人 PB/, /三大驿传战绩/, /赛事经历/]);
  await expect(pb.locator("dt")).toHaveText(events);
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 844 });
    const boxes = await page.locator('#athlete-facts, #athlete-pb, section[aria-labelledby="athlete-pb"] dt, #athlete-history')
      .evaluateAll(elements => elements.map(e => {
        const {top, bottom} = e.getBoundingClientRect();
        return {top, bottom};
      }));
    expect(boxes).toHaveLength(events.length + 3);
    for (let i = 1; i < boxes.length; i++) {
      expect(boxes[i].top).toBeGreaterThanOrEqual(boxes[i - 1].bottom);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
});

test("榅山 一颯 has one school link and separate evidence for an official PB and an ordinary result", async ({ page }) => {
  await page.goto("/athletes/athlete-aj26-03-1");
  const facts = page.getByRole("region", { name: "基本档案" });
  const value = (field: string) => facts.getByText(field, { exact: true }).locator("..").locator("dd");
  await expect(value("日文姓名")).toHaveText("榅山 一颯");
  await expect(value("年级")).toHaveText("2年");
  await expect(value("大学").getByRole("link")).toHaveAttribute("href", "/universities/aoyama-gakuin");
  await expect(value("实业团")).toHaveText("—");
  await expect(facts).not.toContainText(/姓名假名|名册观测年级|当前所属大学|普通比赛所属大学|大学经历|普通比赛所属取自成绩单/);
  await expect(page.getByRole("heading", { name: /官方大学名册身份|大学公开成绩|数据库已知最佳/ })).toHaveCount(0);
  const pb = page.getByRole("region", { name: "个人 PB" });
  await expect(pb.locator(".pb-time")).toHaveText(["3:47.96", "—", "13:47.73", "28:06.23", "1:01:23", "—"]);
  await expect(pb.locator("summary")).toHaveText(Array(4).fill(/官方声明 PB/));
  const ten = pb.getByText("10000m", { exact: true }).locator("..");
  await ten.locator("summary").click();
  await expect(ten.getByRole("link")).toHaveAttribute("href", "https://aogaku-tf.com/member-364baada-911e-8125-8083-fc35e565cfdf.html");
  await expect(pb).not.toContainText(/已核实 PB|数据库已知最佳/);
  const results = page.getByRole("region", { name: "赛事经历" });
  await expect(results).toContainText("28:06.23");
  await expect(results).not.toContainText(/比赛当日所属|室内外未确认/);
});

test("published first-batch PBs render mark, date, meet and source link", async ({ page }) => {
  await page.goto("/athletes/athlete-aj24-05-2");
  const section = page.getByRole("region", { name: "个人 PB" });
  const five = section.getByText("5000m", { exact: true }).locator("..");
  await expect(five.locator(".pb-time")).toHaveText("13:16.38");
  await expect(five.locator("summary")).toContainText("已核实 PB");
  await expect(five.locator("a")).toBeHidden();
  await five.locator("summary").click();
  await expect(five.getByText("比赛日期 2026-04-11")).toBeVisible();
  await expect(five.getByText(/^赛事 .*金栗記念/)).toBeVisible();
  await expect(five.locator('a[href="https://www.rikujyokyogi.co.jp/archives/204717"]')).toBeVisible();
  await page.goto("/athletes/athlete-aj24-12-1");
  const half = page.getByRole("region", { name: "个人 PB" });
  await expect(half).toContainText("1:00:13");
  await expect(half).toContainText("東京レガシーハーフ");
  await page.goto("/athletes/athlete-aj25-02-7");
  await expect(page.getByRole("region", { name: "个人 PB" })).toContainText("27:28.50");
});

test("PB cells separate a confirmed absence from an unfound record, and indoor marks get a tag", async ({ page }) => {
  await page.goto("/athletes/athlete-aj25-02-7");
  const section = page.getByRole("region", { name: "个人 PB" });
  const five = section.getByText("5000m", { exact: true }).locator("..");
  // The entry form repeats the known indoor 13:09.45 without a surface flag.
  await expect(five.locator("summary")).toHaveCount(1);
  await expect(section.locator("summary").filter({ hasText: "7:42.56" })).toContainText("室内");
  const indoor = five.locator("summary").filter({ hasText: "13:09.45" });
  await expect(indoor.getByText("室内", { exact: true })).toBeVisible();
  await expect(indoor).toContainText("已核实 PB");
  const half = section.getByText("半马", { exact: true }).locator("..").locator(".pb-time");
  await expect(half).toHaveText("—");
  await expect(half).toHaveAttribute("aria-label", /暂无正式成绩/);
  await page.goto("/athletes/athlete-fa3c48b1-0c9d-5d3b-9118-36e1ef8c433a");
  const empty = page.getByRole("region", { name: "个人 PB" });
  const emptyFive = empty.getByText("5000m", { exact: true }).locator("..").locator(".pb-time");
  await expect(emptyFive).toHaveText("—");
  await expect(emptyFive).toHaveAttribute("aria-label", /尚未收录/);
});

test("batch-2 round 1 renders sourced marks on desktop and mobile", async ({ page }) => {
  await page.goto("/athletes/athlete-aj24-01-5");
  const nonaka = page.getByRole("region", { name: "个人 PB" });
  await expect(nonaka).toContainText("13:28.47");
  await expect(nonaka).toContainText("27:36.64");
  await expect(nonaka).toContainText("1:00:51");
  await expect(nonaka).toContainText("2026-05-04");
  await page.goto("/athletes/athlete-aj24-06-4");
  const saito = page.getByRole("region", { name: "个人 PB" });
  await expect(saito).toContainText("13:33.32");
  await expect(saito).toContainText("27:45.12");
  await expect(saito).toContainText("1:03:18");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("斎藤 将也");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/athletes/athlete-aj24-01-5");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("round-2 athletes render sourced marks and the missing state where unverified", async ({ page }) => {
  await page.goto("/athletes/athlete-aj24-08-6");
  const kusuoka = page.getByRole("region", { name: "个人 PB" });
  await expect(kusuoka).toContainText("13:26.92");
  const ten = kusuoka.getByText("10000m", { exact: true }).locator("..");
  await expect(ten.locator("summary")).toContainText("27:30.33");
  await expect(ten.locator("summary")).toContainText("官方声明 PB");
  await ten.locator("summary").click();
  await expect(ten).toContainText("此前核实 27:52.09");
  await expect(ten).toContainText("比赛日期 2026-11-21");
  await expect(kusuoka).toContainText("1:01:43");
  await page.goto("/athletes/athlete-aj24-01-2");
  const aoki = page.getByRole("region", { name: "个人 PB" });
  await expect(aoki).toContainText("13:25.62");
  await expect(aoki).toContainText("28:02.00");
  await expect(aoki).toContainText("1:00:45");
  await page.goto("/athletes/athlete-fa3c48b1-0c9d-5d3b-9118-36e1ef8c433a");
  const empty = page.getByRole("region", { name: "个人 PB" });
  const emptyFive = empty.getByText("5000m", { exact: true }).locator("..").locator(".pb-time");
  await expect(emptyFive).toHaveText("—");
  await expect(emptyFive).toHaveAttribute("aria-label", /尚未收录/);
});

test("annual results retain ties and sources and group January into the previous season", async ({ page }) => {
  await page.goto("/athletes/athlete-93c5c669-11fc-4ba0-91a3-45bf43452ca0");
  const pb = page.getByRole("region", { name: "个人 PB" });
  await pb.getByRole("button", { name: "历年最佳" }).click();
  await pb.getByRole("button", { name: "半马", exact: true }).click();
  const tied = pb.getByRole("button", { name: /2026 年最佳 1:05:44/ });
  await expect(tied).toContainText("2 次并列");
  await tied.click();
  await expect(pb.getByRole("link", { name: /成绩来源/ })).toHaveCount(2);
  await expect(pb).toContainText("2026-02-01");
  await expect(pb).toContainText("2026-10-17");
  await pb.getByRole("button", { name: "大学赛季" }).click();
  await expect(pb.getByRole("button", { name: /2025 赛季最佳 1:04:09/ })).toContainText("2025-11-16");
  await expect(pb.getByRole("button", { name: /2026 赛季最佳 1:05:44/ })).toContainText("2026-10-17");
  await pb.getByRole("button", { name: "返回总览" }).click();
  await expect(pb.locator("dt")).toHaveText(events);
});

test("published PB and archive marks stay distinct on a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/athletes/athlete-aj26-03-1");
  const panel = page.getByRole("region", { name: "个人 PB" });
  const five = panel.getByText("5000m", { exact: true }).locator("..");
  await expect(five.locator(".pb-time")).toHaveText("13:47.73");
  const known = five.getByRole("button", { name: /本站最佳 13:49.89/ });
  await known.click();
  await expect(five.getByRole("link", { name: /成绩来源/ })).toHaveAttribute("href", /^https?:/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await known.click();
  await panel.getByRole("button", { name: "历年最佳" }).click();
  await panel.getByRole("button", { name: "5000m", exact: true }).click();
  await expect(panel.getByRole("button", { name: /2026 年最佳 13:57.30/ })).toBeVisible();
  await expect(panel.getByRole("button", { name: /2025 年最佳 13:49.89/ })).toBeVisible();
});

test("a faster finish with unspecified venue stays separate from verified PB evidence", async ({ page }) => {
  await page.setViewportSize({width: 390, height: 844});
  await page.goto("/athletes/athlete-aj24-12-7");
  const slot = page.locator('[data-pb-slot="10000m"] .pb-mark').filter({ hasText: "27:44.48" });
  const summary = slot.locator("summary");
  await expect(summary.locator(".pb-time")).toHaveText("27:40.98");
  await expect(summary).toContainText("场地未标");
  await expect(summary).toContainText("已核实 PB");
  await expect(summary).toContainText("27:44.48");
  await summary.click();
  await expect(slot.getByRole("link", { name: /27:40.98 · 完赛来源/ })).toHaveAttribute("href", /^https?:/);
  await expect(slot).toContainText("未核为 PB");
  await expect(slot.getByText("已核实 PB 27:44.48", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
