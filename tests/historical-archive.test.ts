import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { database } from "../data/index.ts";
import { canonicalAthleteId, mergedCatalog } from "../lib/athlete-merges.ts";
import { withHistory } from "../lib/history.ts";
import type { Database } from "../lib/model.ts";
import { athleteArchive, searchAthleteDirectory } from "../lib/profiles.ts";
import { parseFilters } from "../lib/query.ts";
import { getRepository } from "../lib/repository.ts";
import { sectionLeaders } from "../lib/section-leaders.ts";

const archive: Database = JSON.parse(readFileSync("data/history/archive.json", "utf8"));
const core = mergedCatalog(database);

test("the official archive extends, never replaces, all three series", async () => {
  const db = await getRepository().catalog();
  assert.deepEqual(db, withHistory(core, archive));
  assert.equal(db.editions.length, 151);
  assert.equal(db.athletes.length, core.athletes.length + 8480);
  assert.equal(db.results.length, 23779);
  assert.equal(archive.results.filter(r => r.timeSeconds !== null).length, 19657);
  const ivy = archive.results.filter(r => r.entryId.endsWith("-team-6d11fce7a336"));
  assert.equal(ivy.filter(r => r.locator?.includes("原榜母校")).length, 24);
  assert.ok(ivy.every(r => r.representingUniversityId === null));
  const registered = new Set(core.athletes.map(a => a.id));
  const registeredIds = archive.results.map(r => r.athleteId).filter(id => registered.has(canonicalAthleteId(id)));
  assert.equal(new Set(registeredIds).size, 191);
  assert.equal(new Set(registeredIds.map(canonicalAthleteId)).size, 190);
  for (const [race, start, count, rows] of [
    ["hakone", 1, 95, 14000], ["all-japan", 34, 17, 3532], ["izumo", 13, 17, 2163],
  ] as const) {
    const editions = archive.editions.filter(e => e.raceId === race);
    assert.equal(editions.length, count);
    assert.equal(Math.min(...editions.map(e => e.number)), start);
    assert.equal(archive.results.filter(r => r.sectionId.startsWith(race + "-")).length, rows);
    for (const e of editions) {
      const result = await getRepository().search(parseFilters({ race, year: String(e.year) }));
      assert.equal(result.total, archive.results.filter(r => r.sectionId.startsWith(e.id + "-")).length);
      assert.deepEqual(result.editions.map(item => item.id), [e.id]);
    }
  }
  assert.ok(!db.editions.some(e => e.raceId === "izumo" && [2014, 2020].includes(e.year)));
});

test("inaugural Hakone, historical names, and missing starts stay distinct", async () => {
  const db = await getRepository().catalog();
  const athlete = searchAthleteDirectory(db, "山下馬之介").find(a => a.id === "athlete-history-hk-156")!;
  assert.equal(athlete.name, "山下 馬之介");
  const starts = athleteArchive(db, athlete.id)!.groups.flatMap(g => g.rows);
  const debut = starts.find(s => s.edition.number === 1)!;
  assert.deepEqual([debut.team.name, debut.timeSeconds, debut.grade, debut.rank],
    ["東京高等師範学校", 5100, null, 1]);
  assert.ok(starts.some(s => s.edition.id === "hakone-1921"));
  assert.equal(db.results.filter(r => r.sectionId === "hakone-1920-s9").length, 3);
  assert.ok(!archive.athletes.some(a => /大学[0-9０-９]|不明|[?■�]/.test(a.name)));
  const linked = searchAthleteDirectory(db, "Gitau Daniel");
  assert.equal(linked.length, 1);
  assert.equal(linked[0].id, "athlete-history-hk-5633");
});

test("duplicate primary records are reconciled against the contemporary team order", async () => {
  const db = await getRepository().catalog();
  const names = new Map(db.athletes.map(a => [a.id, a.name]));
  for (const [section, name, seconds, rank] of [
    [6, "皆倉 一馬", 3653, 10], [7, "植木 崇行", 3912, 2], [9, "村上 貴彦", 4481, 17],
  ] as const) {
    const row = db.results.find(r => r.sectionId === "hakone-2007-s" + section && names.get(r.athleteId) === name)!;
    assert.deepEqual([row.timeSeconds, row.rank], [seconds, rank]);
    assert.ok(db.sources.find(s => s.id === row.sourceId)?.url.startsWith("https://www.ntv.co.jp/"));
  }
  assert.ok(!db.results.some(r => r.athleteId === "athlete-history-hk-174" && r.sectionId.startsWith("hakone-2007-")));
});

