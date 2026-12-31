import assert from "node:assert/strict";
import test from "node:test";
import { database } from "../data/index.ts";
import manifest from "../data/registry/athlete-merges.json" with { type: "json" };
import performances from "../data/performances/results.json" with { type: "json" };
import { athleteSupplementFor } from "../lib/athlete-facts.ts";
import { officialProfile, rosterProfile } from "../lib/roster-registry.ts";
import { canonicalAthleteId, mergedCatalog, type ReviewedGroup } from "../lib/athlete-merges.ts";
import { athletePerformances, universityFinishers } from "../lib/performance-results.ts";
import { athleteArchive, athleteDirectoryRows, searchAthleteDirectory } from "../lib/profiles.ts";
import { parseFilters } from "../lib/query.ts";
import { getRepository, validateDatabase } from "../lib/repository.ts";

test("the published catalog resolves the approved IDs without changing the archive or any race facts", async () => {
  const before = structuredClone(database);
  const published = await getRepository().catalog();
  const db = mergedCatalog(database);
  // The older archive is append-only. Every reviewed row must survive unchanged.
  for (const key of ["athletes", "results", "identities", "editions", "entries", "sections"] as const)
    assert.deepEqual(published[key].slice(0, db[key].length), db[key]);
  validateDatabase(db);
  const aliases = new Map(manifest.groups.flatMap(g =>
    [...g.sameSchoolIds, ...g.selectionIds].map(id => [id, g.primaryId] as const)));
  assert.equal(manifest.groups.length, 22);
  assert.equal(aliases.size, 35);
  const pairs = [...manifest.ordinaryRedirects, ...manifest.editionRedirects];
  const spellings = new Map(pairs.filter(r => r.name !== r.retiredName).map(r => [r.primaryId, r.retiredName]));
  for (const { retiredId, primaryId } of pairs) aliases.set(retiredId, primaryId);
  assert.ok(performances.results.every(r => !aliases.has(r.athleteId)));
  const reviewed = new Map(manifest.reviewedGroups.map(g => [g.primaryId, g]));
  const reviewedOld = new Set<string>();
  for (const g of reviewed.values()) {
    for (const old of g.retired) {
      aliases.set(old.id, g.primaryId);
      reviewedOld.add(old.id);
    }
  }
  assert.equal(reviewed.size, 65 + 26);
  assert.equal(reviewedOld.size, 77 + 33);
  const guestStarts = new Set<string>();
  for (const { appearances } of manifest.guestReturns) {
    for (const r of appearances) {
      guestStarts.add(r.resultId);
      if (r !== appearances[0]) aliases.set(r.id, appearances[0].id);
    }
  }
  assert.equal(guestStarts.size, 14);
  assert.equal(aliases.size, 130 + 33);
  for (const id of aliases.keys()) {
    assert.ok(!athleteSupplementFor(id) && !rosterProfile(id) && !officialProfile(id), id);
  }
  assert.deepEqual(db.athletes, before.athletes.filter(a => !aliases.has(a.id)).map(a => {
    const recovered = recoveredNames.get(a.id);
    if (recovered) return { ...a, name: recovered, aliases: [a.name] };
    const alias = spellings.get(a.id);
    const g = reviewed.get(a.id);
    if (g) {
      const name = ("displayName" in g && g.displayName) || a.name;
      const names = new Set([a.name, ...(a.aliases ?? []), ...g.retired.map(r => r.name)]);
      names.delete(name);
      return { ...a, name, aliases: [...names] };
    }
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
    const candidates = old.recordId === "aj25-result-03-1" ? ["athlete-aj26-03-1"] :
      old.status === "needs-review" && (reviewedOld.has(old.athleteId) || guestStarts.has(old.recordId))
        ? [aliases.get(old.athleteId) ?? old.athleteId] : old.candidateIds;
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

test("reviewed cards preserve every race, school roster and bookmark without duplicate finishes", async () => {
  const db = await getRepository().catalog();
  const before = structuredClone(performances.results);
  const coreIds = new Set(database.results.map(r => r.id));
  for (const g of manifest.reviewedGroups) {
    const { primaryId, universityId } = g;
    const ids = new Set([primaryId, ...g.retired.map(r => r.id)]);
    const visible = db.athletes.filter(a => ids.has(a.id));
    assert.deepEqual(visible.map(a => a.id), [primaryId]);
    const [row] = athleteDirectoryRows(db, visible);
    const raw = before.filter(r => ids.has(r.athleteId));
    const finishes = athletePerformances(primaryId);
    assert.equal(row.finishedCount, raw.length);
    const historical = db.results.filter(r => r.athleteId === primaryId &&
      !coreIds.has(r.id));
    assert.equal(row.starts.length, database.results.filter(r => ids.has(r.athleteId)).length + historical.length);
    const school = universityFinishers(universityId).filter(a => ids.has(a.id));
    assert.deepEqual(school, raw.length ? [{ id: primaryId, name: row.athlete.name, finishes: raw.length }] : []);
    const expected = new Map(raw.map(r => [r.id, r]));
    assert.equal(finishes.length, expected.size);
    for (const r of finishes) {
      assert.deepEqual(r, { ...expected.get(r.id), athleteId: primaryId, registeredName: row.athlete.name });
      expected.delete(r.id);
    }
    for (const old of g.retired) {
      assert.equal(parseFilters({ athlete: old.id }).athlete, primaryId);
      assert.ok(searchAthleteDirectory(db, old.name).some(a => a.id === primaryId));
      assert.deepEqual(athletePerformances(old.id), finishes);
    }
  }
  assert.deepEqual(performances.results, before);
  const matches = (name: string) => searchAthleteDirectory(db, name).map(a => a.id);
  assert.deepEqual(matches("キムタイ"), ["athlete-aj24-06-3"]);
  const kimutai = athleteArchive(db, "athlete-aj24-06-3")!;
  assert.equal(kimutai.starts, 10);
  assert.equal(kimutai.needsReview, false);
  const debut = kimutai.groups.flatMap(g => g.rows).find(r => r.id === "hk23-result-13-3")!;
  assert.equal(debut.edition.id, "hakone-2023");
  assert.equal(debut.section.number, 3);
  assert.equal(debut.grade, "1");
  assert.equal(debut.timeSeconds, 3761);
  assert.equal(debut.rank, 11);
  assert.equal(debut.university?.id, "josai");
  assert.deepEqual(matches("アロン キプランガット"), ["athlete-iz26-10-3"]);
  assert.equal(matches("森下翔太").length, 2);
  const namesakes = matches("佐藤匠");
  assert.equal(namesakes.length, 3);
  assert.ok(namesakes.includes("athlete-history-hk-5576"));
  assert.deepEqual(matches("Tyler Berg"), ["athlete-iz24-21-3"]);
});

test("returning guests keep their original team with no inferred school", async () => {
  const db = await getRepository().catalog();
  for (const { appearances, name } of manifest.guestReturns) {
    const id = appearances[0].id;
    assert.deepEqual(searchAthleteDirectory(db, name).map(a => a.id), [id]);
    const archive = athleteArchive(db, id)!;
    assert.equal(archive.starts, appearances.length);
    for (const r of archive.groups.flatMap(g => g.rows)) {
      assert.equal(r.team.kind, "overseas-selection");
      assert.equal(r.university, null);
      assert.equal(r.representingUniversityId ?? null, null);
    }
    for (const a of appearances) assert.equal(canonicalAthleteId(a.id), id);
  }
  const plan = structuredClone(manifest);
  plan.guestReturns[0].appearances[0].seconds++;
  assert.throws(() => mergedCatalog(database, plan), /Conflicting guest/);
});

test("reviewed groups reject overlapping cards and mismatched school, DNS and selection proofs", () => {
  const reject = (mutate: (g: ReviewedGroup[]) => void, reason: RegExp) => {
    const plan = structuredClone(manifest);
    mutate(plan.reviewedGroups);
    assert.throws(() => mergedCatalog(database, plan), reason);
  };
  reject(g => g.push(g[0]), /Overlapping/);
  reject(g => { g[0].universityId = "soka"; }, /affiliation/);
  reject(g => { g[0].retired[0].sourceId = "other"; }, /Mismatched/);
  reject(g => { g[16].retired[0].dns!.locator += "1"; }, /DNS/);
  reject(g => { g[17].retired[0].reuse = true; }, /DNS/);
  reject(g => { g.find(x => x.primaryId === "athlete-aj23-10-8")!.retired[0].selection![0].resultId = "wrong"; }, /school evidence/);
  reject(g => { g.find(x => x.primaryId === "athlete-aj23-10-8")!.retired[0].selection![0].universityId = "josai"; }, /school evidence/);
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
    ["小川海里", "athlete-aj23-19-1", 3, [["2026-11-08", "14:20.18"], ["2026-10-03", "14:24.91"], ["2026-06-20", "31:34.95"], ["2026-05-09", "14:52.10"],
      ["2025-06-21", "32:38.23"], ["2025-02-02", "1:04:19"],
      ["2024-11-09", "29:56.27"], ["2024-04-28", "14:26.79"], ["2024-03-10", "01:05:02"],
      ["2022-03-27", "31:42.80"], ["2021-10-24", "14:49.94"]], null],
    ["阿部祥典", "athlete-aj23-19-3", 4, [["2026-11-08", "14:35.53"], ["2026-09-26", "14:50.47"], ["2026-06-20", "30:36.49"], ["2026-05-09", "14:42.43"],
      ["2025-06-21", "31:08.37"], ["2025-04-18", "30:39.75"],
      ["2024-05-26", "15:09.19"], ["2024-04-28", "14:39.64"], ["2024-02-17", "30:34.75"], ["2023-05-28", "14:46.32"],
      ["2022-11-26", "15:24.79"], ["2022-10-22", "32:30.88"], ["2022-03-27", "31:39.25"],
      ["2021-11-14", "16:08.04"], ["2021-10-03", "15:12.45"]], "東海学連選抜"],
    ["吉原諒", "athlete-aj23-19-4", 5, [["2026-11-29", "29:40.22"], ["2026-11-08", "14:06.68"], ["2026-10-17", "14:17.06"], ["2026-10-03", "14:27.64"], ["2026-06-20", "30:53.54"], ["2026-05-07", "30:17.30"], ["2026-04-18", "14:28.66"], ["2026-02-14", "30:46.41"], ["2026-02-14", "15:24.65"],
      ["2025-11-15", "29:31.03"], ["2025-09-14", "15:13.59"], ["2025-06-21", "30:43.81"], ["2025-04-20", "15:04.41"],
      ["2024-11-10", "14:18.12"], ["2024-05-24", "31:04.70"], ["2024-04-27", "14:59.22"], ["2024-02-17", "14:52.28"],
      ["2022-11-26", "14:58.75"], ["2021-12-05", "15:05.84"]], "東海学連選抜"],
    ["藤本悠太郎", "athlete-aj23-25-1", 3, [["2026-11-07", "29:32.75"], ["2026-09-26", "29:47.09"], ["2026-06-06", "31:06.83"], ["2026-05-08", "30:50.85"], ["2026-05-04", "14:47.72"],
      ["2025-08-19", "33:02.09"], ["2025-06-05", "30:51.67"], ["2025-05-18", "30:06.78"], ["2025-05-04", "14:27.24"],
      ["2024-09-29", "14:23.72"], ["2024-08-13", "15:31.95"], ["2024-08-12", "32:56.70"], ["2024-05-12", "31:24.43"], ["2024-04-13", "14:53.45"],
      ["2022-09-23", "31:46.25"], ["2022-06-19", "33:07.84"], ["2022-05-22", "31:59.29"], ["2021-06-27", "16:00.27"]], "日本学連選抜"],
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
  const historicalSelection = athleteArchive(db, "athlete-aj23-19-4")!.groups
    .flatMap(g => g.rows).find(r => r.id === "aj22-result-27-5")!;
  assert.equal(historicalSelection.team.name, "東海学連選抜");
  assert.equal(historicalSelection.status, "reference");
  assert.equal(historicalSelection.university, null);
  assert.equal(historicalSelection.representingUniversityId, "nagoya");
  assert.equal(historicalSelection.timeSeconds, 2419);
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

const risshoRunner = "athlete-646fa882-4f39-5d8c-be99-2ef9bd88ccf6";
const recoveredNames = new Map([
  [risshoRunner, "ディビッド・グレ"],
  ["athlete-04e3c0e4-4737-50af-8c3a-353e6f29d882", "岩渕 琉已"],
  ["athlete-da72789c-8056-5ab0-8820-23dd9a3f8018", "西村 昂琉"],
  ["athlete-f4c7a58d-437a-5a8c-98c3-74ffb6b8eb2d", "大田 陸斗"],
  ["athlete-548e3ad4-1f3d-5890-b324-4c997adf629f", "栁沼 大輝"],
  ["athlete-e1982987-890a-5473-932f-145cf94351db", "斉藤 圭祐"],
  ["athlete-144960ce-ee06-5187-89ca-f385f18e4b6a", "梅田 流磨"],
  ["athlete-9fd9fd2b-96bb-583d-8642-3e05f097f364", "澤井 昂希"],
  ["athlete-a42500b4-f6ea-5ab5-94e7-3c2aa005b5d8", "前濵 快"],
  ["athlete-5f1e0951-aa8d-5908-a592-d0457b0ef1c5", "髙田 雄河"],
  ["athlete-7fc30b8d-649b-50c9-a3dd-49b4a43f1f25", "髙橋 希良"],
  ["athlete-1521281a-500d-5842-9a51-eecbaae259a0", "山﨑 亮汰"],
]);

test("recovered full names use the old ID and leave source names unchanged", async () => {
  const db = await getRepository().catalog();
  for (const [id, name] of recoveredNames) {
    const raw = performances.results.filter(r => r.athleteId === id);
    const card = db.athletes.find(a => a.id === id)!;
    assert.equal(card.name, name);
    assert.ok(card.aliases?.includes(raw[0].registeredName));
    if (id === risshoRunner) {
      const finishes = raw.filter(r => r.date === "2025-10-04" || r.date === "2025-12-20");
      assert.deepEqual(finishes.map(r => [r.observedName, r.timeOriginal]), [
        ["ディビッド　グレ", "30:50.83"],
        ["ディビッド グレ", "14:38.86"],
      ]);
      assert.equal(new Set(finishes.map(r => r.source.sha256)).size, 2);
      assert.ok(finishes.every(r => r.observedName.replace(/[ 　]/u, "・") === name));
    } else {
      assert.ok(raw.some(r => r.observedName === name));
    }
    assert.ok(raw.every(r => r.registeredName !== name));
    const projected = athletePerformances(id);
    assert.equal(projected.length, raw.length);
    assert.ok(projected.every(r => r.registeredName === name && r.athleteId === id &&
      raw.find(o => o.id === r.id)?.observedName === r.observedName));
    assert.ok(universityFinishers(raw[0].universityId).some(r => r.id === id && r.name === name));
  }
});
