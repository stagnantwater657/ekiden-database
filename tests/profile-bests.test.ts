import assert from "node:assert/strict";
import test from "node:test";
import { database } from "../data/index.ts";
import external from "../data/rosters/pb-declarations.json" with { type: "json" };
import races from "../data/performances/results.json" with { type: "json" };
import { canonicalAthleteId, mergedCatalog } from "../lib/athlete-merges.ts";
import { athleteArchive } from "../lib/profiles.ts";
import { additions, officialRosterRole } from "../lib/roster-registry.ts";
import { normalizeName } from "../lib/identity.ts";
import { parseSchoolClaim, parseTime } from "../lib/pb-marks.ts";
import { performanceBests } from "../lib/performance-bests.ts";
import { indexDeclarations, profileBests, type Sheet } from "../lib/profile-bests.ts";

const db = mergedCatalog(database);
const sheets = external.sources as Sheet[];
const profile = (id: string) => athleteArchive(db, id)!;
const slot = (id: string, event: string) => profileBests(profile(id)).find(r => r.event === event)!;
const claim = (field: string, raw: string, verification = "official_pb_claim_only") =>
  parseSchoolClaim({ field, raw, verification, date: "2026-12-07" });

test("school marks require an explicit best label and an exact event, even on legacy data", () => {
  for (const raw of ["3000mW：13分59秒22", "3000m SC：9分29秒45", "3000mSC 9:29.45",
    "3000m：8分15秒77 室内", "3000m：8分15秒77 参考", "3000m：8分15秒77、5000m：14分15秒77"])
    assert.equal(claim("3000m", raw), null);
  assert.equal(claim("5000m", "5km: 13:44.00"), null);
  assert.equal(claim("10000m", "5000m: 28:44.00"), null);
  assert.equal(claim("half", "ハーフマラソン競歩：1時間44分24秒"), null);
  assert.equal(claim("5000m", "5000m 13:47.73", "official_profile_mark_only"), null);
  assert.equal(claim("5000m", "13:47.73"), null);
  assert.equal(claim("unlabelled_pb", "14'38\"09/30'47\"79"), null);
});

test("Japanese times preserve event and precision and do not confuse high school marks or observation dates", () => {
  assert.equal(claim("5000m", "5000m: 13'40\"12（高校: 14'14\"85）")?.time, "13:40.12");
  assert.equal(claim("half", "ハーフマラソン　59’49”")?.time, "59:49");
  assert.equal(claim("other_マラソン", "マラソン：2時間07分34秒")?.time, "2:07:34");
  assert.equal(claim("1500m", "1500m/3:43.91[2025.7.13/2026.7.18]")?.achievedOn, undefined);
  assert.equal(claim("3000m", "3000m/7:59.93[2026.3.26]")?.achievedOn, "2026-03-26");
  assert.equal(claim("10000m", "10000m-28.07.36")?.time, "28:07.36");
  assert.equal(claim("5000m", "5000m：13分38秒67")?.achievedOn, undefined);
  for (const raw of ["14:23.1", "14:60.12", "14:05.12N", "1:01:22", "00:00.00"])
    assert.equal(parseTime("5000m", raw), null);
});

test("each declaration still resolves to the unique same-school card, independent of a selection team", () => {
  const names = new Map<string, Set<string>>();
  const athletes = new Map(db.athletes.map(a => [a.id, a]));
  const key = (name: string, school: string) => school + "|" +
    normalizeName(name).replace(/濵/g, "濱").replace(/・/g, "");
  function link(id: string, school?: string | null) {
    const athlete = athletes.get(canonicalAthleteId(id));
    if (!school || !athlete) return;
    for (const name of [athlete.name, ...athlete.aliases ?? []]) {
      const k = key(name, school);
      const matches = names.get(k) ?? new Set<string>();
      names.set(k, matches.add(athlete.id));
    }
  }
  for (const p of additions.profiles) for (const s of p.identitySources) link(p.athleteId, s.universityId);
  for (const r of races.results) link(r.athleteId, r.universityId);
  for (const r of db.results) if (r.athleteId)
    link(r.athleteId, r.representingUniversityId ?? db.entries.find(e => e.id === r.entryId)?.universityId);
  const uncertain = new Set(db.identities.filter(d => d.status === "needs-review").map(d => d.athleteId));
  for (const sheet of sheets) {
    assert.equal(new URL(sheet.url).protocol, "https:");
    const ids = new Set<string>();
    for (const row of sheet.rows) {
      assert.deepEqual(names.get(key(row.name, row.universityId)), new Set([row.athleteId]), row.name);
      assert.ok(!uncertain.has(row.athleteId) && !officialRosterRole(row.athleteId));
      assert.ok(!ids.has(row.athleteId));
      ids.add(row.athleteId);
    }
  }
});

