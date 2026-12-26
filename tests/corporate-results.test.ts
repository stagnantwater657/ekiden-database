import assert from "node:assert/strict";
import test from "node:test";
import { database } from "../data/index.ts";
import store from "../data/performances/corporate-results.json" with { type: "json" };
import { canonicalAthleteId, mergedCatalog } from "../lib/athlete-merges.ts";
import { knownBests } from "../lib/best-performances.ts";
import { corporatePerformances, corporateTeams, indexCorporateResults } from "../lib/corporate-results.ts";
import { normalizeName } from "../lib/identity.ts";
import { ordinaryResultsStore } from "../lib/ordinary-data.ts";
import { performanceBests } from "../lib/performance-bests.ts";
import { universityFinishers } from "../lib/performance-results.ts";
import { additions, officialRosterRole } from "../lib/roster-registry.ts";

const source = { url: "https://example.org/results", sha256: "a".repeat(64), pointer: "p.1" };
const race = { date: "2026-04-01", meetName: "Meet", event: "5000m", time: "13:30.10",
  rank: 1, heat: "A", rankScope: "group", indoor: false, source };
const group = { athleteId: "athlete-test", name: "Test", universityId: "school", team: "Team A",
  profile: { ...source, url: "https://example.org/profile" }, results: [race] };
const replay = (...groups: unknown[]) => indexCorporateResults({ schemaVersion: 1, groups }).get(group.athleteId)!;

test("invalid results, unreviewed fields and missing evidence fail at import", () => {
  assert.throws(() => indexCorporateResults({ schemaVersion: 2, groups: [group] }));
  for (const change of [{ athleteId: "?" }, { team: " " }, { universityId: "" }, { name: null }, { results: [] },
    { profile: { ...source, url: "http://example.org/card" } }, { profile: { ...source, sha256: "a" } }])
    assert.throws(() => replay({ ...group, ...change }));
  for (const change of [{ date: "2026-02-29" }, { meetName: "" }, { event: "5000mW" },
    { time: "13:30.1" }, { time: "13:30.10N" }, { time: "27:05.92" }, { status: "DNF" },
    { rank: 0 }, { rank: 1.5 }, { rankScope: "split" }, { heat: 1 }, { indoor: "false" },
    { event: "marathon", time: "2:05:12", indoor: true }, { representedBy: "" }, { universityId: "school" },
    { source: { ...source, sha256: "g".repeat(64) } }, { source: { ...source, pointer: " " } },
    { source: { ...source, url: "http://example.org/result" } }])
    assert.throws(() => replay({ ...group, results: [{ ...race, ...change }] }), JSON.stringify(change));
});

test("a correction keeps the finish ID across teams while distinct heats remain separate", () => {
  const correction = { ...group, team: "Team B", results: [{ ...race, time: "13:30.08" }] };
  assert.equal(replay(group).results[0].id, replay(correction).results[0].id);
  assert.throws(() => replay(group, correction), /Duplicate corporate finish/);
  assert.throws(() => replay({ ...group, results: [race, race] }), /Duplicate corporate finish/);
  const card = replay({ ...group, results: [race, { ...race, heat: "B", representedBy: "日本代表" }] });
  assert.deepEqual(card.teams, ["Team A"]);
  assert.deepEqual(card.results.map(r => r.observedAffiliation), ["Team A", "日本代表"]);
  assert.notEqual(card.results[0].id, card.results[1].id);
  assert.equal(performanceBests(group.athleteId, card.results, [], race.date)[0].best.length, 2);
});

test("all six distances preserve clock precision and unknown track specifications", () => {
  const times = { "1500m": "3:40.23", "3000m": "7:55.00", "5000m": race.time,
    "10000m": "27:05.92", "half-marathon": "1:02:03", marathon: "2:05:12" };
  const results = Object.entries(times).map(([event, time]) => ({ ...race, event, time, indoor: null }));
  const series = performanceBests(group.athleteId, replay({ ...group, results }).results, [], race.date);
  assert.deepEqual(Object.fromEntries(series.map(s => [s.event, s.best[0].time])), times);
  for (const s of series) assert.equal(s.spec, s.event.endsWith("marathon") ? "road" : "unknown");
});

