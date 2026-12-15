import {test,expect} from "@playwright/test";
import roster from "../../data/registry/university-rosters.json" with {type:"json"};
test("ordinary results show latest first, filter by event, and expose provenance",async({page})=>{
 await page.goto('/athletes/athlete-aj24-23-7');const table=page.getByRole('table',{name:'普通比赛成绩'});
 const rows=table.locator('tbody tr');
 await expect(rows).toHaveCount(8);
 await expect(rows.first()).toContainText('2026-12-12');
 await page.getByLabel('日期排序').selectOption('asc');
 await expect(rows.first()).toContainText('2026-02-01');
 await page.getByLabel('比赛项目').selectOption('10000m');
 await expect(rows).toHaveCount(3);
 for(const [index, date, time] of [[0,'2026-09-23','31:46.69'],[1,'2026-11-07','29:29.99'],[2,'2026-12-12','30:23.11']] as const) {
  await expect(rows.nth(index)).toContainText(date);
  await expect(rows.nth(index)).toContainText(time);
 }
 const original=rows.nth(1);
 await original.getByText('来源详情').click();
 await expect(original.getByRole('link',{name:'官方原始成绩'})).toHaveAttribute('href',/^https:/);
 await expect(original).toContainText('JSON定位');
 await expect(page.locator('#known-best').locator('..')).toContainText('不代表已验证生涯');await expect(page.getByRole('heading',{name:/三大驿传战绩/})).toBeVisible();
 expect(await table.locator('tbody td').nth(1).evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
 if(process.env.EKIDEN_SCREENSHOT_DIR) await page.screenshot({path:`${process.env.EKIDEN_SCREENSHOT_DIR}/ordinary-results-desktop.png`,fullPage:true});
 await page.setViewportSize({width:390,height:844});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 if(process.env.EKIDEN_SCREENSHOT_DIR) await page.screenshot({path:`${process.env.EKIDEN_SCREENSHOT_DIR}/ordinary-results-mobile.png`,fullPage:true});
});
test("no-result legacy athlete and new roster-only athlete remain usable",async({page})=>{
 await page.goto('/athletes/athlete-aj24-01-1');await expect(page.getByRole('heading',{name:'场地赛及公路赛成绩'})).toBeVisible();
 const id=roster.athletes[0].id;await page.goto(`/athletes/${id}`);await expect(page.getByRole('heading',{name:roster.athletes[0].name,exact:true})).toBeVisible();await expect(page.getByRole('heading',{name:'官方大学名册身份'})).toBeVisible();await expect(page.getByRole('heading',{name:/三大驿传战绩/})).toBeVisible();
});
