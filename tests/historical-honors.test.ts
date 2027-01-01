import { raceLegHistory } from "../lib/hakone-leg-history.ts";
import assert from "node:assert/strict";
import test from "node:test";
import archive from "../data/presentation/historical-honors.json" with { type: "json" };
import rankAwards from "../data/presentation/rank-awards.json" with { type: "json" };
import { allSources, explicitAwardIds, honorFacts, validateHistoricalHonors } from "../lib/presentation.ts";
import { athleteArchive } from "../lib/profiles.ts";
import { parseFilters } from "../lib/query.ts";
import { deriveRankAwards } from "../lib/rank-awards.ts";
import { getRepository } from "../lib/repository.ts";
import { buildEditionScoreboard, getResultHonors } from "../lib/scoreboard.ts";
import { isRankedSectionFinish } from "../lib/section-leaders.ts";

const repository = getRepository();
const db = await repository.catalog();
const shinoto = "hakone-2008-team-chuo-gakuin-9";
const fujikawa = "hakone-2015-team-aoyama-gakuin-9";

test("historical awards and records are independent citations on the exact start", async () => {
  validateHistoricalHonors(db);
  const facts = honorFacts(shinoto);
  assert.deepEqual(facts.map(f => f.type).sort(), ["section-award", "section-record"]);
  assert.deepEqual(honorFacts(fujikawa).map(f => f.type), ["section-award"]);
  const board = buildEditionScoreboard(db, "hakone-2008", 9)!;
  const winner = board.rows.find(row => row.id === shinoto)!;
  assert.deepEqual([winner.athlete.name, winner.timeSeconds, winner.rank], ["篠藤 淳", 4081, 1]);
  const athlete = athleteArchive(db, winner.athleteId)!;
  const search = await repository.search(parseFilters({ edition: "hakone-2008", section: "9" }));
  for (const fact of facts) {
    assert.ok(getResultHonors(shinoto)?.locator.includes(fact.locator));
    for (const view of [board, athlete, search])
      assert.ok(view.sources.some(s => s.id === fact.sourceId && s.revision && s.url));
  }
  assert.ok(board.sources.some(s => s.url === "https://www.hakone-ekiden.jp/record/sections.php"));
});

test("rank awards fill exactly the gaps among official first places across the full catalog", () => {
  assert.deepEqual(deriveRankAwards(db, explicitAwardIds), rankAwards);
  const entries = new Map(db.entries.map(e => [e.id, e]));
  const teams = new Map(db.teams.map(t => [t.id, t]));
  const historical = new Set(db.editions.filter(e => e.historical).map(e => e.id));
  const added = new Set(rankAwards.map(f => f.resultId));
  let historicalCount = 0;
  for (const row of db.results) {
    const entry = entries.get(row.entryId)!;
    const winner = row.rank === 1 && isRankedSectionFinish(row, entry, teams.get(entry.teamId)!);
    const explicit = explicitAwardIds.has(row.id);
    assert.equal(added.has(row.id), winner && !explicit, row.id);
    const honors = getResultHonors(row.id);
    assert.equal(honors?.sectionAward ?? false, winner || explicit, row.id);
    if (!added.has(row.id)) continue;
    if (historical.has(entry.editionId)) historicalCount++;
    assert.match(honors!.locator, /按正式区间第1名认定/);
    assert.ok(honors!.sourceIds.includes(row.sourceId), row.id);
  }
  assert.deepEqual([rankAwards.length, added.size, historicalCount], [20, 20, 19]);
});

test("rank awards preserve documented records and distinguish co-winners' evidence", () => {
  const record = getResultHonors("izumo-2002-team-kanagawa-2")!;
  assert.deepEqual([record.sectionAward, record.sectionRecord, record.sectionRecordTie], [true, true, false]);
  assert.match(record.locator, /NSR/);
  const tied = getResultHonors("izumo-2003-team-juntendo-4")!;
  assert.deepEqual([tied.sectionAward, tied.sectionRecord, tied.sectionRecordTie], [true, false, false]);
  assert.match(tied.locator, /按正式区间第1名认定/);
  assert.doesNotMatch(getResultHonors("izumo-2003-team-tokai-4")!.locator, /按正式区间第1名认定/);
});

