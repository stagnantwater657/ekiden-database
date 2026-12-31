import { test, expect } from "@playwright/test";

test("Hakone course guides preserve direct links, record attribution and older editions", async ({page})=>{
  await page.goto("/");
  await page.locator(".home-shortcuts").getByRole("link",{name:/区间百杰/}).click();
  await expect(page).toHaveURL(/\/compare\/sections\/5$/);
  await expect(page.getByRole("heading",{name:"小田原 → 芦之湖"})).toBeVisible();
  const hero=page.getByRole("region",{name:"区间纪录"});
  await expect(hero).toContainText("1:07:16");
  await expect(hero).toContainText("黒田 朝日");
  await expect(hero.getByRole("link",{name:/纪录来源/})).toHaveAttribute("href","https://www.ntv.co.jp/hakone/record/");
  await expect(page.locator(".leg-graph")).toContainText("874 m");
  const archive=page.getByRole("region",{name:"历届竞争"});
  await expect(archive.getByRole("article")).toHaveCount(5);
  await expect(archive.getByRole("article").first()).toContainText("2026");
  await archive.getByRole("link",{name:/更早/}).click();
  await expect(archive.getByRole("article").first()).toContainText("2021");
  await page.reload();
  await expect(archive.getByRole("article").first()).toContainText("2021");
  await archive.getByLabel("届次范围").selectOption("20");
  await archive.getByRole("button",{name:"查看"}).click();
  await expect(archive.getByRole("article").last()).toContainText("1920");
  await expect(page.locator("#hundred")).toContainText("2017–2026");
  await expect(page.locator("#hundred")).toContainText("仅计个人正式区间名次，队伍中退不影响 · 每人最快一次");
  await expect(page.locator("#hundred tbody tr")).toHaveCount(100);
});

test("each leg has its own route; historical gaps stay empty on mobile", async ({page})=>{
  await page.setViewportSize({width:375,height:812});
  await page.goto("/compare/sections/3");
  const nav=page.getByRole("navigation",{ name:"箱根区间选择" });
  await expect(nav.getByRole("link")).toHaveCount(10);
  await expect(page.locator(".leg-holder h3 a")).toHaveAttribute("href", "/athletes/athlete-aj21-11-3");
  await nav.getByRole("link",{name:/^2区/}).click();
  await expect(page).toHaveURL(/\/compare\/sections\/2$/);
  await expect(page.locator(".leg-profile h2")).toHaveText("鹤见 → 户塚");
  await expect(page.locator(".leg-holder strong")).toHaveText("1:05:09");
  await expect(page.locator("#hundred tbody tr")).toHaveCount(103);
  await page.getByLabel("大学筛选").selectOption("chuo");
  await page.getByRole("button",{name:"筛选"}).click();
  await expect(page.locator("#hundred tbody tr")).toHaveCount(4);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.goto("/compare/sections/8?group=19");
  const missing=page.locator(".leg-history article").filter({hasText:"1924"});
  await expect(missing.locator(".leg-missing")).toHaveCount(3);
  await expect(missing.locator(".leg-lead")).toHaveText("—");
  await page.goto("/compare/sections/11");
  await expect(page.locator(".leg-holder")).toHaveCount(0);
});
