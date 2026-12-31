import test from "node:test";
import assert from "node:assert/strict";
import { getRepository } from "../lib/repository.ts";
import { officialSectionRecords } from "../lib/race-profile.ts";
import { priorSectionRecords } from "../lib/prior-records.ts";
import { linkedRecord, linkedPrior } from "../lib/record-links.ts";
import { raceLegHistory } from "../lib/hakone-leg-history.ts";
import { athleteNameMatcher } from "../lib/athlete-search.ts";
import { buildEditionScoreboard } from "../lib/scoreboard.ts";
import { hakoneTeams } from "../lib/hakone-2027.ts";
import { ordinaryResultsStore } from "../lib/ordinary-data.ts";
import { siteCoverage } from "../lib/site-coverage.ts";
import { universityDirectoryMatches } from "../lib/profiles.ts";
import { corporateTrackCount } from "../lib/corporate-results.ts";
import bindings from "../data/presentation/record-links.json" with { type: "json" };

const db = await getRepository().catalog();
const cards = new Map(db.athletes.map(card => [card.id, card]));

test("every published record links back to the exact start, card and printed spelling", () => {
  const starts = new Map(db.results.map(r => [r.id, r]));
  const used = new Set<string>();
  const verify = (id: string, index: number, holder: { resultId: string | null; athleteId: string | null;
    editionId: string | null; holderName: string }, seconds: number) => {
    assert.ok(holder.athleteId && holder.editionId && holder.resultId, id);
    const start = starts.get(holder.resultId)!;
    assert.equal(start.athleteId, holder.athleteId);
    assert.equal(start.timeSeconds, seconds);
    assert.equal(db.entries.find(e => e.id === start.entryId)?.editionId, holder.editionId);
    assert.ok(athleteNameMatcher(db, holder.holderName)(cards.get(holder.athleteId)!), id);
    const key = id + "/" + index;
    if (Object.hasOwn(bindings, key)) {
      const row = bindings[key as keyof typeof bindings];
      assert.equal(row.holder, holder.holderName);
      assert.equal(row.result, holder.resultId);
      assert.equal(row.athlete, holder.athleteId);
      if ("retired" in row) assert.ok(!cards.has(row.retired));
      used.add(key);
    }
  };
  for (const record of officialSectionRecords) {
    const leg = raceLegHistory(db, record.raceId, record.sectionNumber)!;
    verify(record.id, 0, leg.records.find(r => r.id === record.id)!, record.timeSeconds);
  }
  for (const fact of priorSectionRecords) {
    if (fact.status !== "verified") continue;
    const board = buildEditionScoreboard(db, fact.editionId, fact.sectionNumber)!;
    assert.equal(board.priorRecord?.holders.length, fact.holders.length);
    board.priorRecord!.holders.forEach((holder, i) => verify(fact.id, i, holder, fact.timeSeconds!));
  }
  assert.equal(used.size, Object.keys(bindings).length);
});

test("a stale time, name, affiliation, decision or holder index cannot supply a record link", () => {
  const original = officialSectionRecords.find(r => r.id === "izumo-2026-s1-record-20")!;
  const linked = linkedRecord(db, original);
  assert.equal(linked.universityId, "university-history-8508821b28e3939e");
  assert.ok(linked.resultId);
  assert.equal(original.resultId, null);
  for (const change of [{timeSeconds: 1}, {holderName: "別人"}, {sectionNumber: 2},
    {universityId: "other"}, {editionNumber: 23}, {id: "unknown"}]) {
    assert.equal(linkedRecord(db, {...original, ...change}).resultId, null);
  }
  assert.equal(linkedRecord({...db, identities: []}, original).resultId, null);
  const prior = priorSectionRecords.find(r => r.id === "all-japan-2019-s1-prior")!;
  const [holder] = linkedPrior(db, prior)!.holders;
  assert.equal(holder.universityId, "kwansei-gakuin");
  assert.equal(db.results.find(r => r.id === holder.resultId)?.status, "reference");
  assert.equal(linkedPrior(db, {...prior, holders: [prior.holders[0], prior.holders[0]]})!.holders[1].resultId, null);
});

test("all linked 103rd entries can be found by the spelling on the registration", () => {
  for (const person of hakoneTeams.flatMap(t => t.runners)) {
    if (person.athleteId) assert.ok(athleteNameMatcher(db, person.name)(cards.get(person.athleteId)!), person.name);
  }
});

test("track coverage includes corporate finishes, without adding road events", () => {
  const ordinary = ordinaryResultsStore.results.filter(r => r.surface === "track" && r.status === "finished");
  assert.equal(corporateTrackCount(), 2508);
  const totals = siteCoverage(db);
  assert.equal(totals.track, ordinary.length + corporateTrackCount());
  assert.equal(totals.track, 57054);
  assert.equal(totals.athletes, 19078);
  assert.equal(totals.starts, db.results.length);
});

test("navigation search resolves every university, including schools outside the 103rd roster", () => {
  for (const u of db.universities) {
    for (const query of [u.name, u.name.replace(/大学$/, "大")]) {
      assert.ok(universityDirectoryMatches(db, query).some(school => school.id === u.id));
    }
  }
});
