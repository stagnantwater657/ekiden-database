import ordinaryAthletes from "../data/registry/ordinary-athletes.json" with {type:"json"};
import { officialRosterRole } from "../lib/roster-registry.ts";
import test from "node:test";
import assert from "node:assert/strict";
import { database } from "../data/index.ts";
import roster from "../data/registry/university-rosters.json" with {type:"json"};
import historical from "../data/registry/entities.json" with {type:"json"};
import performance from "../data/performances/results.json" with {type:"json"};
import meets from "../data/performances/meet-specifications.json" with {type:"json"};
import { athleteArchive, athleteDirectoryRows, rankedDirectoryMatches, searchAthleteDirectory, universityArchive } from "../lib/profiles.ts";
import { athletePerformances } from "../lib/performance-results.ts";
import { knownBests } from "../lib/best-performances.ts";
import { athleteSupplementFor } from "../lib/athlete-facts.ts";
import { canonicalAthleteId } from "../lib/athlete-merges.ts";
import { getRepository } from "../lib/repository.ts";

test("all roster identities resolve through the search, profile, university and performance models", () => {
  const index = searchAthleteDirectory(database, "");
  const ids = new Set(index.map(a => a.id));
  assert.equal(ids.size, index.length);
  assert.equal(ids.size, historical.athletes.length + roster.athletes.length + ordinaryAthletes.athletes.length);
  assert.equal(new Set(roster.profiles.map(p => p.athleteId)).size, roster.profiles.length);
  const schools = new Map(roster.snapshots.map(s => [s.university_id, universityArchive(database, s.university_id)!]));
  for (const profile of roster.profiles) {
    const id = profile.athleteId;
    const archive = athleteArchive(database, id);
    assert.ok(archive, id);
    assert.equal(archive.supplement, athleteSupplementFor(id));
    assert.equal(searchAthleteDirectory(database, archive.athlete.name).filter(a => a.id === id).length, 1, id);
    for (const source of profile.identitySources) {
      assert.ok(archive.rosterAffiliations.some(e => e.sourceId === source.sourceId && e.university.id === source.universityId), id);
      assert.equal(schools.get(source.universityId)?.rosterAthletes.filter(a => a.id === id).length, officialRosterRole(id)?.status === "ROLE_UNCONFIRMED" ? 0 : 1, id);
    }
    const rows = athletePerformances(id);
    assert.deepEqual(rows.map(r => r.id).sort(), performance.results.filter(r => canonicalAthleteId(r.athleteId) === id).map(r => r.id).sort());
    assert.ok(knownBests(rows, meets.meets).every(best => best.results.every(r => r.athleteId === id)));
  }
  assert.ok(roster.athletes.every(a => ids.has(a.id) && roster.profiles.some(p => p.athleteId === a.id)));
  assert.ok(performance.results.every(row => ids.has(row.athleteId)));
});

test("directory search ranks documented schools first without assigning them to namesakes", async () => {
  assert.deepEqual(rankedDirectoryMatches(database, "　 "), []);
  const raw = rankedDirectoryMatches(database, "古橋 希翁");
  assert.equal(raw[0].athlete.id, "athlete-hk24-18-3");
  assert.deepEqual(raw[0].schools, ["駿河台大学"]);
  assert.deepEqual(raw.find(row => row.athlete.id === "athlete-aj25-26-1")?.schools, []);

  const catalog = await getRepository().catalog();
  const ids = (name: string) => rankedDirectoryMatches(catalog, name).map(row => row.athlete.id);
  assert.deepEqual(ids("アチワユウタ"), ["athlete-2dbd63a1-97c7-4c30-ab7f-30199a15a976"]);
  assert.deepEqual(ids("与那嶺　斗翔"), ["athlete-f3106c8f-3be6-41aa-8cb4-d943b9cc3cf1"]);
  assert.deepEqual(rankedDirectoryMatches(catalog, "笹原裕也")[0].schools, ["大阪学院大学"]);
});

