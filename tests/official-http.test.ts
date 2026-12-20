import test from "node:test";
import assert from "node:assert/strict";
import { database } from "../data/index.ts";
import { validateDatabase } from "../lib/repository.ts";
import reviews from "../scripts/official_http.json" with { type: "json" };
import results from "../data/performances/results.json" with { type: "json" };

test("R11 registration references match the actual signed result row", () => {
  const http = database.sources.filter(s => s.url.startsWith("http://"));
  assert.ok(http.length);
  for (const s of http) {
    const row = results.results.find(r => r.source.url === s.url &&
      r.source.sha256 === s.revision && r.source.pointer === s.locator &&
      r.meetName === s.title && r.status === "finished");
    assert.ok(row);
    if (row.heat !== null) {
      assert.ok(Number.isInteger(row.heat) && row.heat > 0);
      continue;
    }
    // A missing heat is only valid for pinned single finals and road rankings.
    const page = /^\/pdf\/page\/([1-9]\d*)\//.exec(s.locator);
    assert.ok(page);
    assert.equal(row.rankScope, "overall");
    assert.ok(row.rank && row.rank > 0);
    assert.ok(reviews.some(rule => rule.url === s.url && rule.sha256 === s.revision &&
      rule.meet_name === s.title && rule.meet_id === row.meetId && rule.date === row.date &&
      rule.event === row.event && rule.variant === row.variant && rule.pages.includes(Number(page[1])) &&
      ((rule.layout === "rescan-road-hakodate" && row.round === "unknown" &&
        (row.event === "marathon" || row.event === "half-marathon")) ||
       (["rescan-track-regional", "rescan-track-nssu-single"].includes(rule.layout) &&
        row.event === "10000m" && row.round === "final") ||
       (["rescan-track21-kyushu", "rescan-track-2022-kyushu"].includes(rule.layout) &&
        (row.event === "5000m" || row.event === "10000m") && row.round === "final"))));
  }
});

test("R11 does not admit a different PDF, revision, page or historic source", () => {
  const row = database.sources.find(s => s.url.startsWith("http://"));
  assert.ok(row);
  for (const patch of [
    { url: row.url + "?other" }, { revision: "0".repeat(64) },
    { locator: "/pdf/page/999/line/1/slot/1" }, { title: "unrelated" },
  ]) {
    const sources = database.sources.map(s => s === row ? { ...s, ...patch } : s);
    assert.throws(() => validateDatabase({ ...database, sources }), /Invalid source metadata/);
  }
  const sources = database.sources.slice();
  sources[0] = { ...row, id: sources[0].id };
  assert.throws(() => validateDatabase({ ...database, sources }), /Invalid source metadata/);
});
