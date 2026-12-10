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
  await page.locator("#known-best").scrollIntoViewIfNeeded();
  await capture("new-performance");
  await page.goto(`/athletes/${empty.id}`);
  await expect(page.getByText("尚未收录普通比赛成绩。")).toBeVisible();
  await expect(page.getByRole("heading", {name:"官方大学名册身份"})).toBeVisible();
  await capture("minimal");
  await page.goto(`/athletes/${reused.athleteId}`);
  await expect(page.getByRole("heading", {name:"官方大学名册身份"})).toBeVisible();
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
  await expect(page.getByRole("heading", {name:/个人最佳/})).toBeVisible();
  await capture("historical-profile");
  await page.goto("/results");
  await expect(page.locator("table").first()).toBeVisible();
  await capture("historical-results");
  await page.goto("/editions/all-japan-2025?section=3");
  await expect(page.locator("table").first()).toBeVisible();
  await capture("historical-edition");
});
test("all official roster profile routes return their canonical page", async ({request}) => {
  test.setTimeout(120_000);
  for (let offset = 0; offset < roster.profiles.length; offset += 8) {
    await Promise.all(roster.profiles.slice(offset, offset + 8).map(async profile => {
      const response = await request.get(`/athletes/${profile.athleteId}`);
      try {
        expect(response.status(), profile.athleteId).toBe(200);
        expect(await response.text(), profile.athleteId).toContain("官方大学名册身份");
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
  const link = page.getByRole("link", {name:/箱根驿传预选赛官方报名资料/});
  await expect(link).toHaveAttribute("href", school.roster_url);
  await expect(page.getByRole("link", {name:"芝浦工業大学", exact:true})).toHaveAttribute("href", `/universities/${school.university_id}`);
  await expect(page.getByText("尚未收录普通比赛成绩。")).toBeVisible();
  await link.scrollIntoViewIfNeeded();
  if (output) await page.screenshot({path:`${output}/phase57e-organizer-profile.png`});
  const direct = roster.athletes.find(a => a.sourceId.startsWith("roster-nihon-"))!;
  await page.goto(`/athletes/${direct.id}`);
  const marks = page.getByRole("region", {name:"大学公开成绩"});
  await expect(marks).toBeVisible();
  await marks.scrollIntoViewIfNeeded();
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
    await expect(page.getByText("名册观测年级", {exact:true})).toBeVisible();
    await expect(page.getByText("出身高中", {exact:true})).toBeVisible();
    await page.getByText("出身高中", {exact:true}).scrollIntoViewIfNeeded();
    if (output) await page.screenshot({path:`${output}/phase57b-${key}-profile.png`});
  }
});
import legacyEntities from "../../data/registry/entities.json" with {type:"json"};
import legacyProfiles from "../../data/presentation/athlete-profiles.json" with {type:"json"};

test("legacy athlete routes render without requiring a physical profile", async ({request}) => {
  test.setTimeout(120_000);
  const prior = new Set([...legacyProfiles.profiles, ...roster.profiles.slice(0,361)].map(p => p.athleteId));
  const ids = legacyEntities.athletes.filter(a => !prior.has(a.id));
  expect(ids).toHaveLength(823);
  for (let i=0;i<ids.length;i+=12) {
    await Promise.all(ids.slice(i,i+12).map(async ({id})=>{
      const response = await request.get(`/athletes/${id}`);
      try {
        expect(response.status(),id).toBe(200);
        expect(await response.text(),id).toContain("三大驿传战绩");
      } finally { await response.dispose(); }
    }));
  }
});

for (const width of [1440, 390]) {
  test(`directory separates namesakes and links finished results at ${width}px`, async ({ page }) => {
    const output = process.env.EKIDEN_SCREENSHOT_DIR;
    await page.setViewportSize({ width, height: width === 390 ? 844 : 960 });
    await page.goto("/athletes");
    const directory = page.getByRole("region", { name: "选手名录" });
    const search = async (name: string) => {
      await directory.getByLabel("名录姓名").fill(name);
      await directory.getByRole("button", { name: "搜索选手" }).click();
      await expect(page).toHaveURL(url => url.searchParams.get("q") === name);
    };
    const checkLayout = async () => {
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    };

    await search("近江周");
    const items = directory.getByRole("listitem");
    await expect(items).toHaveCount(3);
    const samples = [
      ["athlete-iz24-02-5", 2024, 5],
      ["athlete-iz25-03-2", 2025, 2],
      ["athlete-iz26-03-3", 2026, 3],
    ] as const;
    for (const [index, [id, year, section]] of samples.entries()) {
      const item = items.nth(index);
      await expect(item.getByRole("link", { name: "近江 周", exact: true })).toHaveAttribute("href", `/athletes/${id}`);
      await expect(item).toContainText(`出云 ${year} · ${section}区`);
      await expect(item).toContainText("東北学連選抜");
      if (index === 0) {
        await expect(item).toContainText("山形大");
      } else {
        await expect(item).not.toContainText("山形大");
        await expect(item).toContainText("普通成绩尚未收录");
      }
    }
    await checkLayout();
    if (output) await page.screenshot({ path: `${output}/after-omi-${width}.png` });
    await directory.getByRole("link", { name: "普通成绩 1 条" }).click();
    await expect(page).toHaveURL(/\/athletes\/athlete-iz24-02-5#ordinary-results$/);
    const result = page.getByRole("table", { name: "普通比赛成绩" }).locator("tbody tr");
    await expect(result).toHaveCount(1);
    await expect(result).toContainText("2026-11-08");
    await expect(result).toContainText("5000m");
    await expect(result).toContainText("14:27.81");
    await result.getByText("来源详情").click();
    const source = store.results.find(row => row.athleteId === "athlete-iz24-02-5")!.source;
    await expect(result.getByRole("link", { name: "官方原始成绩" })).toHaveAttribute("href", source.url);
    await expect(result).toContainText(source.pointer);
    await checkLayout();
    if (output) await page.screenshot({ path: `${output}/ordinary-source-${width}.png` });
    await page.goBack();
    await expect(items).toHaveCount(3);
    await expect(directory.getByLabel("名录姓名")).toHaveValue("近江周");

    await search("阿知和優汰");
    await expect(items).toHaveCount(1);
    await expect(items).toContainText("日本体育大");
    await expect(items).toContainText("官方名册");
    await expect(items).toContainText("年度未标注");
    await expect(items).toContainText("普通成绩尚未收录");
    await checkLayout();
    if (output) await page.screenshot({ path: `${output}/after-achiwa-${width}.png` });
    await items.getByRole("link", { name: "阿知和 優汰" }).click();
    await expect(page.getByRole("heading", { name: "阿知和 優汰", exact: true })).toBeVisible();
    await expect(page.getByText("尚未收录普通比赛成绩。")).toBeVisible();
    await page.goBack();

    await search("工藤慎作");
    const history = items.filter({ has: page.locator('a[href="/athletes/athlete-aj24-05-8"]') });
    const details = history.locator("details");
    await details.locator("summary").click();
    await expect(details.locator("p").first()).toBeVisible();
    await checkLayout();

    await search("田");
    const pagination = directory.getByRole("navigation", { name: "名录分页" });
    await expect(items).toHaveCount(50);
    const first = await items.first().getByRole("link").first().getAttribute("href");
    await pagination.getByRole("link", { name: "下一页" }).click();
    await expect(page).toHaveURL(url => url.searchParams.get("q") === "田" && url.searchParams.get("directoryPage") === "2");
    await expect(items.first().getByRole("link").first()).not.toHaveAttribute("href", first!);
    await checkLayout();
    await pagination.getByRole("link", { name: "上一页" }).click();
    await expect(items.first().getByRole("link").first()).toHaveAttribute("href", first!);
  });
}
