import assert from "node:assert/strict";
import test from "node:test";
import { hakoneLegHistory, raceLegHistory } from "../lib/hakone-leg-history.ts";
import { officialSectionRecords } from "../lib/race-profile.ts";
import { getRepository } from "../lib/repository.ts";
import { sectionLeaders } from "../lib/section-leaders.ts";

const db = await getRepository().catalog();
const legs = Array.from({ length: 10 }, (_, index) => hakoneLegHistory(db, index + 1)!);
const year = (leg: number, year: number) => legs[leg - 1].years.find((y) => y.edition.year === year)!;

test("all ten legs retain the official record, provenance and only directly linked grades", () => {
  assert.deepEqual(legs.map((leg) => leg.records[0].timeSeconds),
    [3628, 3909, 3565, 3600, 4036, 3407, 3643, 3825, 4035, 4051]);
  assert.deepEqual(legs.map((leg) => leg.records[0].grade),
    ["4", "4", "1", "4", "4", "4", "3", "4", "3", "4"]);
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
  assert.equal(year(1, 1920).runners[0].honors?.sectionAward, true);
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

const allJapan = Array.from({ length: 8 }, (_, i) => raceLegHistory(db, "all-japan", i + 1)!);
const izumo = Array.from({ length: 6 }, (_, i) => raceLegHistory(db, "izumo", i + 1)!);

test("each guide keeps its own editions, course records and comparable years", () => {
  assert.deepEqual(raceLegHistory(db, "hakone", 1), legs[0]);
  for (const [raceId, histories, sourceId, count] of [
    ["all-japan", allJapan, "iuau-aj26-results", 25],
    ["izumo", izumo, "iuau-iz26-results", 24],
  ] as const) {
    for (const [i, leg] of histories.entries()) {
      assert.equal(leg.raceId, raceId);
      assert.equal(leg.latest.id, raceId + "-2026");
      assert.equal(leg.firstEligibleEdition, null);
      assert.equal(leg.years.length, count);
      assert.ok(leg.records.length > 0);
      for (const record of leg.records) {
        assert.equal(record.source?.id, sourceId);
        assert.equal(record.raceId, raceId);
        assert.equal(record.courseEditionId, leg.latest.id);
        assert.equal(record.sectionNumber, i + 1);
        assert.equal(record.distanceKm, leg.distanceKm);
      }
      for (const row of leg.years) {
        assert.equal(row.edition.raceId, raceId);
        assert.equal(row.section.number, i + 1);
        assert.ok(row.runners.every((r) => r.race.id === raceId && r.entry.editionId === row.edition.id &&
          r.sectionId === row.section.id && r.source.id === r.sourceId));
      }
      const board = sectionLeaders(db, raceId, i + 1, "results")!;
      assert.deepEqual(leg.years.filter((y) => y.comparable).map((y) => y.edition.year), board.years.toReversed());
    }
    assert.equal(raceLegHistory(db, raceId, histories.length + 1), null);
  }
  assert.equal(raceLegHistory(db, "unknown", 1), null);
});

test("All Japan preserves both record holders, reference gaps and incomplete archives", () => {
  assert.deepEqual(allJapan.map((leg) => leg.records[0].timeSeconds),
    [1618, 1851, 1965, 1983, 2071, 2201, 2971, 3332]);
  assert.deepEqual(allJapan.map((leg) => leg.years.filter((y) => y.comparable).length),
    [9, 9, 9, 9, 9, 9, 9, 25]);
  const second = allJapan[1];
  assert.deepEqual(second.records.map((r) => [r.holderName, r.timeSeconds, r.grade]),
    [["増子 陽太", 1851, "1"], ["楠岡 由浩", 1851, "4"]]);
  const joint = second.years[0];
  assert.equal(joint.leadSeconds, 0);
  assert.deepEqual(joint.runners.map((r) => [r.rank, r.gapSeconds, r.honors?.sectionAward]),
    [[1, 0, true], [1, 0, true], [3, 6, false]]);
  assert.equal(joint.runners[2].honors?.sectionRecord, true);
  const reference = allJapan[0].years.find((y) => y.edition.year === 2018)!;
  assert.deepEqual(reference.runners.map((r) => [r.rank, r.gapSeconds]), [[2, null], [3, null]]);
  assert.equal(reference.leadSeconds, null);
  assert.deepEqual(allJapan[0].years.at(-1)!.runners, []);
  assert.equal(allJapan[3].records[0].grade, null);
  assert.equal(allJapan[6].records[0].grade, "4");
});

test("Izumo keeps official selections and older routes, with gaps in the comparable years", () => {
  assert.deepEqual(izumo.map((leg) => leg.records[0].timeSeconds), [1350, 927, 1376, 1030, 1055, 1697]);
  assert.deepEqual(izumo.map((leg) => leg.years.filter((y) => y.comparable).length), [24, 24, 19, 16, 16, 24]);
  assert.ok(izumo[0].years.every((y) => ![2014, 2020].includes(y.edition.year)));
  assert.equal(izumo[1].records[0].resultId, "iz22-result-05-2");
  assert.equal(izumo[1].records[0].grade, "1");
  const third = izumo[2].years;
  assert.deepEqual([2008, 2009, 2015].map((year) => third.find((y) => y.edition.year === year)!.comparable),
    [true, false, true]);
  const old = izumo[3].years.find((y) => y.edition.year === 2003)!;
  assert.equal(old.comparable, false);
  assert.deepEqual(old.runners.map((r) => r.rank), [1, 1, 3, 3]);
  const guest = izumo[4].years[0].runners[1];
  assert.equal(guest.athleteId, "athlete-iz25-21-5");
  assert.equal(guest.team.kind, "overseas-selection");
  assert.equal(guest.university, null);
  assert.equal(guest.gapSeconds, 1);
});

test("unknown distances and cross-race links never qualify by matching the leg number", () => {
  const old = izumo[0].years.at(-1)!;
  const sections = db.sections.map((s) => s.id === old.section.id ? { ...s, distanceKm: null } : s);
  const history = raceLegHistory({ ...db, sections }, "izumo", 1)!;
  assert.equal(history.years.at(-1)!.comparable, false);
  assert.deepEqual(history.years.at(-1)!.runners.map((r) => r.rank), [1, 2, 3]);
  const record = izumo[3].records[0];
  const sameAthlete = allJapan[2].records[0];
  assert.equal(record.athleteId, sameAthlete.athleteId);
  const wrongLink = { ...record, resultId: sameAthlete.resultId };
  const inputs = [sameAthlete, wrongLink];
  const before = structuredClone(inputs);
  const result = raceLegHistory(db, "izumo", 4, inputs)!;
  assert.deepEqual(result.records.map((r) => [r.id, r.resultId, r.athleteId, r.grade]), [[record.id, null, null, null]]);
  assert.deepEqual(inputs, before);
});
