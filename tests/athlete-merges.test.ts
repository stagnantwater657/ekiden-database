import assert from "node:assert/strict";
import test from "node:test";
import { database } from "../data/index.ts";
import manifest from "../data/registry/athlete-merges.json" with { type: "json" };
import performances from "../data/performances/results.json" with { type: "json" };
import { athleteSupplementFor } from "../lib/athlete-facts.ts";
import { officialProfile, rosterProfile } from "../lib/roster-registry.ts";
import { canonicalAthleteId, mergedCatalog } from "../lib/athlete-merges.ts";
import { athletePerformances } from "../lib/performance-results.ts";
import { athleteArchive, athleteDirectoryRows, searchAthleteDirectory } from "../lib/profiles.ts";
import { parseFilters } from "../lib/query.ts";
import { getRepository, validateDatabase } from "../lib/repository.ts";

test("the published catalog resolves the approved IDs without changing the archive or any race facts", async () => {
  const before = structuredClone(database);
  const db = await getRepository().catalog();
  validateDatabase(db);
  const aliases = new Map(manifest.groups.flatMap(g =>
    [...g.sameSchoolIds, ...g.selectionIds].map(id => [id, g.primaryId] as const)));
  assert.equal(manifest.groups.length, 22);
  assert.equal(aliases.size, 35);
  assert.ok(performances.results.every(r => !aliases.has(r.athleteId)));
  for (const id of aliases.keys()) {
    assert.ok(!athleteSupplementFor(id) && !rosterProfile(id) && !officialProfile(id), id);
  }
  assert.deepEqual(db.athletes, before.athletes.filter(a => !aliases.has(a.id)));
  assert.deepEqual(db.results, before.results.map(row => ({
    ...row, athleteId: aliases.get(row.athleteId) ?? row.athleteId,
  })));
  assert.equal(db.identities.length, before.identities.length);
  for (const [i, decision] of db.identities.entries()) {
    const old = before.identities[i];
    assert.equal(decision.recordId, old.recordId);
    assert.deepEqual(decision.evidenceSourceIds, old.evidenceSourceIds);
    assert.deepEqual(decision.candidateIds, [...new Set(old.candidateIds.map(canonicalAthleteId))]);
    if (old.status !== decision.status) {
      assert.equal(old.status, "needs-review");
      assert.equal(decision.status, "confirmed");
      assert.deepEqual(decision.candidateIds, [decision.athleteId]);
    }
  }
  assert.deepEqual(database, before);
  assert.equal(db.identities.find(i => i.recordId === "aj25-result-17-5")?.status, "needs-review");
});

test("every retired ID resolves through direct search, bookmarked filters and ordinary results", async () => {
  const repository = getRepository();
  const db = await repository.catalog();
  for (const group of manifest.groups) {
    const { primaryId } = group;
    const rows = searchAthleteDirectory(db, group.name);
    assert.deepEqual(rows.map(a => a.id), [primaryId]);
    const primary = await repository.search(parseFilters({ athlete: primaryId }));
    assert.ok(primary.total >= 2);
    for (const athlete of [...group.sameSchoolIds, ...group.selectionIds]) {
      assert.equal(canonicalAthleteId(athlete), primaryId);
      assert.equal(parseFilters({ athlete }).athlete, primaryId);
      const byAlias = await repository.search({ ...parseFilters({}), athlete });
      assert.deepEqual(byAlias, primary);
      assert.deepEqual(athletePerformances(athlete), athletePerformances(primaryId));
    }
  }
  assert.equal(canonicalAthleteId("unknown"), "unknown");
  for (const name of ["田中悠貴", "小林亮太"]) {
    const ids = searchAthleteDirectory(db, name).map(a => a.id);
    assert.equal(new Set(ids.map(canonicalAthleteId)).size, 2);
  }
});

test("four finishes are on the right cards and selection starts retain their own team and status", async () => {
  const db = await getRepository().catalog();
  for (const [name, id, starts, mark, team] of [
    ["小川海里", "athlete-aj23-19-1", 3, "14:20.18", null],
    ["阿部祥典", "athlete-aj23-19-3", 4, "14:35.53", "東海学連選抜"],
    ["吉原諒", "athlete-aj23-19-4", 4, "14:06.68", "東海学連選抜"],
    ["藤本悠太郎", "athlete-aj23-25-1", 3, "29:32.75", "日本学連選抜"],
  ] as const) {
    const [row] = athleteDirectoryRows(db, searchAthleteDirectory(db, name));
    assert.equal(row.athlete.id, id);
    assert.equal(row.finishedCount, 1);
    assert.deepEqual(athletePerformances(id).map(r => r.timeOriginal), [mark]);
    const archive = athleteArchive(db, id)!;
    assert.equal(archive.starts, starts);
    assert.equal(archive.needsReview, false);
    if (!team) continue;
    const selection = archive.groups.flatMap(g => g.rows).find(r => r.edition.year === 2026)!;
    assert.equal(selection.team.name, team);
    assert.equal(selection.status, "reference");
    assert.equal(selection.university, null);
    assert.equal(selection.representingUniversityId ?? null, null);
  }
});

test("reject unknown or overlapping IDs, chains, wrong affiliations and two starts in one edition", () => {
  const group = manifest.groups.find(g => g.primaryId === "athlete-aj23-19-3")!;
  const plan = (...groups: typeof manifest.groups) => ({ schemaVersion: 1, groups });
  assert.throws(() => mergedCatalog(database, plan({ ...group, primaryId: "unknown" })), /mismatched/);
  assert.throws(() => mergedCatalog(database, plan({ ...group, name: "他人" })), /mismatched/);
  assert.throws(() => mergedCatalog(database, plan(group, group)), /Overlapping/);
  assert.throws(() => mergedCatalog(database, plan(group, {
    ...group, primaryId: group.sameSchoolIds[0], sameSchoolIds: [group.primaryId],
  })), /Overlapping/);
  assert.throws(() => mergedCatalog(database, plan({ ...group, universityId: "kagoshima" })), /affiliation/);
  assert.throws(() => mergedCatalog(database, plan({
    ...group, sameSchoolIds: group.selectionIds, selectionIds: group.sameSchoolIds,
  })), /affiliation/);
  const copy = structuredClone(database);
  copy.results.find(r => r.athleteId === group.sameSchoolIds[0])!.entryId =
    copy.results.find(r => r.athleteId === group.primaryId)!.entryId;
  assert.throws(() => mergedCatalog(copy, plan(group)), /Duplicate edition/);
  const conflicting = structuredClone(database);
  conflicting.athletes.find(a => a.id === group.primaryId)!.birthDate = "2002-01-01";
  conflicting.athletes.find(a => a.id === group.sameSchoolIds[0])!.birthDate = "2003-01-01";
  assert.throws(() => mergedCatalog(conflicting, plan(group)), /Conflicting birth/);
});
