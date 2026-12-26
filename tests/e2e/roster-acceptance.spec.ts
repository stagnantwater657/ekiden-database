import { canonicalAthleteId } from "../../lib/athlete-merges.ts";
import { officialRosterRole } from "../../lib/roster-registry.ts";
import { test, expect } from "@playwright/test";
import { additions as roster } from "../../lib/roster-registry.ts";
import store from "../../data/performances/results.json" with {type:"json"};

test("roster athletes are searchable and linked from each official university list", async ({page}) => {
  const output = process.env.EKIDEN_SCREENSHOT_DIR;
  const capture = async (name: string) => {
    if (output) await page.screenshot({path: `${output}/${name}.png`});
  };
  const result = store.results.find(r => roster.athletes.some(a => a.id === r.athleteId))!;
  const empty = roster.athletes.find(a => !store.results.some(r => r.athleteId === a.id))!;
  const reused = roster.profiles.find(p => !roster.athletes.some(a => a.id === p.athleteId))!;
  await page.goto("/");
  await expect(page.getByRole("link", {name: "选手档案"}).first()).toBeVisible();
  await capture("home");
  await page.goto("/athletes");
  await page.getByLabel("名录姓名").fill(result.registeredName);
  await page.getByRole("button", {name:"搜索选手"}).click();
  const directory = page.getByRole("region", {name:"选手名录"});
  const link = directory.locator(`a[href="/athletes/${result.athleteId}"]`);
  await expect(link).toHaveCount(1);
  await capture("search");
  await link.click();
  await expect(page.getByRole("heading", {name:result.registeredName, exact:true})).toBeVisible();
  await expect(page.getByRole("table", {name:"普通比赛成绩"})).toContainText(result.timeOriginal);
  await page.locator("#ordinary-results").scrollIntoViewIfNeeded();
  await capture("new-performance");
  await page.goto(`/athletes/${empty.id}`);
  await expect(page.getByText("暂无赛事记录。")).toBeVisible();
  await expect(page.getByRole("region", {name:"基本档案"}).locator('a[href^="/universities/"]').first()).toBeVisible();
  await capture("minimal");
  await page.goto(`/athletes/${reused.athleteId}`);
  await expect(page.getByRole("region", {name:"基本档案"}).locator('a[href^="/universities/"]').first()).toBeVisible();
  await capture("reused");
  for (const school of roster.snapshots) {
    await page.goto(`/universities/${school.university_id}`);
    const section = page.getByRole("region", {name:"官方长距离队员名册"});
    const expected = roster.profiles.filter(p => officialRosterRole(p.athleteId)?.status !== "ROLE_UNCONFIRMED" && p.identitySources.some(s => s.universityId === school.university_id));
    await expect(section.getByRole("link")).toHaveCount(expected.length);
    await section.locator("h2").scrollIntoViewIfNeeded();
    await capture(`university-${school.key}`);
  }
  await page.goto("/athletes/athlete-aj25-02-7");
  await expect(page.getByRole("heading", {name:"个人 PB"})).toBeVisible();
  await capture("historical-profile");
  await page.goto("/results?race=all-japan&year=2025");
  await expect(page.locator("tr[data-result-id]").first()).toBeVisible();
  await capture("historical-results");
  await page.goto("/editions/all-japan-2025?section=3");
  await expect(page.locator("table").first()).toBeVisible();
  await capture("historical-edition");
});

test("official PB claims keep their own source and collection date beside verified PBs", async ({ page }) => {
  await page.goto("/athletes/athlete-aj24-05-8");
  const pb = page.getByRole("region", { name: "个人 PB" });
  const row = (label: string) => pb.getByText(label, { exact: true }).locator("..");
  const claim = row("1500m");
  await expect(claim.locator(".pb-time")).toHaveText("3:55.08");
  await expect(claim.locator("summary")).toContainText("官方声明 PB");
  await expect(claim.locator("a")).toBeHidden();
  await claim.locator("summary").click();
  await expect(claim.getByRole("link")).toHaveAttribute("href", "https://waseda-ac.jp/team/member/detail/168");
  await expect(claim.getByText("采集日期 2026-12-07")).toBeVisible();
  await expect(claim.getByText(/原文定位.*自己最高記録/)).toBeVisible();
  await expect(claim).not.toContainText(/比赛日期|已核实 PB/);
  await expect(row("5000m").locator(".pb-time")).toHaveText("13:38.67");
  await expect(row("全马").locator(".pb-time")).toHaveText("2:07:34");
  await expect(row("全马").locator("summary")).toContainText("官方声明 PB");

  const half = row("半马");
  await expect(half.locator(".pb-time")).toHaveText("1:00:06");
  await expect(half.locator("summary")).toContainText("已核实 PB");
  await half.locator("summary").click();
  await expect(half.getByText("比赛日期 2025-02-02")).toBeVisible();
  await expect(half.getByText(/赛事 第77回香川丸亀/)).toBeVisible();
  await expect(half.getByRole("link")).toHaveAttribute("href", "https://waseda-ac.jp/competition/detail/464");
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    if (process.env.EKIDEN_SCREENSHOT_DIR) {
      await pb.screenshot({ path: `${process.env.EKIDEN_SCREENSHOT_DIR}/profile-pb-${width}.png` });
    }
  }
  await claim.locator("summary").click();
  await expect(claim.locator("a")).toBeHidden();
  await expect(half.getByRole("link")).toBeVisible();
});

