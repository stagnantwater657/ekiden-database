import test from "node:test";
import assert from "node:assert/strict";
import { athletePerformances, performanceImportBatches } from "../lib/performance-results.ts";
test("ordinary performance store is separately queryable and not a PB", () => {
  const results = athletePerformances("athlete-aj24-23-7");
  assert.equal(results.length, 26);
  assert.deepEqual(results.map(r => [r.date, r.event, r.timeOriginal]), [
    ["2026-12-12", "10000m", "30:23.11"], ["2026-11-08", "5000m", "14:36.04"],
    ["2026-11-07", "10000m", "29:29.99"], ["2026-11-01", "5000m", "14:46.81"],
    ["2026-09-23", "10000m", "31:46.69"], ["2026-08-12", "5000m", "15:01.54"],
    ["2026-02-22", "marathon", "2:40:38"], ["2026-02-01", "half-marathon", "1:04:24"],
    ["2025-11-16", "5000m", "14:22.15"], ["2025-06-15", "5000m", "14:58.49"],
    ["2025-05-11", "5000m", "14:41.28"], ["2025-05-09", "10000m", "30:25.81"],
    ["2025-04-27", "5000m", "14:27.14"], ["2025-03-02", "marathon", "2:15:38"],
    ["2025-02-02", "half-marathon", "1:03:38"],
    ["2024-12-21", "5000m", "15:34.98"], ["2024-12-07", "5000m", "15:06.98"],
    ["2024-12-01", "10000m", "30:23.44"], ["2024-09-13", "10000m", "31:00.04"],
    ["2024-07-15", "5000m", "14:45.27"], ["2024-07-06", "5000m", "14:53.13"],
    ["2024-05-10", "10000m", "32:00.28"],
    ["2024-04-14", "5000m", "15:18.82"], ["2024-02-04", "half-marathon", "1:07:21"],
    ["2023-03-12", "half-marathon", "1:10:41"], ["2023-02-05", "half-marathon", "1:09:43"],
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
