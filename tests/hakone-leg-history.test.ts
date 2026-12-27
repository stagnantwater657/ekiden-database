import assert from "node:assert/strict";
import test from "node:test";
import { hakoneLegHistory } from "../lib/hakone-leg-history.ts";
import { officialSectionRecords } from "../lib/race-profile.ts";
import { getRepository } from "../lib/repository.ts";

const db = await getRepository().catalog();
const legs = Array.from({ length: 10 }, (_, index) => hakoneLegHistory(db, index + 1)!);
const year = (leg: number, year: number) => legs[leg - 1].years.find((y) => y.edition.year === year)!;

test("all ten legs retain the official record, provenance and only directly linked grades", () => {
  assert.deepEqual(legs.map((leg) => leg.records[0].timeSeconds),
    [3628, 3909, 3565, 3600, 4036, 3407, 3643, 3825, 4035, 4051]);
  assert.deepEqual(legs.map((leg) => leg.records[0].grade),
    ["4", "4", null, null, "4", "4", "3", "4", null, "4"]);
  for (const leg of legs) {
    assert.equal(leg.records.length, 1);
    const [record] = leg.records;
    assert.equal(record.courseEditionId, leg.latest.id);
    assert.equal(record.distanceKm, leg.distanceKm);
    assert.equal(record.source?.id, "ntv-hakone-current-records-102");
    assert.equal(record.source?.url, "https://www.ntv.co.jp/hakone/record/");
    assert.ok(record.locator);
    if (record.resultId) {
      const start = year(leg.sectionNumber, record.year).runners.find((r) => r.id === record.resultId)!;
      assert.equal(record.athleteId, start.athlete.id);
      assert.equal(record.universityId, start.entry.universityId);
    } else {
      assert.equal(record.athleteId, null);
      assert.equal(record.editionId, null);
    }
  }
  assert.equal(legs[1].records[0].athleteId, "athlete-aj24-06-3");
  assert.equal(legs[2].records[0].holderName, "イェゴン ヴィンセント");
});

test("all editions stay in descending order with the correct per-leg comparison window", () => {
  for (const [index, first] of [55, 59, 55, 93, 93, 91, 62, 55, 59, 75].entries()) {
    const leg = legs[index];
    assert.equal(leg.firstEligibleEdition, first);
    assert.equal(leg.years.length, 102);
    for (const [i, row] of leg.years.entries()) {
      assert.equal(row.edition.number, 102 - i);
      assert.equal(row.section.number, index + 1);
      assert.equal(row.comparable, row.edition.number >= first);
      assert.ok(row.runners.every((r) => r.source.id === r.sourceId &&
        r.edition.id === row.edition.id && r.section.id === row.section.id));
    }
  }
  assert.equal(year(1, 1920).runners[0].athlete.name, "山下 馬之介");
  assert.equal(year(1, 1920).runners[0].honors, null);
  assert.equal(year(4, 2016).comparable, false);
  assert.equal(year(4, 2017).comparable, true);
});

test("official ties extend through third place, with gaps measured against the leg winner", () => {
  const tied = year(7, 2023);
  assert.deepEqual(tied.runners.map((r) => [r.rank, r.gapSeconds]), [[1, 0], [1, 0], [3, 21]]);
  assert.equal(tied.leadSeconds, 0);
  const thirds = year(8, 1996);
  assert.deepEqual(thirds.runners.map((r) => r.rank), [1, 2, 3, 3, 3]);
  assert.equal(thirds.leadSeconds, 112);
  const first = year(1, 2026);
  assert.deepEqual(first.runners.map((r) => r.gapSeconds), [0, 9, 15]);
  assert.equal(first.runners[1].honors?.sectionRecord, true);
  assert.equal(first.runners[1].honors?.sectionAward, false);
  assert.equal(first.runners[2].honors, null);
});

test("official individual places survive incomplete team standings, without promoting references", () => {
  assert.equal(year(7, 2008).runners[0].entry.status, "did-not-finish");
  assert.equal(year(4, 1938).runners[0].entry.status, "unknown");
  const selection = year(6, 2009).runners[2];
  assert.equal(selection.team.kind, "association-selection");
  assert.equal(selection.entry.rankingEligibility, "official");
  const referenceFirst = year(5, 2004);
  assert.deepEqual(referenceFirst.runners.map((r) => [r.rank, r.gapSeconds]), [[2, null], [3, null]]);
  assert.equal(referenceFirst.leadSeconds, null);
  assert.deepEqual(year(9, 1920).runners.map((r) => r.rank), [1, 3]);
  assert.equal(year(9, 1920).leadSeconds, null);
  assert.deepEqual(year(4, 1924).runners, []);
  assert.deepEqual(year(8, 1924).runners, []);
});

test("a course change or missing record never falls back to a sample minimum, and co-holders survive", () => {
  for (const leg of [0, 1.5, 11]) assert.equal(hakoneLegHistory(db, leg), null);
  const record = officialSectionRecords.find((r) => r.raceId === "hakone" && r.sectionNumber === 5)!;
  const other = { ...record, id: "co-holder", holderName: "Synthetic", athleteId: null, resultId: null };
  const both = hakoneLegHistory(db, 5, [record, other])!;
  assert.deepEqual(both.records.map((r) => [r.holderName, r.grade]), [["黒田 朝日", "4"], ["Synthetic", null]]);
  assert.deepEqual(hakoneLegHistory(db, 5, [])!.records, []);
  const changed = { ...db, sections: db.sections.map((s) =>
    s.editionId === "hakone-2026" && s.number === 5 ? { ...s, distanceKm: 21 } : s) };
  const updated = hakoneLegHistory(changed, 5)!;
  assert.deepEqual(updated.records, []);
  assert.equal(updated.years[1].comparable, false);
});

test("equal times preserve distinct printed ranks and never promote unranked or invalid splits", () => {
  const rows = db.results.filter((r) => r.sectionId === "hk26-s1");
  const winner = rows.find((r) => r.rank === 1)!;
  const second = rows.find((r) => r.rank === 2)!;
  const results = [
    { ...winner, id: "unranked", rank: null },
    { ...winner, id: "invalid", timeSeconds: 0 },
    { ...winner, id: "reference", status: "reference" as const },
    { ...second, timeSeconds: winner.timeSeconds },
    { ...winner, status: undefined },
  ];
  const before = structuredClone(results);
  const latest = hakoneLegHistory({ ...db, results }, 1)!.years[0];
  assert.deepEqual(latest.runners.map((r) => r.rank), [1, 2]);
  assert.equal(latest.runners[0].status, undefined);
  assert.equal(latest.leadSeconds, 0);
  assert.deepEqual(results, before);
});