test("replay is deterministic, invalid labels, duplicate records, altered times and evidence fail closed", () => {
  assert.deepEqual(indexDeclarations(sheets), indexDeclarations(sheets));
  const original = sheets.find(s => s.rows.some(r => r.corroboration))!;
  assert.throws(() => indexDeclarations([original, original]), /duplicate/);
  assert.throws(() => indexDeclarations([{...original, kind: "qualifying-time"}]));
  assert.throws(() => indexDeclarations([{...original, sha256: ""}]));
  const modified = structuredClone(original);
  const row = modified.rows.find(r => r.corroboration)!;
  row.marks[Object.keys(row.corroboration!)[0]] = "10:00.00";
  assert.throws(() => indexDeclarations([modified]));
  assert.throws(() => indexDeclarations([{...original, rows: [{...row, marks: {"3000mSC":"9:01.00"}}]}]));
});

test("four later official marks retain the original verified record and bind to separate evidence", () => {
  for (const [id,event,time,old] of [
    ["athlete-aj24-04-4","half-marathon","1:00:29","1:00:46"],
    ["athlete-aj24-08-6","10000m","27:30.33","27:52.09"],
    ["athlete-aj25-04-2","10000m","27:44.33","27:52.43"],
    ["athlete-aj24-12-1","10000m","27:52.18","27:52.38"],
  ]) {
    const best = slot(id,event).best!;
    assert.equal(best.kind, "official");
    assert.equal(best.time,time);
    assert.equal(best.earlier?.kind,"verified");
    assert.equal(best.earlier?.time,old);
    assert.ok(best.resultUrl && best.url !== best.resultUrl);
  }
});

test("overseas indoor PB stays in its own slot and ambiguous declarations do not replace a mark", () => {
  const id = "athlete-aj25-02-7";
  assert.equal(slot(id,"3000m").indoor?.time, "7:42.56");
  assert.equal(slot(id,"5000m").best, null);
  assert.equal(slot(id,"5000m").indoor?.kind,"verified");
  assert.equal(slot(id,"half-marathon").absent,true);
  assert.equal(slot("athlete-hk25-16-5","5000m").best,null);
  assert.equal(slot("athlete-aj24-06-3","3000m").best?.time,"7:42.44");
  assert.equal(slot("athlete-aj24-03-4","marathon").best?.time,"2:06:05");
  assert.equal(slot("athlete-aj26-23-1","1500m").best?.time,"3:41.78");
});

test("ordinary-only, role and unresolved identity holds remain empty", () => {
  const id = "athlete-fa3c48b1-0c9d-5d3b-9118-36e1ef8c433a";
  assert.ok(races.results.some(r => r.athleteId === id && r.status === "finished"));
  assert.ok(profileBests(profile(id)).every(s => !s.best && !s.indoor));
  const athlete = profile("athlete-aj26-03-1");
  assert.equal(profileBests(athlete)[2].best?.time, "13:47.73");
  assert.ok(profileBests({...athlete, needsReview:true}).every(s => !s.best && !s.indoor));
});

test("season stats require a result, not a roster timestamp, and never write back into PB", () => {
  const id = "athlete-aj25-02-7";
  const published = profileBests(profile(id));
  const indoor = performanceBests(id, [], [], "2026-12-26", published)
    .find(row => row.event === "5000m" && row.spec === "indoor")!;
  assert.equal(indoor.seasons[2023][0].time, "13:09.45");
  assert.equal(indoor.years[2024][0].date, "2024-01-26");
  assert.equal(indoor.seasons[2024], undefined);
  const schoolId = "athlete-aj26-03-1";
  const official = profileBests(profile(schoolId));
  const before = structuredClone(official);
  const rows = races.results.filter(r => r.athleteId === schoolId);
  const stats = performanceBests(schoolId, rows, [], "2026-12-26", official);
  assert.equal(stats.find(r => r.event === "5000m")!.best[0].time, "13:49.89");
  assert.equal(stats.find(r => r.event === "1500m"), undefined);
  assert.equal(official.find(r => r.event === "5000m")!.best?.time, "13:47.73");
  assert.deepEqual(official, before);
});

