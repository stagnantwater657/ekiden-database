import test from "node:test";
import assert from "node:assert/strict";
import { athletePerformances, performanceImportBatches } from "../lib/performance-results.ts";
test("ordinary performance store is separately queryable and not a PB", () => {
  const results = athletePerformances("athlete-aj24-23-7");
  assert.equal(results.length, 2);
  assert.deepEqual(results.map(r => r.event).sort(), ["10000m", "5000m"]);
  assert.ok(results.every(r => r.source.sha256 && r.source.pointer && r.status === "finished"));
  assert.equal(performanceImportBatches()[0].recordIds.length, 29);
});
test("performance reads do not expose mutable storage", () => {
  const rows = athletePerformances("athlete-aj24-23-7");
  rows[0].meetName = "changed";
  assert.notEqual(athletePerformances("athlete-aj24-23-7")[0].meetName, "changed");
  assert.deepEqual(athletePerformances("unknown"), []);
});
