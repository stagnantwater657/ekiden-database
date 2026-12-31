import assert from "node:assert/strict";
import test from "node:test";
import declarations from "../data/rosters/pb-declarations.json" with { type: "json" };
import { hakoneTeams } from "../lib/hakone-2027.ts";
import { parseTime } from "../lib/pb-marks.ts";
import type { Sheet } from "../lib/profile-bests.ts";

const runners = hakoneTeams.flatMap(team => team.runners);
const events = ["5000m", "10000m", "half-marathon"] as const;

test("Hakone 103 preserves the 21 entry sheets, grades, missing marks and published averages", () => {
  assert.equal(hakoneTeams.length, 21);
  assert.equal(new Set(hakoneTeams.map(team => team.name)).size, 21);
  assert.ok(hakoneTeams.every(team => team.runners.length === 16));
  assert.equal(hakoneTeams.at(-1)?.name, "关东学生联合");
  assert.deepEqual([1, 2, 3, 4].map(grade => runners.filter(r => r.grade === grade).length),
    [62, 65, 105, 104]);
  assert.deepEqual(events.map((_, i) => runners.filter(r => r.times[i] !== null).length),
    [336, 319, 311]);
  assert.ok(runners.every(r => r.times[2] === null || r.times[2] % 100 === 0));

  // KGRR's 17 December full sheets take precedence over the inconsistent Josai change note.
  const averages = new Map(hakoneTeams.map(team => [team.name, team.average]));
  assert.equal(averages.get("早稲田大"), 174562);
  assert.equal(averages.get("中央大"), 168200);
  assert.equal(averages.get("城西大"), 172895);
  assert.equal(averages.get("日本体育大"), 173608);
  assert.equal(averages.get("専修大"), 173004);
  assert.equal(averages.get("山梨学院大"), 173247);
});

test("profile links follow the same entry page and row, including individual selection team members", () => {
  const sheet = (declarations.sources as Sheet[]).find(s => s.url.endsWith("/103hakoneteamentry1211.pdf"));
  assert.ok(sheet);
  const rows = new Map(sheet.rows.map(row => [row.locator, row]));
  assert.equal(rows.size, 331);
  // Reviewed separately against the university/meet results, outside the original declaration sheet.
  const supplemental = new Map([
    ["p.7 表1 行10", "athlete-57bc6522-bf0e-55c4-94c9-ee0c5d886bae"],
    ["p.14 表1 行11", "athlete-hk25-17-2"],
    ["p.16 表1 行2", "athlete-aj26-17-4"],
    ["p.19 表1 行3", "athlete-aj25-17-5"],
  ]);
  const linked = new Set<string>();
  for (const [page, team] of hakoneTeams.entries()) {
    for (const [line, runner] of team.runners.entries()) {
      const locator = `p.${page + 1} 表1 行${line + 1}`;
      const row = rows.get(locator);
      assert.equal(runner.athleteId, row?.athleteId ?? supplemental.get(locator) ?? null, locator);
      if (runner.athleteId) linked.add(runner.athleteId);
      if (!row) continue;
      assert.equal(runner.name, row.name.replace(/\s/g, ""), locator);
      for (const [i, event] of events.entries()) {
        const raw: string | undefined = row.marks[event];
        // 三輪生 has a single-decimal 14:29.3 on the sheet, absent in the older declarations.
        if (locator === "p.16 表1 行16" && event === "5000m") {
          assert.equal(runner.times[i], 86930);
          continue;
        }
        if (raw) {
          const mark = parseTime(event, raw);
          assert.ok(mark, locator + " " + event);
          assert.equal(runner.times[i], mark.timeMilliseconds / 10, locator + " " + event);
        } else {
          assert.equal(runner.times[i], null, locator + " " + event);
        }
      }
    }
  }
  assert.equal(linked.size, 335);
});

test("the five entries outside the declaration sheet retain their own grades and marks", () => {
  assert.deepEqual(runners.filter(r => !r.athleteId).map(r => r.name), ["小丸統玄"]);
  const rows = [[7,10],[14,11],[16,2],[16,14],[19,3]].map(([p,i])=>hakoneTeams[p-1].runners[i-1]);
  assert.deepEqual(rows.map(r => [r.name, r.grade, r.times]), [
    ["田村亘之介", 2, [84274, 175112, null]],
    ["ﾏｲﾅﾀﾞﾝｶﾝ", 3, [81154, 167297, 367400]],
    ["傳法谷元", 4, [86938, 176644, 378800]],
    ["小丸統玄", 1, [88447, null, null]],
    ["𠮷田黎大", 4, [85516, 174964, 382100]],
  ]);
});
