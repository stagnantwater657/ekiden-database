import {test,expect} from "@playwright/test";
import roster from "../../data/registry/university-rosters.json" with {type:"json"};
test("ordinary results show latest first, filter by event, and expose provenance",async({page})=>{
 await page.goto('/athletes/athlete-aj24-23-7');const table=page.getByRole('table',{name:'普通比赛成绩'});
 const rows=table.locator('tbody tr');
 await expect(rows).toHaveCount(26);
 await expect(rows.first()).toContainText('2026-12-12');
 await page.getByLabel('日期排序').selectOption('asc');
 await expect(rows.first()).toContainText('2023-02-05');
 await expect(rows.nth(11)).toContainText('2025-02-02');
 await expect(rows.nth(18)).toContainText('2026-02-01');
 await page.getByLabel('比赛项目').selectOption('10000m');
 await expect(rows).toHaveCount(7);
 for(const [index, date, time] of [
   [0,'2024-05-10','32:00.28'],[1,'2024-09-13','31:00.04'],[2,'2024-12-01','30:23.44'],[3,'2025-05-09','30:25.81'],
   [4,'2026-09-23','31:46.69'],[5,'2026-11-07','29:29.99'],[6,'2026-12-12','30:23.11']
 ] as const) {
  await expect(rows.nth(index)).toContainText(date);
  await expect(rows.nth(index)).toContainText(time);
 }
 const original=rows.nth(5);
 await original.getByText('来源详情').click();
 await expect(original.getByRole('link',{name:'官方原始成绩'})).toHaveAttribute('href',/^https:/);
 await expect(original).toContainText('JSON定位');
 await expect(page.locator('#known-best')).toHaveCount(0);
 await expect(page.getByRole('heading',{name:/三大驿传战绩/})).toBeVisible();
 expect(await table.locator('tbody td').nth(1).evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
 if(process.env.EKIDEN_SCREENSHOT_DIR) await page.screenshot({path:`${process.env.EKIDEN_SCREENSHOT_DIR}/ordinary-results-desktop.png`,fullPage:true});
 await page.setViewportSize({width:390,height:844});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 if(process.env.EKIDEN_SCREENSHOT_DIR) await page.screenshot({path:`${process.env.EKIDEN_SCREENSHOT_DIR}/ordinary-results-mobile.png`,fullPage:true});
});
test("legacy and roster athletes retain their race and school navigation", async ({page}) => {
  await page.goto("/athletes/athlete-aj24-01-1");
  await expect(page.getByRole("heading", {name:"赛事经历"})).toBeVisible();
  const {id, name} = roster.athletes[0];
  const school = roster.profiles.find(p => p.athleteId === id)!.identitySources[0].universityId;
  await page.goto(`/athletes/${id}`);
  await expect(page.getByRole("heading", {name, exact:true})).toBeVisible();
  const facts = page.getByRole("region", {name:"基本档案"});
  await expect(facts.locator(`a[href="/universities/${school}"]`)).toBeVisible();
  await expect(page.getByRole("heading", {name:/三大驿传战绩/})).toBeVisible();
});
