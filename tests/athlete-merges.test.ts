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
  const pairs = [...manifest.ordinaryRedirects, ...manifest.editionRedirects];
  const spellings = new Map(pairs.filter(r => r.name !== r.retiredName).map(r => [r.primaryId, r.retiredName]));
  for (const { retiredId, primaryId } of pairs) aliases.set(retiredId, primaryId);
  assert.ok(performances.results.every(r => !aliases.has(r.athleteId)));
  for (const id of aliases.keys()) {
    assert.ok(!athleteSupplementFor(id) && !rosterProfile(id) && !officialProfile(id), id);
  }
  assert.deepEqual(db.athletes, before.athletes.filter(a => !aliases.has(a.id)).map(a => {
    const alias = spellings.get(a.id);
    return alias ? { ...a, aliases: [...(a.aliases ?? []), alias] } : a;
  }));
  assert.deepEqual(db.results, before.results.map(row => ({
    ...row, athleteId: aliases.get(row.athleteId) ?? row.athleteId,
  })));
  assert.equal(db.identities.length, before.identities.length);
  for (const [i, decision] of db.identities.entries()) {
    const old = before.identities[i];
    assert.equal(decision.recordId, old.recordId);
    assert.deepEqual(decision.evidenceSourceIds, old.evidenceSourceIds);
    const candidates = old.recordId === "aj25-result-03-1" ? ["athlete-aj26-03-1"] : old.candidateIds;
    assert.deepEqual(decision.candidateIds, [...new Set(candidates.map(canonicalAthleteId))]);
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

test("the reviewed ordinary spelling and its old ID open the same roster card", async () => {
  const db = await getRepository().catalog();
  const primary = "athlete-f3106c8f-3be6-41aa-8cb4-d943b9cc3cf1";
  const retired = "athlete-d02309f5-7aef-5c1e-8529-f560504510f3";
  assert.equal(canonicalAthleteId(retired), primary);
  assert.equal(parseFilters({ athlete: retired }).athlete, primary);
  assert.ok(!db.athletes.some(a => a.id === retired));
  assert.equal(database.athletes.find(a => a.id === retired)?.name, "与那嶺 斗翔");
  for (const query of ["與那嶺斗翔", "与那嶺 斗翔", "与那嶺斗翔"])
    assert.deepEqual(searchAthleteDirectory(db, query).map(a => a.id), [primary]);
  const finishes = athletePerformances(retired);
  assert.deepEqual(finishes, athletePerformances(primary));
  const original = finishes.find(r => r.id === "performance-cd0d26d5992ca28ef036501f")!;
  assert.equal(original.observedName, "与那嶺 斗翔（06）");
  assert.equal(original.registeredName, "與那嶺斗翔");
  assert.equal(original.timeOriginal, "14:56.46");
  assert.equal(original.identity.marker, "verified_new_identity");
  const [row] = athleteDirectoryRows(db, searchAthleteDirectory(db, "与那嶺斗翔"));
  assert.equal(row.finishedCount, finishes.length);
  assert.ok(row.roster.some(s => s.includes("平成国際")));
});

test("school spellings and aliases resolve to one card while preserving the original names", async () => {
  const db = await getRepository().catalog();
  for (const pair of [...manifest.editionRedirects, ...manifest.ordinaryRedirects]) {
    assert.equal(canonicalAthleteId(pair.retiredId), pair.primaryId);
    assert.equal(db.athletes.find(a => a.id === pair.primaryId)?.name, pair.name);
    assert.equal(database.athletes.find(a => a.id === pair.retiredId)?.name, pair.retiredName);
    for (const spelling of [pair.name, pair.retiredName]) {
      const matches = searchAthleteDirectory(db, spelling);
      assert.ok(matches.some(a => a.id === pair.primaryId), spelling);
      assert.ok(!matches.some(a => a.id === pair.retiredId));
    }
    assert.deepEqual(athletePerformances(pair.retiredId), athletePerformances(pair.primaryId));
  }
  const row = db.identities.find(r => r.recordId === "aj25-result-03-1")!;
  assert.equal(row.observedName, "椙山 一颯");
  assert.equal(row.status, "confirmed");
  assert.equal(row.athleteId, "athlete-aj26-03-1");
});

test("a selection team does not establish the represented school", async () => {
  const pair = manifest.editionRedirects.find(p => p.retiredId === "athlete-iz26-03-6")!;
  const plan = (...editionRedirects: typeof manifest.editionRedirects) => ({ ...manifest, editionRedirects });
  assert.throws(() => mergedCatalog(database, plan(pair, pair)), /Overlapping/);
  assert.throws(() => mergedCatalog(database, plan({ ...pair, universityId: "aoyama-gakuin" })), /affiliation/);
  assert.throws(() => mergedCatalog(database, plan({ ...pair, retiredName: "別人" })), /mismatched/);
  const db = await getRepository().catalog();
  const starts = db.results.filter(r => r.athleteId === pair.primaryId);
  assert.equal(starts.length, 2);
  assert.ok(starts.every(r => !r.representingUniversityId && !db.entries.find(e => e.id === r.entryId)!.universityId));
  const wrong = structuredClone(database);
  wrong.results.find(r => r.athleteId === pair.retiredId)!.id = "different-start";
  assert.throws(() => mergedCatalog(wrong, plan(pair)), /affiliation/);
});

test("ordinary redirects require non-overlapping IDs, matching roster and original registration evidence", () => {
  const [redirect] = manifest.ordinaryRedirects;
  const plan = (...ordinaryRedirects: typeof manifest.ordinaryRedirects) => ({ ...manifest, ordinaryRedirects });
  assert.throws(() => mergedCatalog(database, plan(redirect, redirect)), /Overlapping/);
  assert.throws(() => mergedCatalog(database, plan({ ...redirect, registrationResultId: "" })), /Invalid ordinary/);
  for (const change of [
    { retiredId: manifest.groups[0].primaryId }, { retiredId: redirect.primaryId }, { primaryId: "missing" },
    { name: "別人" }, { retiredName: "別人" }, { universityId: "nagoya" }, { registrationResultId: "missing" },
  ]) assert.throws(() => mergedCatalog(database, plan({ ...redirect, ...change })), /Overlapping|mismatched|affiliation/i);
  const copy = structuredClone(database);
  const retired = copy.athletes.find(a => a.id === redirect.retiredId)!;
  copy.sources.find(s => s.id === retired.sourceId)!.locator = "/different-row";
  assert.throws(() => mergedCatalog(copy), /registration result/);
  retired.birthDate = "2006-01-01";
  copy.athletes.find(a => a.id === redirect.primaryId)!.birthDate = "2006-02-01";
  assert.throws(() => mergedCatalog(copy), /Conflicting birth/);
});

test("ordinary finishes are on the right cards and selection starts retain their own team and status", async () => {
  const db = await getRepository().catalog();
  for (const [name, id, starts, marks, team] of [
    ["小川海里", "athlete-aj23-19-1", 3, [["2026-11-08", "14:20.18"], ["2026-10-03", "14:24.91"], ["2026-06-20", "31:34.95"], ["2026-05-09", "14:52.10"]], null],
    ["阿部祥典", "athlete-aj23-19-3", 4, [["2026-11-08", "14:35.53"], ["2026-09-26", "14:50.47"], ["2026-06-20", "30:36.49"], ["2026-05-09", "14:42.43"]], "東海学連選抜"],
    ["吉原諒", "athlete-aj23-19-4", 4, [["2026-11-29", "29:40.22"], ["2026-11-08", "14:06.68"], ["2026-10-17", "14:17.06"], ["2026-10-03", "14:27.64"], ["2026-06-20", "30:53.54"], ["2026-05-07", "30:17.30"], ["2026-04-18", "14:28.66"], ["2026-02-14", "30:46.41"], ["2026-02-14", "15:24.65"]], "東海学連選抜"],
    ["藤本悠太郎", "athlete-aj23-25-1", 3, [["2026-11-07", "29:32.75"], ["2026-09-26", "29:47.09"], ["2026-06-06", "31:06.83"], ["2026-05-08", "30:50.85"], ["2026-05-04", "14:47.72"]], "日本学連選抜"],
  ] as const) {
    const [row] = athleteDirectoryRows(db, searchAthleteDirectory(db, name));
    assert.equal(row.athlete.id, id);
    assert.equal(row.finishedCount, marks.length);
    assert.deepEqual(athletePerformances(id).map(r => [r.date, r.timeOriginal]), marks);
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

test("Kimura results are separated by printed university including the corrected older finish", async () => {
  const db = await getRepository().catalog();
  const cards = searchAthleteDirectory(db, "木村駿太");
  const r18 = performances.batches.find(b => b.id === "r18-20261215")!;
  const reviewed = new Set([...r18.recordIds, "performance-569b75ab63f963f122ad61ba"]);
  for (const [id, uid, count] of [
    ["athlete-39a00428-b431-4970-bdf2-f53235af63eb", "kanagawa", 3],
    ["athlete-e1725efc-9d40-51bc-acd6-caf6f373e934", "university-f95b7ec36d5f", 5],
  ] as const) {
    assert.ok(cards.some(a => a.id === id));
    const rows = athletePerformances(id).filter(r => reviewed.has(r.id));
    assert.equal(rows.length, count);
    assert.ok(rows.every(r => r.universityId === uid));
  }
});
