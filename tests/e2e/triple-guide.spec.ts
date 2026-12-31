import { test, expect } from "@playwright/test";

test("the three race guides switch without carrying a school, edition group or leg across events", async ({page}) => {
  await page.goto("/compare/sections/5?school=chuo&group=2");
  const race = page.getByRole("navigation",{name:"切换驿传赛事"});
  await race.getByRole("link",{name:"全日本大学驿传"}).click();
  await expect(page).toHaveURL(/\/compare\/sections\/all-japan\/1$/);
  await expect(page.locator(".section-tabs a")).toHaveCount(8);
  await page.locator(".section-tabs").getByRole("link",{name:/^2区/}).click();
  await expect(page.locator(".leg-profile h2")).toHaveText("名古屋藤前 → 桑名长岛町");
  await expect(page.locator(".leg-holder strong")).toHaveText(["30:51","30:51"]);
  await expect(page.locator(".leg-holder h3")).toContainText(["増子 陽太","楠岡 由浩"]);
  await expect(page.locator(".leg-record a[href^='/athletes/']")).toHaveCount(2);
  await expect(page.locator(".leg-profile")).toContainText("木曾川大桥");
  await expect(page.locator("#hundred")).toContainText("2018–2026");
  await expect(page.locator(".leg-board-note a")).toHaveAttribute("href","/results?race=all-japan&section=2#leaders");
  await page.locator(".leg-more").getByText(/更早/).click();
  await expect(page.locator(".leg-history article").last()).toContainText("2017");
  await expect(page.locator(".leg-history article").last()).toContainText("榜期外");
  await race.getByRole("link",{name:"出云驿传"}).click();
  await expect(page).toHaveURL(/\/compare\/sections\/izumo\/1$/);
  await expect(page.locator(".section-tabs a")).toHaveCount(6);
  await expect(page.locator(".leg-history article").first()).toContainText("2026");
  await expect(page.locator(".leg-holder h3 a")).toHaveAttribute("href", "/athletes/athlete-history-d692fbac3116fcd0");
  await race.getByRole("link",{name:"箱根驿传"}).click();
  await expect(page).toHaveURL(/\/compare\/sections\/5$/);
  await expect(page.locator(".section-tabs a")).toHaveCount(10);
});

test("Izumo event archive and leaderboard link to the correct, filterable leg on mobile", async ({page}) => {
  await page.setViewportSize({width:360,height:800});
  await page.goto("/races/izumo");
  await page.getByRole("link",{name:"3区图鉴",exact:true}).click();
  await expect(page).toHaveURL(/\/compare\/sections\/izumo\/3$/);
  await expect(page.locator(".leg-profile h2")).toHaveText("斐川 → 平田");
  await expect(page.locator(".leg-record")).toContainText("22:56");
  await expect(page.locator(".leg-board-note")).toContainText("2001–2008、2015–2019、2021–2026");
  await expect(page.locator("#hundred tbody tr")).toHaveCount(100);
  await page.getByLabel("大学筛选").selectOption({index:1});
  await page.getByRole("button",{name:"筛选"}).click();
  await expect(page).toHaveURL(/izumo\/3\?school=[^#]+#hundred$/);
  const school = await page.getByLabel("大学筛选").inputValue();
  await page.getByLabel("届次范围").selectOption("1");
  await page.getByRole("button",{name:"查看",exact:true}).click();
  await expect(page.locator(".leg-history article").first()).toContainText("2021");
  await expect(page.locator(".leg-history article").nth(1)).toContainText("2019");
  await expect(page.getByLabel("大学筛选")).toHaveValue(school);
  await expect(page.locator("#hundred tbody tr").first().locator("td a[href^='/universities/']")).toHaveAttribute("href","/universities/"+school);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.locator(".leg-board-note").getByText(/高级检索/).click();
  await expect(page).toHaveURL(/results\?race=izumo&section=3#leaders$/);
  await page.locator("#leaders").getByRole("link",{name:/3区图鉴/}).click();
  await expect(page.locator(".leg-profile h2")).toHaveText("斐川 → 平田");
});

test("out-of-range sections and unsupported races never fall back to Hakone", async ({page}) => {
  for (const path of ["izumo/7","all-japan/9","izumo/01","unknown/1","5/1"]) {
    await page.goto("/compare/sections/"+path);
    await expect(page.locator(".section-guide")).toHaveCount(0);
  }
});

test("landmark diagrams use the same description in the caption and accessible name", async ({page}) => {
  for (const race of ["all-japan", "izumo"]) {
    await page.goto("/compare/sections/"+race+"/4");
    const diagram = page.getByRole("figure", {name:/沿途示意$/});
    await expect(diagram.locator("figcaption")).toContainText("沿途示意");
  }
});
