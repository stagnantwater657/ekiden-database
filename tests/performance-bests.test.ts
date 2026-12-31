import test from "node:test";
import assert from "node:assert/strict";
import type { MeetSpecification, Performance } from "../lib/best-performances.ts";
import { fasterRecordedFinish, performanceBests, seasonYear } from "../lib/performance-bests.ts";

const sha256 = "a".repeat(64);
function finish(line: number, changes: Partial<Performance> = {}): Performance {
  return {
    id: "finish-" + line, athleteId: "runner", universityId: "test-university",
    meetId: "meet-" + line, meetName: "Test meet " + line, date: "2026-03-31",
    event: "5000m", surface: "track", distanceMetres: 5000, indoor: false,
    variant: "regular", heat: 1, round: "final", rank: 2, rankScope: "group", status: "finished",
    timeMilliseconds: 840100, timeOriginal: "14:00.10", precision: "centisecond",
    source: { id: "document-" + sha256, sha256, url: "https://fixtures.example.jp/results.pdf",
      pointer: "/pdf/page/1/line/" + line },
    ...changes,
  };
}
const bests = (rows: readonly Performance[], meets: readonly MeetSpecification[] = []) =>
  performanceBests("runner", rows, meets, "2026-12-31");
const ids = (marks: readonly { id: string }[]) => marks.map(m => m.id).sort();

test("April starts the university season and tied finishes retain their original precision", () => {
  assert.equal(seasonYear("2026-03-31"), 2025);
  assert.equal(seasonYear("2026-04-01"), 2026);
  const slower = { timeOriginal: "14:01.00", timeMilliseconds: 841000 };
  const [row] = bests([
    finish(1, { date: "2025-12-07", ...slower }),
    finish(2, { date: "2026-01-18", timeOriginal: "14:00.1", precision: "decisecond" }),
    finish(3),
    finish(4, { date: "2026-04-01", ...slower }),
  ]);
  const tied = ["finish-2", "finish-3"];
  assert.deepEqual(ids(row.best), tied);
  assert.deepEqual(ids(row.seasons[2025]), tied);
  assert.deepEqual(ids(row.seasons[2026]), ["finish-4"]);
  assert.deepEqual(ids(row.years[2025]), ["finish-1"]);
  assert.deepEqual(ids(row.years[2026]), tied);
  assert.equal(row.best.find(m => m.id === "finish-2")?.time, "14:00.1");
  assert.equal(row.best.find(m => m.id === "finish-3")?.time, "14:00.10");
});

test("a meet spanning January or April counts only for periods containing its whole window", () => {
  const [january] = bests([finish(1, { date: "2025-12-31", dateEnd: "2026-01-01" })]);
  assert.equal(january.best[0].date, "2025-12-31");
  assert.equal(january.best[0].dateEnd, "2026-01-01");
  assert.deepEqual(ids(january.seasons[2025]), ["finish-1"]);
  assert.equal(january.years[2025], undefined);
  assert.equal(january.years[2026], undefined);

  const [april] = bests([finish(2, { dateEnd: "2026-04-01" })]);
  assert.equal(april.best[0].dateEnd, "2026-04-01");
  assert.deepEqual(ids(april.years[2026]), ["finish-2"]);
  assert.equal(april.seasons[2025], undefined);
  assert.equal(april.seasons[2026], undefined);
});

test("asOf includes the cutoff day and excludes future finishes", () => {
  const [row] = bests([finish(1, { date: "2026-12-31" }), finish(2, { date: "2027-01-01" })]);
  assert.deepEqual(ids(row.best), ["finish-1"]);
  assert.deepEqual(ids(row.seasons[2026]), ["finish-1"]);
  assert.equal(row.years[2027], undefined);
});

test("track specifications stay separate and meet evidence can resolve an unknown venue", () => {
  const meet = { meetId: "meet-4", venue: "Test arena", indoor: true,
    sourceUrl: "https://fixtures.example.jp/venue", note: "Indoor meet" };
  const rows = bests([finish(1), finish(2, { indoor: true }), finish(3, { indoor: null }),
    finish(4, { indoor: null })], [meet]);
  assert.equal(rows.length, 3);
  assert.deepEqual(ids(rows.find(r => r.spec === "outdoor")!.best), ["finish-1"]);
  assert.deepEqual(ids(rows.find(r => r.spec === "indoor")!.best), ["finish-2", "finish-4"]);
  assert.deepEqual(ids(rows.find(r => r.spec === "unknown")!.best), ["finish-3"]);
});

