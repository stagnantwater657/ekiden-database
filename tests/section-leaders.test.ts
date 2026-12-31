import test from "node:test";
import assert from "node:assert/strict";
import { database } from "../data/index.ts";
import { getRepository } from "../lib/repository.ts";
import { sectionLeaders } from "../lib/section-leaders.ts";

test("Hakone 2 ranks the full sample before cutting off, preserving all ties and official places", () => {
  const board = sectionLeaders(database, "hakone", 2, "results")!;
  assert.deepEqual(board.years, [2020, 2021, 2022, 2023, 2024, 2025, 2026]);
  assert.equal(board.distanceKm, 23.1);
  assert.equal(board.resultCount, 143);
  assert.equal(board.athleteCount, 107);
  assert.equal(board.rows.length, 101);
  assert.deepEqual(board.rows.slice(0, 6).map((r) => r.place), [1, 2, 3, 4, 4, 6]);
  assert.equal(board.rows[0].id, "hk26-result-07-2");
  assert.equal(board.rows[0].timeSeconds, 3909);
  assert.deepEqual(
    board.rows.slice(-2).map((r) => [r.id, r.timeSeconds, r.place, r.rank]),
    [["hk24-result-12-2", 4102, 100, 17], ["hk25-result-11-2", 4102, 100, 16]],
  );

  const athletes = sectionLeaders(database, "hakone", 2, "athletes")!;
  assert.equal(athletes.resultCount, board.resultCount);
  assert.equal(athletes.athleteCount, board.athleteCount);
  assert.equal(athletes.rows.length, 100);
  assert.equal(new Set(athletes.rows.map((r) => r.athleteId)).size, 100);
  assert.equal(athletes.rows[99].id, "hk21-result-18-2");
});

test("Izumo includes ranked selections, uses reviewed IDs and skips the cancelled year", () => {
  const board = sectionLeaders(database, "izumo", 5, "athletes")!;
  assert.deepEqual(board.years, [2019, 2021, 2022, 2023, 2024, 2025, 2026]);
  assert.equal(board.resultCount, 143);
  assert.equal(board.athleteCount, 135);
  const guest = board.rows[1];
  assert.equal(guest.id, "iz26-result-21-5");
  assert.equal(guest.athleteId, "athlete-iz25-21-5");
  assert.equal(guest.athlete.id, guest.athleteId);
  assert.equal(guest.team.kind, "overseas-selection");
  assert.equal(guest.university, null);
  assert.equal(guest.source.id, guest.sourceId);
});

test("legacy ranked splits count, reference rows do not, and an athlete tie at 100 is kept", () => {
  const board = sectionLeaders(database, "all-japan", 6, "athletes")!;
  assert.equal(board.resultCount, 199);
  assert.equal(board.rows[1].id, "aj24-kokugakuin-s6");
  assert.equal(board.rows[1].status, undefined);
  assert.equal(board.rows.length, 101);
  assert.deepEqual(board.rows.slice(-2).map((r) => r.place), [100, 100]);
});

test("an athlete's equal best uses the earliest edition, independent of input order", () => {
  const results = database.results.filter((r) =>
    ["aj22-result-03-1", "aj21-result-08-1"].includes(r.id),
  ).reverse();
  const db = { ...database, results };
  const original = structuredClone(results);
  const athlete = sectionLeaders(db, "all-japan", 1, "athletes")!;
  assert.equal(athlete.rows.length, 1);
  assert.equal(athlete.rows[0].edition.year, 2021);
  assert.deepEqual(athlete.years, [2021, 2022]);
  const runs = sectionLeaders(db, "all-japan", 1, "results")!;
  assert.deepEqual(runs.rows.map((r) => r.place), [1, 1]);
  assert.deepEqual(results, original);
});

test("equal names do not merge different athletes or change a printed official rank", () => {
  const results = database.results.filter((r) =>
    r.id === "hk25-result-07-2" || r.id === "hk26-result-17-2",
  );
  const athletes = database.athletes
    .filter((a) => results.some((r) => r.athleteId === a.id))
    .map((a) => ({ ...a, name: "Same name" }));
  const board = sectionLeaders({ ...database, results, athletes }, "hakone", 2, "athletes")!;
  assert.equal(board.athleteCount, 2);
  assert.deepEqual(board.rows.map((r) => [r.place, r.rank]), [[1, 2], [1, 3]]);
});

