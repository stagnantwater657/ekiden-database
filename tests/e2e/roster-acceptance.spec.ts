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