test("road 10 km cannot supply a track 10000m mark and half-marathons keep whole seconds", () => {
  const road = { surface: "road", indoor: null, heat: null, precision: "second", rankScope: "overall" };
  const rows = bests([
    finish(1, { event: "10000m", distanceMetres: 10000, timeOriginal: "29:21.15", timeMilliseconds: 1761150 }),
    finish(2, { ...road, event: "10km", distanceMetres: 10000, timeOriginal: "29:00", timeMilliseconds: 1740000 }),
    finish(3, { ...road, event: "half-marathon", distanceMetres: 21097.5,
      timeOriginal: "1:04:05", timeMilliseconds: 3845000 }),
  ]);
  assert.equal(rows.length, 2);
  assert.deepEqual(ids(rows.find(r => r.event === "10000m")!.best), ["finish-1"]);
  const half = rows.find(r => r.event === "half-marathon")!;
  assert.equal(half.spec, "road");
  assert.equal(half.best[0].time, "1:04:05");
});

test("ineligible finishes and incomplete sources create no best rows", () => {
  const { source } = finish(1);
  const invalid: Partial<Performance>[] = [
    { athleteId: "other" }, { event: "5000mW" }, { distanceMetres: 5001 }, { surface: "road" },
    ...["DNS", "DNF", "DQ", "PM", "OP"].map(status => ({ status })),
    ...["url", "pointer", "sha256"].map(field => ({ source: { ...source, [field]: "" } })),
  ];
  for (const change of invalid) assert.deepEqual(bests([finish(1, change)]), [], JSON.stringify(change));
});

test("an undated PB can show a faster archived finish without creating a new-result hint", () => {
  const mark = { event: "5000m" as const, timeMilliseconds: 840110 };
  const original = structuredClone(mark);
  const result = finish(1, { date: "2025-01-01", dateEnd: "2025-01-02" });
  const stats = bests([result, finish(2)]);
  const evidence = fasterRecordedFinish(mark, stats)!;
  assert.equal(evidence.time, "14:00.10");
  assert.equal(evidence.date, result.date);
  assert.equal(evidence.dateEnd, result.dateEnd);
  assert.equal(evidence.url, result.source.url);
  assert.equal(evidence.locator, result.source.pointer);
  assert.equal(stats[0].best.length, 2);
  assert.deepEqual(mark, original);
  assert.equal(fasterRecordedFinish({ ...mark, faster: { timeMilliseconds: 840100 } }, stats), undefined);
  for (const timeMilliseconds of [840100, 840090]) {
    assert.equal(fasterRecordedFinish({ ...mark, timeMilliseconds }, stats), undefined);
  }
});

test("a generic track PB can show a faster unspecified venue without changing the PB or the series", () => {
  const mark = { event: "5000m" as const, timeMilliseconds: 841000 };
  const result = finish(1, { indoor: null, dateEnd: "2026-04-01" });
  const stats = bests([result]);
  const before = structuredClone({ mark, stats });
  assert.deepEqual(fasterRecordedFinish(mark, stats), {
    id: result.id, spec: "unknown", time: result.timeOriginal, ms: result.timeMilliseconds,
    date: result.date, dateEnd: result.dateEnd, meet: result.meetName, heat: result.heat,
    url: result.source.url, locator: result.source.pointer,
  });
  assert.deepEqual({ mark, stats }, before);
  for (const indoor of [true, false]) {
    assert.equal(fasterRecordedFinish({ ...mark, indoor }, stats), undefined);
  }
  for (const timeMilliseconds of [840100, 840090]) {
    assert.equal(fasterRecordedFinish({ ...mark, timeMilliseconds }, stats), undefined);
  }
});