test("only the latest known section distance qualifies, with no fallback to an earlier course", () => {
  const db = {
    ...database,
    editions: [...database.editions].reverse(),
    sections: database.sections.map((s) => ({ ...s })),
  };
  const leg = (year: number) => db.sections.find(
    (s) => s.editionId === "hakone-" + year && s.number === 2,
  )!;
  leg(2026).distanceKm = 23.2;
  leg(2022).distanceKm = null;
  leg(2021).distanceKm = 23.2;
  const board = sectionLeaders(db, "hakone", 2, "results")!;
  assert.deepEqual(board.years, [2021, 2026]);
  assert.equal(board.rows.length, 40);
  assert.equal(board.distanceKm, 23.2);
  leg(2026).distanceKm = null;
  assert.equal(sectionLeaders(db, "hakone", 2, "results"), null);
  assert.equal(sectionLeaders(db, "hakone", 11, "results"), null);
  assert.equal(sectionLeaders(db, "unknown", 2, "results"), null);
});

test("a printed time alone cannot qualify a split or a non-official entry", () => {
  const row = database.results.find((r) => r.id === "hk26-result-07-2")!;
  const entry = database.entries.find((e) => e.id === row.entryId)!;
  const invalid = [
    { rank: null }, { rank: 0 }, { timeSeconds: null }, { timeSeconds: -1 },
    { status: "reference" }, { status: "disqualified" }, { status: "unknown" },
    { status: "did-not-start" }, { status: "did-not-finish" }, { status: "unranked" },
  ] as const;
  const results = invalid.map((fields) => ({ ...row, ...fields }));
  const empty = sectionLeaders({ ...database, results }, "hakone", 2, "results")!;
  assert.deepEqual(empty.rows, []);
  assert.deepEqual(empty.years, []);
  assert.equal(empty.resultCount, 0);
  for (const fields of [{ rankingEligibility: "reference" }, { status: "reference" }] as const) {
    const db = { ...database, results: [row], entries: [{ ...entry, ...fields }] };
    assert.equal(sectionLeaders(db, "hakone", 2, "athletes")!.athleteCount, 0);
  }
});

test("only an explicit individual finish survives an official team's later withdrawal", () => {
  const row = database.results.find((r) => r.id === "hk26-result-07-2")!;
  const entry = database.entries.find((e) => e.id === row.entryId)!;
  const withdrawn = { ...entry, status: "did-not-finish" as const, finalRank: null, totalTimeSeconds: null };
  const valid = { ...row, status: "finished" as const };
  const invalid = [
    { status: undefined }, { status: "reference" }, { status: "did-not-finish" },
    { status: "disqualified" }, { rank: null }, { rank: 1.5 }, { timeSeconds: null }, { timeSeconds: 0 },
  ] as const;
  const results = [valid, ...invalid.map((change, i) => ({ ...valid, ...change, id: "invalid-" + i }))];
  const board = sectionLeaders({ ...database, results, entries: [withdrawn] }, "hakone", 2, "results")!;
  assert.deepEqual(board.rows.map(r => [r.id, r.rank, r.entry.finalRank]), [[row.id, 1, null]]);
  for (const change of [
    { rankingEligibility: "reference" }, { status: "reference" }, { status: "unknown" },
    { status: "disqualified" }, { status: "unranked" }, { status: "did-not-start" },
  ] as const) {
    const db = { ...database, results: [valid], entries: [{ ...withdrawn, ...change }] };
    assert.equal(sectionLeaders(db, "hakone", 2, "athletes")!.athleteCount, 0);
  }
});

test("a later withdrawal can change a personal best or tie at the results cutoff", async () => {
  const db = await getRepository().catalog();
  const best = sectionLeaders(db, "hakone", 2, "athletes")!;
  const runner = best.rows.filter(r => r.athleteId === "athlete-history-hk-5443");
  assert.deepEqual(runner.map(r => [r.id, r.place, r.rank]), [["hakone-2008-team-tokai-2", 86, 4]]);
  const results = sectionLeaders(db, "izumo", 2, "results")!;
  const last = results.rows.filter(r => r.place === 100);
  assert.equal(last.length, 6);
  assert.ok(last.some(r => r.id === "izumo-2017-team-university-29abf9102602-2" && r.rank === 9));
  assert.ok(!sectionLeaders(db, "all-japan", 1, "results")!.years.includes(2003));
});