test("all official roster profile routes return their canonical page", async ({request}) => {
  test.setTimeout(120_000);
  for (let offset = 0; offset < roster.profiles.length; offset += 8) {
    await Promise.all(roster.profiles.slice(offset, offset + 8).map(async profile => {
      const response = await request.get(`/athletes/${profile.athleteId}`);
      try {
        expect(response.status(), profile.athleteId).toBe(200);
        const html = await response.text();
        for (const {universityId} of profile.identitySources) {
          expect(html, profile.athleteId).toContain(`href="/universities/${universityId}"`);
        }
      } finally {
        await response.dispose();
      }
    }));
  }
});
test("Phase 5.7E search and biography preserve the type of their official source", async ({page}) => {
  const school = roster.snapshots.find(s => s.key === "hakone103-qualifier-18")!;
  const athlete = roster.athletes.find(a => a.sourceId.startsWith("roster-hakone103-qualifier-18-"))!;
  const output = process.env.EKIDEN_SCREENSHOT_DIR;
  await page.goto("/athletes");
  await page.getByLabel("名录姓名").fill(athlete.name);
  await page.getByRole("button", {name:"搜索选手"}).click();
  const match = page.getByRole("region", {name:"选手名录"}).locator(`a[href="/athletes/${athlete.id}"]`);
  await expect(match).toHaveCount(1);
  if (output) await page.screenshot({path:`${output}/phase57e-search.png`});
  await match.click();
  const facts = page.getByRole("region", { name: "基本档案" });
  const sources = page.locator('details[aria-label="档案资料来源"]');
  await sources.locator("summary").click();
  const link = sources.getByRole("link", {name:/箱根驿传预选赛官方报名资料/});
  await expect(link).toHaveAttribute("href", school.roster_url);
  const campus = facts.getByRole("link", {name:"芝浦工業大学", exact:true});
  await expect(campus).toHaveAttribute("href", `/universities/${school.university_id}`);
  const ordinary = page.getByRole("table", {name:"普通比赛成绩"}).locator("tbody tr");
  await expect(ordinary).toHaveCount(24);
  for (const mark of ["1:02:28", "30:15.34", "1:05:11",
    "14:16.56", "14:41.11", "30:23.59", "1:04:31", "29:09.80", "14:14.73", "28:49.98", "14:26.76",
    "01:06:07", "30:37.13", "1:07:33", "30:52.37", "30:22.24", "1:08:24", "14:25.93"]) {
    await expect(ordinary.filter({hasText:mark})).toHaveCount(1);
  }
  await link.scrollIntoViewIfNeeded();
  if (output) await page.screenshot({path:`${output}/phase57e-organizer-profile.png`});
  await page.goto("/athletes/athlete-7003d244-9c53-4b14-9707-0b4a3ff0a149");
  await expect(page.getByRole("heading", {level:1})).toHaveText("小名 祐志");
  const toyoResult = page.locator('[data-performance-id="performance-872750a40d623bcc2ed4130f"]');
  for (const value of ["2026-10-24", "10000m", "31:31.33", "24（组内）"]) {
    await expect(toyoResult).toContainText(value);
  }
  await expect(facts.getByRole("link", {name:"東洋大", exact:true})).toHaveAttribute("href", "/universities/toyo");
  await toyoResult.getByText("来源详情").click();
  await expect(toyoResult).toContainText("/html/p/99/line/1");
  await expect(toyoResult.getByRole("link", {name:/官方原始成绩/})).toHaveAttribute("href", /^https:\/\/sites\.google\.com\/toyo\.jp\/tetsukon\//);
  const direct = roster.athletes.find(a => a.sourceId.startsWith("roster-nihon-"))!;
  await page.goto(`/athletes/${direct.id}`);
  await expect(page.getByRole("region", {name:"大学公开成绩"})).toHaveCount(0);
  await expect(facts.getByRole("link", {name:"日本大", exact:true})).toHaveAttribute("href", "/universities/nihon");
  await facts.scrollIntoViewIfNeeded();
  if (output) await page.screenshot({path:`${output}/phase57e-university-profile.png`});
});
test("updated university lists and enriched profiles are visible", async ({page}) => {
  const output = process.env.EKIDEN_SCREENSHOT_DIR;
  const schools = ["cgu", "meiji", "surugadai", "yamanashi"];
  for (const key of schools) {
    const school = roster.snapshots.find(source => source.key === key)!;
    await page.goto(`/universities/${school.university_id}`);
    const section = page.getByRole("region", {name:"官方长距离队员名册"});
    const links = section.getByRole("link");
    await expect(links.first()).toBeVisible();
    await section.getByRole("heading").scrollIntoViewIfNeeded();
    if (output) await page.screenshot({path:`${output}/phase57b-${key}.png`});
    await links.first().click();
    await expect(page.getByText("年级", {exact:true})).toBeVisible();
    await expect(page.getByText("出身高中", {exact:true})).toBeVisible();
    await page.getByText("出身高中", {exact:true}).scrollIntoViewIfNeeded();
    if (output) await page.screenshot({path:`${output}/phase57b-${key}-profile.png`});
  }
});
import legacyEntities from "../../data/registry/entities.json" with {type:"json"};
import legacyProfiles from "../../data/presentation/athlete-profiles.json" with {type:"json"};

test("legacy athlete routes render without requiring a physical profile", async ({request, page}) => {
  test.setTimeout(120_000);
  const prior = new Set([...legacyProfiles.profiles, ...roster.profiles.slice(0,361)].map(p => p.athleteId));
  const ids = legacyEntities.athletes.slice(0, 990).filter(a => !prior.has(a.id));
  expect(ids).toHaveLength(823);
  const direct = ids.filter(({id}) => canonicalAthleteId(id) === id);
  for (const {id} of ids.filter(({id}) => canonicalAthleteId(id) !== id)) {
    const target = canonicalAthleteId(id);
    await page.goto(`/athletes/${id}`);
    await expect(page).toHaveURL(url => url.pathname === `/athletes/${target}`);
    await expect(page.getByRole("heading", { name: /三大驿传战绩/ })).toBeVisible();
  }
  for (let i=0;i<direct.length;i+=12) {
    await Promise.all(direct.slice(i,i+12).map(async ({id})=>{
      const response = await request.get(`/athletes/${id}`);
      try {
        expect(response.status(),id).toBe(200);
        expect(await response.text(),id).toContain("三大驿传战绩");
      } finally { await response.dispose(); }
    }));
  }
});

for (const width of [1440, 390]) {
  test(`directory separates namesakes with one profile link per search result at ${width}px`, async ({ page }) => {
    const output = process.env.EKIDEN_SCREENSHOT_DIR;
    await page.setViewportSize({ width, height: width === 390 ? 844 : 960 });
    await page.goto("/athletes");
    const directory = page.getByRole("region", { name: "选手名录" });
    const expectDirectoryOnly = async () => {
      await expect(directory).toBeVisible();
      await expect(page.getByRole("region", { name: "区间成绩查询" })).toHaveCount(0);
      await expect(page.getByRole("button", { name: "应用筛选" })).toHaveCount(0);
    };
    const search = async (name: string) => {
      await directory.getByLabel("名录姓名").fill(name);
      await directory.getByRole("button", { name: "搜索选手" }).click();
      await expect(page).toHaveURL(url => url.searchParams.get("q") === name);
    };
    const checkLayout = async () => {
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    };

    await expectDirectoryOnly();
    const items = directory.getByRole("listitem");
    await expect(directory.getByRole("link")).toHaveCount(0);
    await expect(directory.getByRole("status")).toHaveCount(0);
    await search("　 ");
    await expect(items).toHaveCount(0);
    await expect(directory.getByRole("status")).toHaveCount(0);
    await search("no-athlete-match");
    await expect(directory.getByRole("status")).toHaveText("没有匹配的选手");
    await expect(directory.getByRole("link")).toHaveCount(0);

    await search("木村駿太");
    await expect(items).toHaveCount(2);
    await expect(items.getByRole("link")).toHaveCount(2);
    await expect(items.getByRole("link", { name: /木村 駿太\s*神奈川大/ }))
      .toHaveAttribute("href", "/athletes/athlete-39a00428-b431-4970-bdf2-f53235af63eb");
    await expect(items.getByRole("link", { name: /木村 駿太\s*流通経済大/ }))
      .toHaveAttribute("href", "/athletes/athlete-e1725efc-9d40-51bc-acd6-caf6f373e934");
    await checkLayout();

    await search("近江周");
    await expectDirectoryOnly();
    await expect(items).toHaveCount(1);
    await expect(items).toHaveText(/^近江 周\s*山形大$/);
    await expect(items.getByRole("link")).toHaveAttribute("href", "/athletes/athlete-iz24-02-5");
    await checkLayout();
    if (output) await page.screenshot({ path: `${output}/after-omi-${width}.png` });
    await items.getByText("山形大").click();
    await expect(page).toHaveURL(/\/athletes\/athlete-iz24-02-5$/);
    for (const [year, section] of [[2024, 5], [2025, 2], [2026, 3]]) {
      const start = page.locator("tr[data-result-id]").filter({ hasText: String(year) });
      await expect(start).toContainText(`${section}区`);
      await expect(start).toContainText("東北学連選抜");
    }
    const performances = page.getByRole("table", { name: "普通比赛成绩" }).locator("tbody tr");
    await expect(performances).toHaveCount(13);
    for (const mark of ["15:09.38", "15:01.98", "30:26.06", "14:39.00", "32:10.09", "31:51.54", "14:52.66", "15:25.59"]) {
      await expect(performances.filter({hasText: mark})).toHaveCount(1);
    }
    const result = performances.filter({hasText: "14:27.81"});
    await expect(result).toHaveCount(1);
    await expect(result).toContainText("2026-11-08");
    await expect(result).toContainText("5000m");
    await expect(result).toContainText("14:27.81");
    await result.getByText("来源详情").click();
    const source = store.results.find(row => row.athleteId === "athlete-iz24-02-5" && row.date === "2026-11-08" && row.timeOriginal === "14:27.81")!.source;
    await expect(result.getByRole("link", { name: "官方原始成绩" })).toHaveAttribute("href", source.url);
    await expect(result).toContainText(source.pointer);
    await checkLayout();
    if (output) await page.screenshot({ path: `${output}/ordinary-source-${width}.png` });
    await page.goBack();
    await expect(items).toHaveCount(1);
    await expect(directory.getByLabel("名录姓名")).toHaveValue("近江周");

    for (const legacyId of ["athlete-iz25-03-2", "athlete-iz26-03-3"]) {
      await page.goto(`/athletes/${legacyId}`);
      await expect(page).toHaveURL(/\/athletes\/athlete-iz24-02-5$/);
      await expect(performances).toHaveCount(13);
      await page.goBack();
      await expect(items).toHaveCount(1);
    }

    await search("キムタイ");
    await expect(items).toHaveCount(1);
    await expect(items.getByRole("link", { name: /ヴィクター キムタイ\s*城西大/ }))
      .toHaveAttribute("href", "/athletes/athlete-aj24-06-3");
    await page.goto("/athletes/athlete-hk24-03-3");
    await expect(page).toHaveURL(/\/athletes\/athlete-aj24-06-3$/);
    await expect(page.getByRole("heading", { name: "ヴィクター キムタイ", exact: true })).toBeVisible();
    await expect(page.locator("tr[data-result-id]")).toHaveCount(10);
    await expect(page.locator('a[href="/editions/hakone-2023?section=3"]')).toHaveText("3区");
    await page.goBack();

    await search("阿知和優汰");
    await expect(items).toHaveCount(1);
    await expect(items).toHaveText(/^阿知和 優汰\s*日本体育大$/);
    const achiwaId = "athlete-2dbd63a1-97c7-4c30-ab7f-30199a15a976";
    await expect(items.getByRole("link")).toHaveAttribute("href", `/athletes/${achiwaId}`);
    await checkLayout();
    if (output) await page.screenshot({ path: `${output}/after-achiwa-${width}.png` });
    await items.getByRole("link", { name: "阿知和 優汰" }).click();
    await expect(page.getByRole("heading", { name: "阿知和 優汰", exact: true })).toBeVisible();
    const races = page.getByRole("table", { name: "普通比赛成绩" }).locator("tbody tr");
    await expect(races).toHaveCount(10);
    for (const [date, event, time, pointer] of [
      ["2026-04-26", "5000m", "14:56.20", "/ResultInfo/1/6/ResultList/6"],
      ["2026-11-28", "5000m", "14:58.76", "/pdf/page/5/line/15/slot/1"],
      ["2025-12-31", "10000m", "31:26.60", "/image/photo/2/row/12"],
      ["2025-11-30", "5000m", "15:04.62", "/pdf/page/17/line/41/slot/2"],
      ["2024-12-31", "5000m", "15:25.46", "/pdf/page/1/line/18"],
      ["2024-12-01", "10000m", "30:47.79", "/pdf/page/26/column/2/line/63"],
      ["2024-11-10", "5000m", "14:38.09", "/pdf/page/9/column/1/line/35"],
      ["2024-10-05", "5000m", "14:52.35", "/pdf/page/9/line/11"],
      ["2024-04-28", "半马", "1:10:45", "/html/race/0/row/44"],
    ]) {
      const result = races.filter({ hasText: date });
      await expect(result).toHaveCount(1);
      await expect(result).toContainText(event);
      await expect(result).toContainText(time);
      await result.getByText("来源详情").click();
      const source = store.results.find(row => row.athleteId === achiwaId && row.date === date)!.source;
      await expect(result.getByRole("link", { name: "官方原始成绩" })).toHaveAttribute("href", source.url);
      await expect(result).toContainText(pointer);
    }
    await checkLayout();
    await page.goBack();

    await search("工藤慎作");
    await expect(items.getByRole("link")).toHaveAttribute("href", "/athletes/athlete-aj24-05-8");
    await expect(items).toHaveText(/^工藤 慎作\s*早稲田大$/);
    await checkLayout();

    await search("田");
    const pagination = directory.getByRole("navigation", { name: "名录分页" });
    await expect(items).toHaveCount(50);
    await expect(items.getByRole("link")).toHaveCount(50);
    const first = await items.first().getByRole("link").first().getAttribute("href");
    await pagination.getByRole("link", { name: "下一页" }).click();
    await expect(page).toHaveURL(url => url.searchParams.get("q") === "田" && url.searchParams.get("directoryPage") === "2");
    await expect(items.first().getByRole("link").first()).not.toHaveAttribute("href", first!);
    await expectDirectoryOnly();
    await checkLayout();
    await pagination.getByRole("link", { name: "上一页" }).click();
    await expect(items.first().getByRole("link").first()).toHaveAttribute("href", first!);
  });
}

test("ordinary finishes share one university link in the athlete profile", async ({page}) => {
  const id = "athlete-fa3c48b1-0c9d-5d3b-9118-36e1ef8c433a";
  const university = "university-ffeb049a39ab";
  const records = store.results.filter(r => r.athleteId === id && r.universityId === university);
  expect(records.length).toBeGreaterThanOrEqual(9);
  await page.goto("/universities");
  const school = page.locator(`a[href="/universities/${university}"]`);
  await expect(school).toContainText("已收录普通比赛参赛选手");
  const newFinisherSchool = page.locator('a[href="/universities/university-8c562ee2ac44"]');
  await expect(newFinisherSchool).toContainText("文星芸術大学");
  await expect(newFinisherSchool).toContainText("已收录普通比赛参赛选手");
  const firstFinisher = store.results.filter(r => r.universityId === "university-8c562ee2ac44");
  expect(firstFinisher.map(r => [r.date, r.registeredName, r.timeOriginal])).toContainEqual(
    ["2026-11-23", "上田 大雅", "3:52:59"],
  );
  await expect(newFinisherSchool).not.toContainText("选拔队");
  await school.click();
  await expect(page.getByRole("heading", {name: "大阪学院大学", exact: true})).toBeVisible();
  const list = page.getByRole("region", {name: "普通比赛参赛选手"});
  const card = list.getByRole("link", {name: "笹原 裕也", exact: true});
  await expect(card).toHaveCount(1);
  await expect(card).toHaveAttribute("href", `/athletes/${id}`);
  await card.click();
  await expect(page.getByRole("heading", {name: "笹原 裕也", exact: true})).toBeVisible();
  const basics = page.getByRole("region", {name: /基本档案/});
  await expect(basics.locator("dt")).toContainText(["大学"]);
  await expect(basics.getByRole("link", {name: "大阪学院大学", exact: true})).toHaveAttribute("href", `/universities/${university}`);
  await expect(basics).not.toContainText(/普通比赛所属大学|大学经历|当前所属大学/);
  const pb = page.getByRole("region", { name: "个人 PB" });
  await expect(pb.locator(".pb-time")).toHaveText(Array(6).fill("—"));
  await expect(pb.locator("[data-pb-slot]")).toHaveText(Array(6).fill("—"));
  await expect(pb.getByRole("group", { name: "本站最佳" }).filter({ hasText: /\d+:\d{2}/ }).first()).toBeVisible();
  const table = page.getByRole("table", {name: "普通比赛成绩"});
  for (const record of records) {
    const row = table.locator(`[data-performance-id="${record.id}"]`);
    await expect(row).toContainText(record.timeOriginal);
    if (record.id === "performance-1722338892bc804a1bff2440") {
      expect(record.observedAffiliation).toBe("大院大");
      expect(record.date).toBe("2024-10-06");
      expect(record.timeOriginal).toBe("32:25.48");
    } else {
      expect(["大阪学院大", "大阪学院大学"]).toContain(record.observedAffiliation);
    }
    await expect(row.locator('a[href^="/universities/"]')).toHaveCount(0);
  }
  const sample = records.find(r => r.source.pointer.startsWith("/pdf/"))!;
  const row = table.locator(`[data-performance-id="${sample.id}"]`);
  await row.getByText("来源详情").click();
  await expect(row).toContainText("PDF 定位");
  await expect(row).toContainText(sample.source.pointer);
  await page.setViewportSize({width:390, height:844});
  await basics.getByRole("link", {name:"大阪学院大学", exact:true}).click();
  await expect(page.getByRole("region", {name:"普通比赛参赛选手"})).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("registered team aliases preserve the actual result and link to the existing university", async ({page}) => {
  const runner = "athlete-ddf48768-97ff-53df-a284-9c7eaad5ccf2";
  const university = "university-29abf9102602";
  await page.goto(`/athletes/${runner}`);
  await expect(page.getByRole("heading", {level: 1})).toHaveText("小野 透");
  const table = page.getByRole("table", {name: "普通比赛成绩"});
  const row = table.locator('[data-performance-id="performance-eeb70eb66bed0db5e4eb25fe"]');
  await expect(row).toContainText("2:24:36");
  expect(store.results.find(r => r.id === "performance-eeb70eb66bed0db5e4eb25fe")?.observedAffiliation).toBe("法大II部");
  const team = page.getByRole("region", {name: "基本档案"}).getByRole("link", {name: "法政大学", exact: true});
  await expect(team).toHaveAttribute("href", `/universities/${university}`);
  await team.click();
  await expect(page.getByRole("heading", {level: 1})).toHaveText("法政大学");
  const list = page.getByRole("region", {name: "普通比赛参赛选手"});
  await expect(list.getByRole("link", {name: "小野 透", exact: true})).toHaveAttribute("href", `/athletes/${runner}`);
});

test("a race before roster collection links to the athlete, school and original row", async ({page}) => {
  await page.goto("/athletes/athlete-3a5dcf53-9ec7-41e3-bacc-558193670c32");
  const table = page.getByRole("table", {name: "普通比赛成绩"});
  const row = table.locator('[data-performance-id="performance-132eea17a5c219d24fbcdef5"]');
  await expect(row).toContainText("1:03:40");
  await expect(page.getByRole("region", {name: "基本档案"}).getByRole("link", {name: "帝京大", exact: true})).toHaveAttribute("href", "/universities/teikyo");
  await row.getByText("来源详情").click();
  await expect(row).toContainText("/pdf/page/1/line/3");
});

test("a new university lists its new card and links back to the printed result", async ({page}) => {
  const athlete = "athlete-fcec428b-d412-57ca-895d-dbf1040b763c";
  const university = "/universities/university-fca35907a429";
  await page.goto(university);
  await expect(page.getByRole("heading", {level: 1})).toHaveText("小樽商科大学");
  const list = page.getByRole("region", {name: "普通比赛参赛选手"});
  await list.getByRole("link", {name: "菅原 陽向", exact: true}).click();
  await expect(page).toHaveURL(new RegExp("/athletes/" + athlete + "$"));
  const row = page.locator('[data-performance-id="performance-74af57a0c45a9f03be2ef72b"]');
  await expect(row).toContainText("20:22.15");
  await expect(page.getByRole("region", {name: "基本档案"}).getByRole("link", {name: "小樽商科大学", exact: true})).toHaveAttribute("href", university);
});