test("ranked finishers in each archived leg are in nondecreasing time order", () => {
  const ranked = archive.results.filter(r => r.status === "finished");
  for (const [id, rows] of Map.groupBy(ranked, row => row.sectionId)) {
    rows.sort((a, b) => a.rank! - b.rank!);
    for (let i = 1; i < rows.length; i++) {
      const prev = rows[i - 1], cur = rows[i];
      assert.ok(prev.timeSeconds! <= cur.timeSeconds!, id);
      if (prev.rank === cur.rank) assert.equal(prev.timeSeconds, cur.timeSeconds, id);
    }
  }
});

test("Hakone comparisons respect each official cutoff and keep boundary ties", async () => {
  const db = await getRepository().catalog();
  for (const [index, first] of [55, 59, 55, 93, 93, 91, 62, 55, 59, 75].entries()) {
    const board = sectionLeaders(db, "hakone", index + 1, "athletes")!;
    assert.equal(board.years[0], 1924 + first);
    assert.equal(new Set(board.rows.map(r => r.athleteId)).size, board.rows.length);
    assert.ok(board.rows.every(r => r.place <= 100 && r.edition.number >= first && r.timeSeconds > 0));
  }
  const two = sectionLeaders(db, "hakone", 2, "athletes")!;
  assert.equal(two.rows.length, 103);
  assert.equal(two.rows.filter(r => r.place === 99).length, 5);
  assert.ok(two.rows.some(r => r.edition.year < 2020));
});

test("a stale import, cross-edition link or unsupported identity cannot silently change the catalog", () => {
  assert.throws(() => withHistory(core, { ...archive, editions: [...archive.editions, archive.editions[0]] }), /duplicate/i);
  assert.throws(() => withHistory(core, { ...archive, sections: archive.sections.slice(1) }), /Missing historical section/);
  const row = archive.results[0];
  const changed = (fields: object) => ({ ...archive, results: [{ ...row, ...fields }, ...archive.results.slice(1)] });
  assert.throws(() => withHistory(core, changed({ sectionId: "hakone-1920-s1" })), /relation/);
  assert.throws(() => withHistory(core, changed({ timeSeconds: null, status: "finished" })), /section result/);
  assert.throws(() => withHistory(core, { ...archive, identities: archive.identities.slice(1) }), /Missing historical identity/);
});

test("confirmed historical starts follow reviewed same-school cards without editing the archive", () => {
  const original = structuredClone(archive);
  const view = withHistory(core, archive);
  const redirected = archive.results.filter(r => canonicalAthleteId(r.athleteId) !== r.athleteId);
  assert.equal(redirected.length, 18);
  assert.equal(new Set(redirected.map(r => r.athleteId)).size, 9);
  for (const r of redirected) {
    const athleteId = canonicalAthleteId(r.athleteId);
    const identity = archive.identities.find(d => d.recordId === r.id)!;
    assert.equal(identity.athleteId, r.athleteId);
    assert.equal(identity.status, "confirmed");
    assert.deepEqual(view.results.find(x => x.id === r.id), { ...r, athleteId });
    assert.deepEqual(view.identities.find(d => d.recordId === r.id), { ...identity, athleteId });
  }
  assert.deepEqual(archive, original);
  const first = redirected[0];
  const altered = (change: object) => ({ ...archive, identities: archive.identities.map(d =>
    d.recordId === first.id ? { ...d, ...change } : d) });
  assert.throws(() => withHistory(core, altered({ athleteId: canonicalAthleteId(first.athleteId) })), /identity/);
  assert.throws(() => withHistory(core, altered({ status: "new" })), /identity/);
  const invalid = { ...archive, results: archive.results.map(r =>
    r.id === first.id ? { ...r, athleteId: "athlete-aj19-15-3" } : r) };
  assert.throws(() => withHistory(core, invalid), /relation/);
});