test("each team profile matches one reviewed same-school card and leaves university totals intact", () => {
  const db = mergedCatalog(database);
  const athletes = new Map(db.athletes.map(a => [a.id, a]));
  const entries = new Map(db.entries.map(e => [e.id, e.universityId]));
  const holds = new Set(db.identities.filter(d => d.status === "needs-review").map(d => d.athleteId));
  const names = new Map<string, Set<string>>();
  const key = (school: string, name: string) => school + "|" +
    normalizeName(name).replace(/濵/g, "濱").replace(/・/g, "");
  function link(id: string, school?: string | null) {
    const athlete = athletes.get(canonicalAthleteId(id));
    if (!athlete || !school) return;
    for (const name of [athlete.name, ...athlete.aliases ?? []]) {
      const k = key(school, name);
      names.set(k, (names.get(k) ?? new Set<string>()).add(athlete.id));
    }
  }
  for (const p of additions.profiles) for (const s of p.identitySources) link(p.athleteId, s.universityId);
  for (const r of db.results) if (r.athleteId) link(r.athleteId, r.representingUniversityId ?? entries.get(r.entryId));
  const counts = new Map<string, number>();
  for (const r of ordinaryResultsStore.results) {
    link(r.athleteId, r.universityId);
    const k = r.universityId + "|" + canonicalAthleteId(r.athleteId);
    if (r.status === "finished" && Number.isSafeInteger(r.timeMilliseconds) && r.timeMilliseconds > 0)
      counts.set(k, (counts.get(k) ?? 0) + 1);
  }
  for (const { athleteId, universityId, name, team } of store.groups) {
    assert.deepEqual(names.get(key(universityId, name)), new Set([athleteId]), name);
    assert.ok(!holds.has(athleteId) && !officialRosterRole(athleteId), athleteId);
    assert.ok(corporateTeams(athleteId).includes(team));
    assert.ok(corporatePerformances(athleteId).every(r => r.observedAffiliation && !("universityId" in r)));
    const total = universityFinishers(universityId).find(r => r.id === athleteId)?.finishes ?? 0;
    assert.equal(total, counts.get(universityId + "|" + athleteId) ?? 0);
  }
});

test("corporate history is read-only, newest first and contributes to sample bests only", () => {
  const suzuki = "athlete-aj23-01-7";
  const rows = corporatePerformances(suzuki);
  assert.equal(rows.length, 13);
  assert.equal(rows.filter(r => r.event === "10000m").length, 8);
  assert.equal(rows.filter(r => r.event === "5000m").length, 5);
  assert.ok(rows.every((r, i) => !i || rows[i - 1].date >= r.date));
  assert.ok(knownBests(rows).every(b => !b.verifiedPB));
  const series = performanceBests(suzuki, rows, [], rows[0].date);
  assert.ok(series.some(s => s.event === "10000m" && s.best[0].time === "27:05.92"));
  const nishikawa = "athlete-iz19-03-1";
  const runs = corporatePerformances(nishikawa);
  const indoor = performanceBests(nishikawa, runs, [], runs[0].date)
    .find(s => s.spec === "indoor" && s.event === "5000m");
  assert.equal(indoor?.best[0].time, "13:26.63");
  const teams = [...corporateTeams(suzuki)];
  rows[0].source.pointer = "";
  corporateTeams(suzuki).pop();
  assert.ok(corporatePerformances(suzuki)[0].source.pointer);
  assert.deepEqual(corporateTeams(suzuki), teams);
  assert.deepEqual(corporatePerformances("missing"), []);
  assert.deepEqual(corporateTeams("missing"), []);
});

test("a registered HTTP result cannot be reused with another page, date, digest or event", () => {
  const example = store.groups.map(g => g.results.find(r => r.source.url.startsWith("http:"))).find(r => r !== undefined)!;
  assert.equal(replay({ ...group, results: [example] }).results.length, 1);
  for (const change of [{ date: "2019-11-01" }, { meetName: "Another meet" }, { event: "1500m" },
    { source: { ...example.source, pointer: "/pdf/page/9999/row/1" } },
    { source: { ...example.source, sha256: "b".repeat(64) } }])
    assert.throws(() => replay({ ...group, results: [{ ...example, ...change }] }));
});

test("retain the race-day team, separate starts and overseas indoor performances", () => {
  const akasaki = corporatePerformances("athlete-iz19-11-1");
  assert.equal(akasaki.find(r => r.date === "2022-07-13")?.observedAffiliation, "九電工");
  assert.ok(akasaki.some(r => r.observedAffiliation === "クラフティア"));
  const starts = corporatePerformances("athlete-aj24-08-2").filter(r => r.date === "2026-04-18");
  assert.deepEqual(starts.map(r => r.heat).sort(), ["3", "5"]);
  const id = "athlete-db48adae-046a-5a71-a0bf-a858e40866f4";
  const series = performanceBests(id, corporatePerformances(id), [], "2026-12-27");
  const indoor = series.find(s => s.event === "3000m" && s.spec === "indoor");
  assert.equal(indoor?.years[2026][0].time, "7:48.82");
  assert.equal(indoor?.seasons[2025][0].time, "7:48.82");
  assert.equal(series.find(s => s.event === "3000m" && s.spec === "outdoor")?.best[0].time, "7:38.98");
});

test("keep printed heat numbers independent from page numbers and timed starts", () => {
  const corporate = [...new Set(store.groups.map(g => g.athleteId))].flatMap(corporatePerformances);
  const golden = corporate.filter(r => r.source.url === "https://goldengames.jp/result/2026result.pdf");
  assert.ok(golden.length > 0);
  for (const r of golden) {
    assert.equal(r.heat, r.source.pointer.match(/(\d+)組/)?.[1]);
    assert.equal(r.rankScope, "group");
  }
  const ten = corporate.filter(r => r.meetName.startsWith("THE TEN 2025"));
  assert.deepEqual(ten.map(r => r.rank).sort(), [5, 9]);
  assert.ok(ten.every(r => r.rankScope === "group" && r.heat === "20:00"));
});