test("choose the fastest actual finish across eligible series, preferring a documented venue on a tie", () => {
  const mark = { event: "5000m" as const, timeMilliseconds: 841000 };
  const outdoor = finish(1);
  const unknown = finish(2, { indoor: null, timeOriginal: "14:00.09", timeMilliseconds: 840090 });
  const indoor = finish(3, { indoor: true, timeOriginal: "14:00.08", timeMilliseconds: 840080 });
  const stats = bests([outdoor, unknown, indoor]);
  for (const series of [stats, [...stats].reverse()]) {
    assert.equal(fasterRecordedFinish(mark, series)?.id, unknown.id);
    assert.equal(fasterRecordedFinish({ ...mark, indoor: true }, series)?.id, indoor.id);
    assert.equal(fasterRecordedFinish({ ...mark, indoor: false }, series)?.id, outdoor.id);
    // Never duplicate a separate new-result hint or promote a slower alternative above it.
    assert.equal(fasterRecordedFinish({ ...mark, faster: { timeMilliseconds: 840090 } }, series), undefined);
    assert.equal(fasterRecordedFinish({ ...mark, faster: { timeMilliseconds: 840100 } }, series)?.id, unknown.id);
  }
  for (const ms of [840100, 840110]) {
    const other = finish(4, { indoor: null, timeMilliseconds: ms, timeOriginal: ms === 840100 ? "14:00.10" : "14:00.11" });
    const tied = bests([other, outdoor]);
    assert.equal(fasterRecordedFinish(mark, tied)?.id, outdoor.id);
    assert.equal(fasterRecordedFinish(mark, tied.reverse())?.spec, "outdoor");
  }
});

test("meeting evidence and eligibility checks still govern unspecified track rows", () => {
  const mark = { event: "5000m" as const, timeMilliseconds: 841000 };
  const row = finish(1, { indoor: null });
  const indoor = { meetId: row.meetId, venue: "Test arena", indoor: true,
    sourceUrl: "https://fixtures.example.jp/venue", note: "Indoor meet" };
  assert.equal(fasterRecordedFinish(mark, bests([row], [indoor])), undefined);
  assert.equal(fasterRecordedFinish(mark, bests([row], [indoor, { ...indoor, indoor: false }])), undefined);
  for (const change of [{ athleteId: "someone-else" }, { status: "DQ" }, { variant: "OP" },
    { source: { ...row.source, pointer: "" } }, { dateEnd: "2027-01-01" }]) {
    assert.equal(fasterRecordedFinish(mark, bests([{ ...row, ...change }])), undefined);
  }
});

test("a faster finish must match the event and cannot be supplied by another PB", () => {
  const mark = { event: "5000m" as const, timeMilliseconds: 841000 };
  const stats = bests([
    finish(1, { indoor: null, id: "pb/5000m/2026-03-30/840100" }),
    finish(2, { indoor: true }),
    finish(3, { id: "pb/5000m/2026-03-31/840100" }),
    finish(4, { event: "3000m", distanceMetres: 3000, timeOriginal: "8:20.10", timeMilliseconds: 500100 }),
  ]);
  assert.equal(fasterRecordedFinish(mark, stats), undefined);
  assert.equal(fasterRecordedFinish({ ...mark, indoor: true }, stats)?.id, "finish-2");
  assert.equal(fasterRecordedFinish({ ...mark, indoor: true }, bests([finish(5)])), undefined);
  assert.equal(fasterRecordedFinish(mark, []), undefined);
});

test("a corporate road finish retains its own evidence and cannot stand in for a different distance", () => {
  const run = finish(1, {
    universityId: undefined, observedAffiliation: "Corporate club", indoor: null,
    event: "half-marathon", surface: "road", distanceMetres: 21097.5, heat: null,
    timeOriginal: "1:00:10", precision: "second", timeMilliseconds: 3610000,
  });
  const stats = bests([run]);
  const found = fasterRecordedFinish({ event: "half-marathon", timeMilliseconds: 3620000 }, stats);
  assert.equal(found?.time, "1:00:10");
  assert.equal(found?.spec, "road");
  assert.equal(found?.url, run.source.url);
  assert.equal(fasterRecordedFinish({ event: "marathon", timeMilliseconds: 7250000 }, stats), undefined);
});