test("Hakone leg 9 distinguishes each year's winners from its new record setters", () => {
  for (const [year, team, name, seconds, record] of [
    [1999, "juntendo", "高橋 謙介", 4157, true],
    [2000, "komazawa", "西田 隆維", 4140, true],
    [2014, "nippon-sport-science", "矢野 圭吾", 4109, false],
  ] as const) {
    const edition = "hakone-" + year;
    const row = buildEditionScoreboard(db, edition, 9)!.rows.find(r => r.id === edition + "-team-" + team + "-9")!;
    assert.deepEqual([row.athlete.name, row.timeSeconds, row.rank], [name, seconds, 1]);
    const honors = getResultHonors(row.id)!;
    assert.deepEqual([honors.sectionAward, honors.sectionRecord, honors.sectionRecordTie], [true, record, false]);
  }
});

test("a seventh-place record and shared awards retain the printed results across races", () => {
  const seventh = buildEditionScoreboard(db, "hakone-2018", 4)!.rows.find(r => r.id === "hakone-2018-team-teikyo-4")!;
  assert.deepEqual([seventh.rank, seventh.timeSeconds], [7, 3801]);
  assert.deepEqual(honorFacts(seventh.id).map(f => f.type), ["section-record"]);
  assert.equal(getResultHonors(seventh.id)?.sectionAward, false);
  for (const [edition, leg, seconds, teams] of [
    ["hakone-1949", 8, 4605, ["chuo", "waseda"]],
    ["all-japan-2008", 2, 2264, ["chuo-gakuin", "toyo"]],
    ["izumo-2003", 4, 1109, ["juntendo", "tokai"]],
    ["izumo-2007", 5, 874, ["komazawa", "tokai"]],
  ] as const) {
    const board = buildEditionScoreboard(db, edition, leg)!;
    const winners = board.rows.filter(r => getResultHonors(r.id)?.sectionAward);
    assert.deepEqual(winners.map(r => r.id).sort(), teams.map(team => `${edition}-team-${team}-${leg}`));
    assert.ok(winners.every(r => r.rank === 1 && r.timeSeconds === seconds));
  }
});

test("explicit historical honors leave reference and unknown rankings ineligible", () => {
  const reference = buildEditionScoreboard(db, "hakone-1964", 2)!.rows
    .find(r => r.id === "hakone-1964-team-history-f638657101ac0d78-2")!;
  assert.deepEqual(honorFacts(reference.id).map(f => f.type).sort(), ["section-award", "section-record"]);
  assert.deepEqual([reference.status, reference.rank, reference.cumulative.rank], ["reference", 1, null]);
  const unranked = buildEditionScoreboard(db, "hakone-1977", 3)!.rows
    .find(r => r.id === "hakone-1977-team-nippon-sport-science-3")!;
  assert.equal(getResultHonors(unranked.id)?.sectionAward, true);
  assert.deepEqual([unranked.status, unranked.rank], ["unranked", null]);
  for (const row of [reference, unranked])
    assert.equal(isRankedSectionFinish(row, row.entry, row.team), false);
  // Without the independent prize lists neither row can earn a badge from rank alone.
  assert.deepEqual(deriveRankAwards({ ...db, results: [reference, unranked] }, new Set()), []);
});

