import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { database } from "../data/index.ts";
import type { Database } from "../lib/model.ts";
import { getRepository } from "../lib/repository.ts";
import { priorSectionRecords } from "../lib/prior-records.ts";
import { historicalPresentation } from "../lib/history-checkpoints.ts";
import { validatePresentation } from "../lib/presentation.ts";
import { buildEditionScoreboard, formatGap, getResultHonors } from "../lib/scoreboard.ts";
import checkpoints from "../data/presentation/history-checkpoints.json" with { type: "json" };

test("Hakone 96–99 retain official places, movement and OP times across every exchange", () => {
  for (let year = 2020; year <= 2023; year++) {
    for (let leg = 1; leg <= 10; leg++) {
      const board = buildEditionScoreboard(database, `hakone-${year}`, leg)!;
      assert.equal(board.priorRecord?.status, "verified");
      assert.equal(board.rows.length, 21);
      const lead = board.rows.find(r => r.cumulative.rank === 1)!.cumulative.timeSeconds!;
      for (const { entry, cumulative: c } of board.rows) {
        assert.equal(c.mode, "official");
        assert.ok(c.timeSeconds && c.locator && c.sourceId);
        assert.ok(board.sources.some(s => s.id === c.sourceId));
        if (entry.rankingEligibility === "reference") {
          assert.deepEqual([c.rank, c.movement, c.gapSeconds], [null, null, null]);
        } else {
          assert.ok(c.rank);
          assert.equal(c.movement === null, leg === 1);
          assert.equal(c.gapSeconds, c.timeSeconds - lead);
        }
      }
    }
  }
});

test("2023 leg 9 separates Kishimoto's award from Nakamura's prior record", () => {
  const board = buildEditionScoreboard(database, "hakone-2023", 9)!;
  const row = board.rows.find(r => r.id === "hk23-result-01-9")!;
  assert.equal(row.timeSeconds, 4047);
  const { rank, movement, timeSeconds, gapSeconds } = row.cumulative;
  assert.deepEqual([rank, movement, timeSeconds, formatGap(gapSeconds)], [3, 5, 35066, "+06:33"]);
  assert.equal(board.priorRecord!.timeSeconds, 4035);
  assert.equal(board.priorRecord!.holders[0].resultId, "hk22-result-04-9");
  assert.equal(getResultHonors(row.id)?.sectionAward, true);
  assert.equal(getResultHonors(row.id)?.sectionRecord, false);
  const record = getResultHonors("hk23-result-02-5")!;
  assert.ok(record.sectionRecord && !record.sectionAward);
  const leg8 = buildEditionScoreboard(database, "hakone-2023", 8)!;
  const tied = leg8.rows.filter(r => r.cumulative.timeSeconds === 30977);
  assert.equal(tied.length, 2);
  for (const r of tied) {
    assert.equal(r.cumulative.rank, 6);
    assert.equal(r.cumulative.sourceId, "hakone-2023-full");
  }
});

const raw = readFileSync("data/history/archive.json");
const archive: Database = JSON.parse(raw.toString());
test("every historical checkpoint passes the official validator against its exact archive", () => {
  assert.equal(createHash("sha256").update(raw).digest("hex"), checkpoints.archiveSha256);
  const counts = new Map<string, number>();
  const feeds = new Set<string>();
  for (const edition of archive.editions) {
    const sections = archive.sections.filter(s => s.editionId === edition.id);
    const entries = archive.entries.filter(e => e.editionId === edition.id);
    const entryIds = new Set(entries.map(e => e.id));
    const results = archive.results.filter(r => entryIds.has(r.entryId));
    const source = archive.sources.find(s => s.id === edition.sourceId)!;
    const facts = historicalPresentation(edition, sections, entries, results, source);
    if (!facts) continue;
    const { supplement, sources } = facts;
    validatePresentation({ ...archive, editions: [edition], sections, entries, results }, [supplement], sources);
    for (const s of sources) {
      assert.match(s.revision!, /^SHA-256 [a-f0-9]{64}$/);
      feeds.add(s.url);
    }
    counts.set(edition.raceId, (counts.get(edition.raceId) ?? 0) + supplement.cumulative.length);
  }
  assert.equal(feeds.size, 198);
  assert.deepEqual(Object.fromEntries(counts), { hakone: 5833, "all-japan": 3414, izumo: 2145 });
});

test("archive ranks come from the correct checkpoint, including a pre-withdrawal split", async () => {
  const catalog = await getRepository().catalog();
  for (const [id, resultId] of Object.entries(checkpoints.priorResults)) {
    const target = priorSectionRecords.find(record => record.id === id)!;
    const holder = buildEditionScoreboard(catalog, target.editionId, target.sectionNumber)!.priorRecord!.holders[0];
    assert.equal(holder.resultId, resultId);
    assert.ok(catalog.athletes.some(a => a.id === holder.athleteId));
    assert.equal(target.holders[0].resultId, null);
  }
  const board = buildEditionScoreboard(catalog, "hakone-2019", 2)!;
  const tokai = board.rows.find(r => r.entry.finalRank === 1)!;
  assert.equal(tokai.cumulative.rank, 5);
  assert.equal(tokai.cumulative.timeSeconds, 7848);
  assert.ok(board.sources.some(s => s.id === tokai.cumulative.sourceId && s.url.endsWith("Sokuhou_030.json")));
  const aj = buildEditionScoreboard(catalog, "all-japan-2018", 1)!;
  const aoyama = aj.rows.find(r => r.id === "all-japan-2018-team-aoyama-gakuin-1")!;
  assert.deepEqual([aoyama.rank, aoyama.cumulative.rank], [3, 2]);
  const hosei = (leg: number) => buildEditionScoreboard(catalog, "izumo-2017", leg)!
    .rows.find(r => r.entry.id === "izumo-2017-team-university-29abf9102602");
  assert.equal(hosei(3)!.cumulative.rank, 7);
  assert.equal(hosei(4)?.cumulative.timeSeconds ?? null, null);
  const earlier = buildEditionScoreboard(catalog, "hakone-1997", 9)!;
  assert.equal(earlier.cumulativeMode, "unavailable");
  assert.ok(earlier.rows.every(r => r.cumulative.rank === null));
  const outbound = buildEditionScoreboard(catalog, "hakone-1997", 5)!;
  assert.ok(outbound.rows.some(r => r.cumulative.timeSeconds));
  assert.ok(outbound.rows.every(r => r.cumulative.rank === null));
});

test("history checkpoint JSON retains exact rank and time pairs", () => {
  assert.match(checkpoints.reviewedAt, /^\d{4}-\d{2}-\d{2}$/);
  const validEditions = new Set(archive.editions.map(e => e.id));
  for (const [editionId, points] of Object.entries(checkpoints.editions)) {
    assert.ok(validEditions.has(editionId), editionId);
    for (const [id, pair] of Object.entries(points)) {
      assert.ok(Array.isArray(pair) && pair.length === 2, id);
      const [place, seconds] = pair;
      assert.ok(place === null || (Number.isInteger(place) && place > 0), id);
      assert.ok(Number.isInteger(seconds) && seconds > 0, id);
    }
  }
});
