import assert from "node:assert/strict";
import test from "node:test";
import archive from "../data/presentation/history-checkpoints.json" with { type: "json" };
import { historicalOutbound, type HistoricalOutboundPoint } from "../lib/historical-outbound.ts";
import { getRepository } from "../lib/repository.ts";

const db = await getRepository().catalog();
const edition = (id: string) => db.editions.find(e => e.id === id)!;

test("only published fifth-exchange times appear on historical Hakone finals", () => {
  const points = archive.editions as Record<string, Record<string, (number | null)[]>>;
  const totals = { direct: 0, station: 0, reference: 0, laterWithdrawal: 0 };
  const missing = [];
  for (const race of db.editions.filter(e => e.historical && e.raceId === "hakone")) {
    const stage = historicalOutbound(db, race);
    const leg = db.sections.find(s => s.editionId === race.id && s.number === 5)!;
    const starts = db.results.filter(r => r.sectionId === leg.id && points[race.id]?.[r.id]);
    if (!starts.length) {
      assert.equal(stage, null);
      missing.push(race.id);
      continue;
    }
    assert.ok(stage);
    assert.equal(stage.checkpoint, race.number >= 74);
    assert.equal(stage.points.size, starts.length);
    const source = stage.checkpoint ? `ntv-${leg.id}-sogou` : race.sourceId;
    assert.ok(stage.sources.some(item => item.id === source));
    for (const row of starts) {
      const point: HistoricalOutboundPoint = stage.points.get(row.entryId)!;
      assert.equal(point.timeSeconds, points[race.id][row.id][1]);
      assert.match(point.locator, stage.checkpoint ? /RECORD\.SOGOU/ : /往路タイム/);
      assert.deepEqual(Object.keys(point).sort(), ["locator", "timeSeconds"]);
      totals[stage.checkpoint ? "station" : "direct"]++;
      const entry = db.entries.find(e => e.id === row.entryId)!;
      if (entry.status === "reference") totals.reference++;
      if (entry.status === "did-not-finish") totals.laterWithdrawal++;
      assert.equal(entry.stages, undefined);
    }
  }
  assert.deepEqual(missing.sort(), ["hakone-1924", "hakone-1926"]);
  assert.deepEqual(totals, { direct: 873, station: 414, reference: 8, laterWithdrawal: 5 });
});

test("a partial archive leaves gaps and other races or regular editions keep their own stages", () => {
  const first = historicalOutbound(db, edition("hakone-1920"))!;
  assert.equal(first.points.size, 2);
  assert.equal(first.points.get("hakone-1920-team-university-07830b68b074")?.timeSeconds, 27036);
  assert.ok(db.entries.some(e => e.editionId === "hakone-1920" && !first.points.has(e.id)));
  for (const id of ["izumo-2018", "all-japan-2018", "hakone-2020", "hakone-2026"]) {
    assert.equal(historicalOutbound(db, edition(id)), null);
  }
});