test("the directory keeps identical names and selection teams scoped to the observed start", () => {
  const rows = athleteDirectoryRows(database, searchAthleteDirectory(database, "近江周"));
  assert.deepEqual(rows.map(row => [row.athlete.id, row.starts, row.finishedCount]), [
    ["athlete-iz24-02-5", ["出云 2024 · 5区 · 東北学連選抜（山形大）"], 13],
    ["athlete-iz25-03-2", ["出云 2025 · 2区 · 東北学連選抜"], 0],
    ["athlete-iz26-03-3", ["出云 2026 · 3区 · 東北学連選抜"], 0],
  ]);
  assert.ok(rows.every(row => !row.roster.length));
  assert.deepEqual(athletePerformances("athlete-iz24-02-5")
    .map(r => [r.date, r.timeOriginal, r.universityId]), [
    ["2026-11-15", "31:51.54", "university-9c204ad92d5d"],
    ["2026-11-08", "14:27.81", "university-9c204ad92d5d"],
    ["2026-09-26", "30:26.06", "university-9c204ad92d5d"],
    ["2026-06-21", "15:01.98", "university-9c204ad92d5d"],
    ["2026-05-31", "15:09.38", "university-9c204ad92d5d"],
    ["2025-11-30", "14:39.00", "university-9c204ad92d5d"],
    ["2025-05-16", "32:10.09", "university-9c204ad92d5d"],
    ["2024-06-02", "15:25.91", "university-9c204ad92d5d"],
    ["2024-05-19", "14:52.66", "university-9c204ad92d5d"],
    ["2024-04-07", "15:25.59", "university-9c204ad92d5d"],
    ["2023-12-10", "15:18.61", "university-9c204ad92d5d"],
    ["2023-12-03", "15:38.60", "university-9c204ad92d5d"],
    ["2023-05-21", "15:27.93", "university-9c204ad92d5d"],
  ]);

  const namesakes = athleteDirectoryRows(database, searchAthleteDirectory(database, "藤本 悠太郎"));
  assert.deepEqual(namesakes.find(row => row.athlete.id === "athlete-aj23-25-1")?.starts,
    ["全日本 2023 · 1区 · 鹿児島大"]);
  assert.deepEqual(namesakes.find(row => row.athlete.id === "athlete-aj24-21-1")?.starts,
    ["全日本 2024 · 1区 · 鹿児島大"]);
});

test("multiple appearances use race year, preserve the team and never inherit a namesake's roster", () => {
  const namesakes = athleteDirectoryRows(database, searchAthleteDirectory(database, "古橋希翁"));
  const selection = namesakes.find(row => row.athlete.id === "athlete-aj25-26-1")!;
  assert.deepEqual(selection.starts, ["全日本 2025 · 1区 · 日本学連選抜"]);
  assert.deepEqual(selection.roster, []);
  assert.equal(selection.finishedCount, 0);
  const runner = namesakes.find(row => row.athlete.id === "athlete-hk24-18-3")!;
  assert.deepEqual(runner.starts, ["箱根 2026 · 2区 · 関東学生連合（駿河台大学）", "箱根 2024 · 3区 · 駿河台大学"]);
  assert.equal(runner.finishedCount, 23);
  assert.deepEqual(athletePerformances(runner.athlete.id).map(r => [r.date, r.timeOriginal]), [
    ["2026-11-08", "13:57.38"], ["2026-10-17", "1:02:40"], ["2026-05-04", "29:50.35"],
    ["2025-11-29", "28:57.03"], ["2025-10-18", "1:02:13"], ["2025-05-24", "29:15.35"],
    ["2025-04-26", "28:39.20"], ["2025-04-12", "14:26.59"], ["2025-02-02", "1:05:48"],
    ["2024-12-01", "28:19.45"], ["2024-11-10", "13:51.03"], ["2024-10-19", "1:09:36"],
    ["2024-07-14", "28:51.69"], ["2024-05-10", "14:14.25"], ["2024-04-27", "29:31.78"],
    ["2024-04-13", "14:08.19"], ["2024-02-04", "1:03:08"],
    ["2023-11-26", "29:39.71"], ["2023-10-14", "1:03:34"], ["2023-06-17", "29:43.62"],
    ["2023-05-14", "14:20.20"], ["2023-05-12", "14:12.92"], ["2023-04-22", "29:12.10"],
  ]);
});

