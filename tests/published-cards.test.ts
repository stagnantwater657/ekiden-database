import assert from "node:assert/strict";
import test from "node:test";
import { database } from "../data/index.ts";
import { canonicalAthleteId } from "../lib/athlete-merges.ts";
import type { Database } from "../lib/model.ts";
import { athleteArchive, rankedDirectoryMatches, searchAthleteDirectory } from "../lib/profiles.ts";
import { publishedAthleteId, publishedAthletes } from "../lib/published-cards.ts";
import { getRepository } from "../lib/repository.ts";

const placeholder = "athlete-aj19-13-1";
const primary = "athlete-9bd49d6c-16ab-5ab2-a33d-64fc246fbf26";

test("only empty, individually confirmed relay placeholders leave the public directory", async () => {
  const db = await getRepository().catalog();
  const before = structuredClone(db.identities);
  const visible = new Set(publishedAthletes(db).map(a => a.id));
  const hidden = db.athletes.filter(a => !visible.has(a.id));
  const starts = new Set(db.results.map(r => r.athleteId));
  const links = new Map(hidden.map(a => [a.id, publishedAthleteId(db, a.id)]));
  assert.equal(hidden.length, 274);
  assert.equal(new Set(links.values()).size, 145);
  for (const card of hidden) {
    assert.ok(!starts.has(card.id));
    const id = links.get(card.id)!;
    assert.ok(visible.has(id) && starts.has(id));
    const resultId = card.id.replace(/^athlete-(\w+)-/, "$1-result-");
    const row = db.results.find(r => r.id === resultId)!;
    const decision = db.identities.find(d => d.recordId === resultId)!;
    assert.equal(row.athleteId, id);
    assert.equal(card.sourceId, row.sourceId);
    assert.equal(decision.status, "confirmed");
    assert.deepEqual(decision.candidateIds, [id]);
    assert.equal(athleteArchive(db, card.id)?.athlete.id, id);
  }
  assert.equal(before.filter(i => i.candidateIds.some(id => links.has(id))).length, 10);
  assert.deepEqual(db.identities, before);
  assert.ok(visible.has("athlete-b90e3eb7-9b7f-5016-93f6-11f593999790")); // DNS registration
  assert.ok(visible.has("athlete-4cbf955c-d12b-5521-854c-b562ca64a864")); // DNF registration
  for (const card of database.athletes) {
    if (canonicalAthleteId(card.id) !== card.id)
      assert.equal(publishedAthleteId(db, card.id), canonicalAthleteId(card.id));
  }
});

test("old bookmarks share the public card, even after a separate approved merge", async () => {
  const db = await getRepository().catalog();
  const matches = rankedDirectoryMatches(db, "山谷昌也");
  assert.deepEqual(matches.map(m => m.athlete.id), [primary]);
  assert.equal(athleteArchive(db, placeholder)?.starts, 6);
  assert.deepEqual(athleteArchive(db, placeholder), athleteArchive(db, primary));
  assert.equal(publishedAthleteId(db, "athlete-aj20-19-8"), canonicalAthleteId("athlete-iz19-14-1"));
  assert.equal(publishedAthleteId(database, "athlete-iz19-14-1"), "athlete-iz19-14-1");
  const kodama = publishedAthleteId(db, "athlete-hk20-09-7");
  assert.notEqual(kodama, "athlete-hk20-09-7");
  for (const spelling of ["兒玉陸斗", "児玉陸斗"])
    assert.ok(searchAthleteDirectory(db, spelling).some(a => a.id === kodama));
  assert.equal(searchAthleteDirectory(db, "森下翔太").length, 2);
  assert.equal(athleteArchive(db, "unknown"), null);
});

test("a missing, conflicting or ambiguous review never hides an independent card", () => {
  const recordId = "aj19-result-13-1";
  const result = database.results.find(row => row.id === recordId)!;
  const decision = database.identities.find(row => row.recordId === recordId)!;
  const sample: Database = {
    ...database,
    athletes: [placeholder, primary].map(id => database.athletes.find(a => a.id === id)!),
    results: [result],
    identities: [decision],
    sources: database.sources.filter(s => decision.evidenceSourceIds.includes(s.id)),
  };
  assert.equal(publishedAthleteId(sample, placeholder), primary);
  function retain(change: (db: Database) => void) {
    const copy = structuredClone(sample);
    change(copy);
    assert.equal(publishedAthleteId(copy, placeholder), placeholder);
    assert.equal(publishedAthletes(copy).length, 2);
  }
  retain(db => { db.athletes[0].birthDate = "2000-01-01"; });
  retain(db => { db.athletes[0].name = "別人"; });
  retain(db => { db.athletes[1].name = "別人"; });
  retain(db => { db.results[0].sourceId = "elsewhere"; });
  retain(db => { db.results[0].sectionId = "aj19-s2"; });
  retain(db => { db.results.push(result); });
  retain(db => { db.results.push({ ...result, id: "another", athleteId: placeholder }); });
  retain(db => { db.identities.length = 0; });
  retain(db => { db.identities.push(decision); });
  retain(db => { db.identities[0].status = "needs-review"; });
  retain(db => { db.identities[0].candidateIds.push("someone-else"); });
  retain(db => { db.identities[0].evidenceSourceIds = [result.sourceId, result.sourceId]; });
  retain(db => { db.identities.push({ ...decision, recordId: "another", athleteId: "other", candidateIds: [placeholder] }); });
  retain(db => { db.sources.length = 0; });
  assert.equal(publishedAthleteId(sample, placeholder), primary);
});