test("race details link to the supporting official page without replacing the PB declaration", () => {
  const id = "athlete-aj23-15-2";
  const official = profileBests(profile(id));
  const pb = slot(id, "3000m").best!;
  const series = performanceBests(id, [], [], "2026-12-26", official).find(s => s.event === "3000m")!;
  assert.equal(pb.time, "7:57.25");
  assert.match(pb.url, /sports\.jp\.fujitsu\.com/);
  for (const mark of [series.best[0], series.years[2024][0], series.seasons[2023][0]]) {
    assert.equal(mark.url, pb.resultUrl);
    assert.match(mark.url, /\.pdf#page=7$/);
    assert.equal(mark.locator, "p.7 M-3000m 決勝 6058 1位");
  }
});

test("undated team PBs have no inferred year and exclude unofficial, road and steeplechase marks", () => {
  const id = "athlete-0092dc99-caaf-5743-a03e-9c4c8de2dff9";
  const published = profileBests(profile(id));
  assert.equal(slot(id, "1500m").best?.time, "4:00.77");
  assert.equal(slot(id, "3000m").best, null);
  assert.equal(slot(id, "half-marathon").best, null);
  assert.equal(slot(id, "10000m").best?.time, "28:50.30");
  assert.equal(performanceBests(id, [], [], "2026-12-27", published).length, 0);
  const kujima = "athlete-6741163e-5391-5ad8-b987-dfeb0ae05058";
  assert.equal(slot(kujima, "3000m").best?.time, "8:35.79");
  assert.equal(slot(kujima, "half-marathon").best?.time, "1:04:23");
});

test("dated team declarations alone do not create a race, and half and full stay distinct", () => {
  const kojima = "athlete-0405867c-738b-5b82-bbc7-59704fb2ff0f";
  const pb = slot(kojima, "10000m").best!;
  assert.equal(pb.time, "28:55.42");
  assert.equal(pb.achievedOn, "2020-10-25");
  assert.equal(pb.resultUrl, undefined);
  assert.deepEqual(performanceBests(kojima, [], [], "2026-12-27", profileBests(profile(kojima))), []);
  const shimatsu = "athlete-16caf062-bb17-5cd2-b024-675722d0696a";
  assert.equal(slot(shimatsu, "half-marathon").best?.time, "1:01:03");
  assert.equal(slot(shimatsu, "marathon").best?.time, "2:18:28");
});

test("each JAAF PB points to the race and season specific to its distance", () => {
  const id = "athlete-iz19-05-3";
  const published = profileBests(profile(id));
  const series = performanceBests(id, [], [], "2026-12-27", published);
  const ten = series.find(s => s.event === "10000m")!;
  const five = series.find(s => s.event === "5000m")!;
  assert.equal(ten.seasons[2023][0].time, "27:13.04");
  assert.equal(ten.years[2023][0].date, "2023-12-10");
  assert.match(ten.best[0].url, /1749-7\.pdf#page=4$/);
  assert.equal(five.seasons[2026][0].time, "13:24.97");
  assert.equal(five.years[2026][0].date, "2026-05-04");
  assert.match(five.best[0].url, /goldengames\.jp\/result\/2026result\.pdf#page=1$/);
});

test("a published PB corroborated by an archived race is a single performance", () => {
  const id = "athlete-aj24-03-4";
  const runs = races.results.filter(r => r.athleteId === id);
  const rows = performanceBests(id, runs, [], "2026-12-26", profileBests(profile(id)));
  const marathon = rows.find(r => r.event === "marathon")!;
  assert.equal(marathon.best.length, 1);
  assert.equal(marathon.best[0].time, "2:06:05");
  assert.equal(marathon.seasons[2024][0].date, "2025-02-24");
  assert.equal(marathon.years[2026][0].time, "2:07:03");
  assert.equal(marathon.seasons[2026], undefined);
});
