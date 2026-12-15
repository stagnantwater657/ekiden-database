import test from "node:test";
import assert from "node:assert/strict";
import { database } from "../data/index.ts";
import { validateDatabase } from "../lib/repository.ts";
import results from "../data/performances/results.json" with { type: "json" };

test("R11 registration references match the actual signed result row", () => {
  const http = database.sources.filter(s => s.url.startsWith("http://"));
  assert.ok(http.length);
  for (const s of http) {
    assert.ok(results.results.some(r => r.source.url === s.url &&
      r.source.sha256 === s.revision && r.source.pointer === s.locator &&
      r.meetName === s.title && r.heat !== null && r.status === "finished"));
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
