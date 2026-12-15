import test from "node:test";
import assert from "node:assert/strict";
import { athletePerformances, performanceImportBatches } from "../lib/performance-results.ts";
test("ordinary performance store is separately queryable and not a PB", () => {
  const results = athletePerformances("athlete-aj24-23-7");
  assert.equal(results.length, 8);
  assert.deepEqual(results.map(r => [r.date, r.event, r.timeOriginal]), [
    ["2026-12-12", "10000m", "30:23.11"], ["2026-11-08", "5000m", "14:36.04"],
    ["2026-11-07", "10000m", "29:29.99"], ["2026-11-01", "5000m", "14:46.81"],
    ["2026-09-23", "10000m", "31:46.69"], ["2026-08-12", "5000m", "15:01.54"],
    ["2026-02-22", "marathon", "2:40:38"], ["2026-02-01", "half-marathon", "1:04:24"],
  ]);
  assert.ok(results.every(r => r.source.sha256 && r.source.pointer && r.status === "finished"));
  assert.equal(performanceImportBatches()[0].recordIds.length, 29);
});
test("performance reads do not expose mutable storage", () => {
  const rows = athletePerformances("athlete-aj24-23-7");
  rows[0].meetName = "changed";
  assert.notEqual(athletePerformances("athlete-aj24-23-7")[0].meetName, "changed");
  assert.deepEqual(athletePerformances("unknown"), []);
});
