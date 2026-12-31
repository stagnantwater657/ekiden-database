import assert from "node:assert/strict";
import test from "node:test";
import { canCompareAthlete, compareAthletes } from "../lib/compare-athletes.ts";
import { ordinaryResultsStore } from "../lib/ordinary-data.ts";
import { publishedAthleteId, publishedAthletes } from "../lib/published-cards.ts";
import { getRepository } from "../lib/repository.ts";

const db = await getRepository().catalog();
const day = "2026-12-30";
const card = (left: string) => compareAthletes(db, { left }, day).left;
const search = (q: string, page = 1) =>
  compareAthletes(db, { q, pick: "left", page: String(page) }, day).search!;

function includesAthlete(q: string, id: string) {
  for (let page = 1; ; page++) {
    const result = search(q, page);
    if (result.rows.some(row => row.id === id)) return true;
    if (page >= result.pages) return false;
  }
}

test("old links resolve to one published athlete and unavailable cards stay out of the picker", () => {
  const old = "athlete-aj19-13-1";
  const primary = publishedAthleteId(db, old);
  assert.notEqual(primary, old);
  assert.equal(canCompareAthlete(db, old), true);
  assert.equal(canCompareAthlete(db, "missing"), false);
  assert.equal(canCompareAthlete(db, "athlete-aj26-17-4"), false);
  assert.deepEqual(card(old), card(primary));
  assert.deepEqual(search("山谷昌也").rows.map(row => row.id), [primary]);
  const opposite = compareAthletes(db, { right: old, pick: "left", q: "山谷昌也" }, day);
  assert.equal(opposite.right.id, primary);
  assert.equal(opposite.search?.total, 0);
  // The opposite side is the only eligible athlete omitted from an empty search.
  assert.equal(search("").total + 1, publishedAthletes(db).filter(a => canCompareAthlete(db, a.id)).length);
});

test("selection entries are searchable by both their team and separately documented university", () => {
  const runners = search("关东学生联合").rows;
  assert.equal(runners.length, 16);
  for (const row of runners) {
    const race = ordinaryResultsStore.results.find(r => r.athleteId === row.id)!;
    const school = db.universities.find(u => u.id === race.universityId)!.name;
    assert.equal(row.entryTeam, "关东学生联合");
    assert.ok(!row.schools.includes(row.entryTeam));
    assert.ok(includesAthlete(school, row.id), row.name);
  }
  const sano = card("athlete-hk26-21-10");
  assert.equal(sano.school, "武蔵野学院大学");
  assert.equal(sano.entryTeam, "关东学生联合");
  assert.ok(sano.entryTimes?.length);
});

test("transfers retain both schools and select the most recent race affiliation", () => {
  for (const [id, earlier, later] of [
    ["athlete-aj24-04-2", "東海大", "創価大"],
    ["athlete-66d8f730-4d44-5d61-9017-79b203b2077a", "東京理科大学", "東京大"],
  ]) {
    assert.deepEqual(card(id).schools, [earlier, later]);
    assert.equal(card(id).school, later);
    assert.ok(includesAthlete(earlier, id));
    assert.ok(includesAthlete(later, id));
  }
});

test("entry spelling is searchable without replacing the archive name", () => {
  const id = "athlete-aj24-13-4";
  assert.equal(card(id).name, "濱中尊");
  assert.equal(card(id).entryName, "濵中尊");
  for (const q of ["濵中尊", "濱中尊"]) assert.ok(includesAthlete(q, id));
});

test("ranked individual finishes count after a team withdrawal, including past courses", () => {
  const pair = compareAthletes(db, { left: "athlete-history-hk-5547", right: "athlete-history-hk-5658" }, day);
  const meeting = [pair.left, pair.right].map(runner => runner.legs.find(leg => leg.sectionId === "hakone-2008-s7")!);
  assert.deepEqual(meeting.map(leg => [leg.time, leg.rank]), [["1:02:35", 1], ["1:04:14", 2]]);
  const earlier = "athlete-history-hk-5132";
  const leg = card(earlier).legs.find(leg => leg.sectionId === "all-japan-2003-s1")!;
  assert.deepEqual([leg.time, leg.rank], ["44:47", 11]);
  assert.ok(!compareAthletes(db, { left: earlier }, "2003-11-01").left.legs.some(r => r.sectionId === leg.sectionId));
  assert.ok(!card("athlete-history-hk-743").legs.some(r => r.sectionId === "hakone-1938-s1"));
});

test("section record ties remain distinct from new records, awards and equal ranks", () => {
  for (const [id, section] of [
    ["athlete-iz19-04-6", "aj19-s6"],
    ["athlete-49f9961d-cd3b-5bcc-bc2c-ebc4c376d4aa", "aj20-s1"],
    ["athlete-aj24-08-6", "aj25-s2"],
    ["athlete-aj25-11-5", "iz26-s3"],
  ]) {
    const leg = card(id).legs.find(row => row.sectionId === section)!;
    assert.equal(leg.recordTie, true);
    assert.equal(leg.record, false);
    assert.equal(leg.award, section === "aj25-s2");
  }
});