test("roster evidence distinguishes undated, organizer and role-unconfirmed records", () => {
  const [achiwa] = athleteDirectoryRows(database, searchAthleteDirectory(database, "アチワユウタ"));
  assert.equal(achiwa.athlete.id, "athlete-2dbd63a1-97c7-4c30-ab7f-30199a15a976");
  assert.deepEqual(achiwa.roster, ["日本体育大 · 官方名册 · 年度未标注"]);
  assert.deepEqual(achiwa.starts, []);
  assert.equal(achiwa.finishedCount, 10);
  const finishes = athletePerformances(achiwa.athlete.id);
  assert.equal(finishes.length, 10);
  assert.deepEqual(finishes.slice(4).map(r => [r.date, r.event, r.timeOriginal]), [
    ["2024-12-31", "5000m", "15:25.46"], ["2024-12-01", "10000m", "30:47.79"],
    ["2024-11-10", "5000m", "14:38.09"], ["2024-10-05", "5000m", "14:52.35"],
    ["2024-04-28", "half-marathon", "1:10:45"],
    ["2023-05-07", "5000m", "15:16.39"],
  ]);
  const [november, finish, tokai, previous] = finishes;
  assert.equal(tokai.date, "2025-12-31");
  assert.equal(tokai.event, "10000m");
  assert.equal(tokai.heat, 1);
  assert.equal(tokai.timeOriginal, "31:26.60");
  assert.equal(tokai.timeMilliseconds, 1886600);
  assert.equal(tokai.source.pointer, "/image/photo/2/row/12");
  assert.equal(tokai.source.sha256, "e2e6f178db4d1f023460ba5bb772a8a74bd9cd567dcbe2590bc2afed577c64aa");
  assert.equal(tokai.source.url, "https://x.com/TokaiLong/status/2006258329694417244");
  assert.equal(previous.date, "2025-11-30");
  assert.equal(previous.event, "5000m");
  assert.equal(previous.heat, 18);
  assert.equal(previous.timeOriginal, "15:04.62");
  assert.equal(previous.timeMilliseconds, 904620);
  assert.equal(previous.source.pointer, "/pdf/page/17/line/41/slot/2");
  assert.equal(previous.source.sha256, "072f0a03a6980ed57c831e88a3920d17f0f00bd64e2acb978223c0cee6c3da67");
  assert.equal(previous.source.url, "http://ld.nssu-athletic.com/uploads/2025/2025-11-29_result.pdf");
  assert.equal(november.meetId, "nssu-334");
  assert.equal(november.date, "2026-11-28");
  assert.equal(november.event, "5000m");
  assert.equal(november.heat, 9);
  assert.equal(november.timeOriginal, "14:58.76");
  assert.equal(november.timeMilliseconds, 898760);
  assert.equal(november.source.pointer, "/pdf/page/5/line/15/slot/1");
  assert.equal(november.source.sha256, "b6c1df7369428eeb003dc6741cbb5304ebd9fdfda01a7f3591ffae54fc8f0416");
  assert.equal(november.source.url, "http://ld.nssu-athletic.com/uploads/2026/2026-11-28_result.pdf");
  assert.equal(finish.meetId, "nssu-328042526");
  assert.equal(finish.date, "2026-04-26");
  assert.equal(finish.event, "5000m");
  assert.equal(finish.timeOriginal, "14:56.20");
  assert.equal(finish.timeMilliseconds, 896200);
  assert.equal(finish.source.pointer, "/ResultInfo/1/6/ResultList/6");
  assert.equal(finish.source.sha256, "de199487b9a45cd2d03e6130a8d586d4b483e9cff162ccdf3b9a18d5ead96a65");
  assert.equal(finish.source.url, "https://nittai-honbu.pecori.jp/nittai-result/328042526/shtml/result/track/20260426_2-5-6-0-20-3-3-0-5_ResultTrackA.json?a=1796973928944");
  const [pending] = athleteDirectoryRows(database, searchAthleteDirectory(database, "石橋楽人"));
  assert.deepEqual(pending.roster, ["中央学院大 · 官方名册 · 2026 · 角色待确认"]);
  const [entrant] = athleteDirectoryRows(database, searchAthleteDirectory(database, "オンディソエズラ"));
  assert.deepEqual(entrant.roster, ["関東学院大学 · 箱根预选赛报名 · 2026"]);
});

test("distinct roster seasons stay separate without turning duplicates or unknown schools into claims", () => {
  const [athlete] = searchAthleteDirectory(database, "阿知和優汰");
  const profile = roster.profiles.find(row => row.athleteId === athlete.id)!;
  const [source] = profile.identitySources;
  const profiles = [{ ...profile, identitySources: [
    { ...source, season: 2026 },
    { ...source, season: 2024 },
    { ...source, season: 2024 },
    { ...source, universityId: "missing" },
  ] }];
  const [row] = athleteDirectoryRows(database, [athlete], { profiles });
  assert.deepEqual(row.roster, ["日本体育大 · 官方名册 · 2026", "日本体育大 · 官方名册 · 2024"]);
});

test("count valid ordinary finishes, excluding other IDs, invalid times and non-finishers", () => {
  const [athlete] = searchAthleteDirectory(database, "阿知和優汰");
  const valid = { athleteId: athlete.id, status: "finished", timeMilliseconds: 840000 };
  const performances = [
    valid,
    { ...valid, timeMilliseconds: 850000 },
    { ...valid, athleteId: "someone-else" },
    ...["did-not-start", "did-not-finish", "disqualified", "reference"].map(status => ({ ...valid, status })),
    ...[null, 0, -1, 123.4, Infinity, NaN].map(timeMilliseconds => ({ ...valid, timeMilliseconds })),
  ];
  const [row] = athleteDirectoryRows(database, [athlete], { performances });
  assert.equal(row.finishedCount, 2);
});

test("page enrichment preserves input order and counts match eligible formal results by ID", async () => {
  const catalog = await getRepository().catalog();
  const athletes = searchAthleteDirectory(catalog, "").reverse();
  const rows = athleteDirectoryRows(catalog, athletes);
  assert.deepEqual(rows.map(r => r.athlete.id), athletes.map(a => a.id));
  const expected = new Map<string, number>();
  for (const result of performance.results) {
    if (knownBests([result]).length) {
      const id = canonicalAthleteId(result.athleteId);
      expected.set(id, (expected.get(id) ?? 0) + 1);
    }
  }
  for (const row of rows) {
    assert.equal(row.finishedCount, expected.get(row.athlete.id) ?? 0, row.athlete.id);
  }
  assert.deepEqual(athleteDirectoryRows(database, []), []);
});
