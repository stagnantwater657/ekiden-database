import assert from "node:assert/strict";
import test from "node:test";
import { batches } from "../data/index.ts";
import type { Database } from "../lib/model.ts";
import { searchAthleteDirectory } from "../lib/profiles.ts";
import { parseFilters } from "../lib/query.ts";
import { createFileRepository, getRepository } from "../lib/repository.ts";
import { dataset } from "./fixtures/legacy.ts";

const search = (params: Record<string, string>) =>
  getRepository().search(parseFilters(params));

async function allIds(params: Record<string, string>) {
  const first = await search(params);
  const ids = first.rows.map(row => row.id);
  for (let page = 2; page <= first.pageCount; page++) {
    const result = await search({ ...params, page: String(page) });
    ids.push(...result.rows.map(row => row.id));
  }
  assert.equal(ids.length, first.total);
  return ids.sort();
}

test("every edition is reachable by race and calendar year or season across pages", async () => {
  assert.ok(batches.length >= 22);
  for (const { edition, results } of batches) {
    const { id, raceId: race, year, seasonYear } = edition;
    const expected = results.map(row => row.id).sort();
    assert.deepEqual(await allIds({ race, year: String(year) }), expected, id);
    assert.deepEqual(await allIds({
      race, season: String(seasonYear), view: "university", pageSize: "50",
    }), expected, id);
    assert.deepEqual(await allIds({ edition: id }), expected, id);
  }
});

test("Hakone 2024 and 2025 stay distinct from the following January's race", async () => {
  for (const [year, season, total] of [["2024", "2023", 230], ["2025", "2024", 210]] as const) {
    const result = await search({ race: "hakone", year, season });
    assert.equal(result.total, total);
    assert.deepEqual(result.editions.map(e => e.id), [`hakone-${year}`]);
    assert.equal((await search({ race: "hakone", year, season: year })).total, 0);
  }
});

test("both searches find spellings, aliases, roster readings and confirmed historical names", async () => {
  const db = await getRepository().catalog();
  for (const [year, q, id] of [
    ["2024", "山崎　草太", "hk24-result-13-5"],
    ["2024", "v.キムタイ", "hk24-result-03-3"],
    ["2025", "山崎一吹", "hk25-result-04-6"],
    ["2025", "おがわらひかる", "hk25-result-01-10"],
    ["2020", "児玉陸斗", "hk20-result-09-7"],
    ["2023", "伊予田達弥", "hk23-result-02-3"],
  ]) {
    const athlete = db.results.find(row => row.id === id)!.athleteId;
    assert.ok(searchAthleteDirectory(db, q).some(a => a.id === athlete), q);
    const result = await search({ race: "hakone", year, q });
    assert.ok(result.rows.some(row => row.id === id && row.athleteId === athlete), q);
  }
});

test("observations never leak to namesakes, candidates or another catalog", async () => {
  const db: Database = structuredClone(dataset);
  const [first, second] = db.identities;
  const a = db.athletes.find(row => row.id === first.athleteId)!;
  const b = db.athletes.find(row => row.id === second.athleteId)!;
  b.name = a.name;
  first.status = "confirmed";
  first.observedName = "Confirmed spelling";
  first.evidenceSourceIds = db.sources.slice(0, 2).map(source => source.id);
  second.status = "needs-review";
  second.observedName = "Pending spelling";
  second.candidateIds = [a.id];
  const repo = createFileRepository(db);
  const find = (q: string, athlete = "") => repo.search(parseFilters({ q, athlete }));
  assert.deepEqual(searchAthleteDirectory(db, first.observedName).map(row => row.id), [a.id]);
  assert.equal((await find(first.observedName, b.id)).total, 0);
  assert.equal((await find(second.observedName)).total, 0);
  assert.deepEqual(searchAthleteDirectory(db, second.observedName), []);
  assert.deepEqual(searchAthleteDirectory(dataset, first.observedName), []);
  const mismatched = structuredClone(db);
  mismatched.identities[0].recordId = second.recordId;
  assert.deepEqual(searchAthleteDirectory(mismatched, first.observedName), []);
});

test("school filtering follows each documented start without changing selection teams or ranks", async () => {
  const db = await getRepository().catalog();
  const entries = new Map(db.entries.map(entry => [entry.id, entry]));
  const bySchool = new Map<string, string[]>();
  for (const row of db.results) {
    const school = row.representingUniversityId ?? entries.get(row.entryId)!.universityId;
    if (!school) continue;
    const ids = bySchool.get(school) ?? [];
    ids.push(row.id);
    bySchool.set(school, ids);
  }
  for (const [university, ids] of bySchool) {
    assert.deepEqual(await allIds({ university, pageSize: "50" }), ids.sort(), university);
  }

  const filters = { race: "hakone", year: "2025", team: "team-kanto-selection" };
  const team = await search(filters);
  assert.equal(team.total, 10);
  const selected = await search({ ...filters, university: "university-a3923202960f", q: "片川祐大" });
  const start = team.rows.find(row => row.id === "hk25-result-21-1")!;
  assert.equal(start.university, null);
  assert.deepEqual(selected.rows, [start]);
  assert.equal((await search({ ...filters, year: "2024" })).total, 0);
});