test("historical validation rejects stale results, unsupported awards, conflicting marks and bad sources", () => {
  const award = honorFacts(shinoto).find(f => f.type === "section-award")!;
  const source = allSources(db).find(s => s.id === award.sourceId)!;
  const fact = { ...award, type: "section-award" as const, timeSeconds: 4081 };
  const record = { ...fact, type: "section-record" as const };
  const sample = { reviewedAt: archive.reviewedAt, sources: [source], honors: [fact] };
  const check = (changes: Partial<NonNullable<Parameters<typeof validateHistoricalHonors>[1]>>) =>
    validateHistoricalHonors(db, { ...sample, ...changes });
  check({});
  assert.throws(() => check({ reviewedAt: "2026-02-30" }), /supplement/);
  assert.throws(() => check({ sources: [source, source] }), /duplicate/);
  assert.throws(() => check({ sources: [{ ...source, usage: undefined }] }), /metadata/);
  assert.throws(() => check({ sources: [{ ...source, url: "https://" }] }), /metadata/);
  assert.throws(() => check({ honors: [{ ...fact, sourceId: "unknown" }] }), /evidence/);
  assert.throws(() => check({ honors: [{ ...fact, locator: " " }] }), /evidence/);
  assert.throws(() => check({ honors: [{ ...fact, timeSeconds: 4082 }] }), /time/);
  assert.throws(() => check({ honors: [{ ...fact, resultId: "missing" }] }), /relationship/);
  assert.throws(() => check({ honors: [{ ...fact, resultId: "iz23-result-03-5", timeSeconds: 1071 }] }), /relationship/);
  assert.throws(() => check({ honors: [fact, fact] }), /Duplicate/);
  assert.throws(() => check({ honors: [record, { ...record, type: "section-record-tie" }] }), /conflict/);
  const runnerUp = { ...fact, resultId: "hakone-2008-team-komazawa-9", timeSeconds: 4154 };
  assert.throws(() => check({ honors: [runnerUp] }), /rank/);
  check({ honors: [{ ...runnerUp, type: "section-record" }] });
  const winner = db.results.find(r => r.id === shinoto)!;
  for (const status of ["disqualified", "did-not-finish", "did-not-start", "unknown"] as const)
    assert.throws(() => validateHistoricalHonors({ ...db, results: [{ ...winner, status }] }, sample), /status/);
});

test("cross-check all three race histories against every documented honor, including finishes outside the top three", () => {
  const starts = new Set<string>();
  for (const [race, count] of [["hakone", 10], ["all-japan", 8], ["izumo", 6]] as const) {
    for (let section = 1; section <= count; section++) {
      const history = raceLegHistory(db, race, section)!;
      for (const year of history.years) {
        for (const row of year.runners) {
          assert.ok(row.rank <= 3);
          assert.deepEqual(row.honors, getResultHonors(row.id));
          if (row.honors) { assert.ok(!starts.has(row.id)); starts.add(row.id); }
        }
        for (const row of year.otherHonors) {
          assert.ok(getResultHonors(row.id));
          assert.ok(!starts.has(row.id));
          starts.add(row.id);
        }
      }
    }
  }
  assert.deepEqual(starts, new Set(db.results.filter(r => getResultHonors(r.id)).map(r => r.id)));
});

test("record evidence follows the exact start, including second place, rather than a first-place heuristic", () => {
  const suzuki = "hakone-2001-team-waseda-10";
  assert.equal(db.results.find(r => r.id === suzuki)?.rank, 2);
  assert.deepEqual(honorFacts(suzuki).map(f => f.type), ["section-record"]);
  for (const id of ["hakone-2001-team-daito-bunka-10", "hakone-1997-team-juntendo-9",
    "hakone-2012-team-toyo-7", "hakone-2016-team-nippon-sport-science-6"]) {
    const honors = getResultHonors(id)!;
    assert.ok(honors.sectionAward && honors.sectionRecord && !honors.sectionRecordTie, id);
  }
  assert.equal(getResultHonors(fujikawa)?.sectionRecord, false);
});

test("historical citations name the edition of the linked start even across calendar interruptions", () => {
  const editionNumbers = new Map(db.editions.map(e => [e.id, e.number]));
  const numbers = new Map(db.sections.map(s => [s.id, editionNumbers.get(s.editionId)]));
  const starts = new Map(db.results.map(r => [r.id, numbers.get(r.sectionId)]));
  for (const fact of archive.honors) {
    const editions = Array.from(fact.locator.matchAll(/第(\d+)回/g), m => Number(m[1]));
    if (editions.length) assert.ok(editions.includes(starts.get(fact.resultId)!), fact.locator);
  }
});
