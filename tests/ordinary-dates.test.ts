import test from "node:test";
import assert from "node:assert/strict";
import { finishDate } from "../lib/best-performances.ts";

test("ordinary date labels show a range only for an uncertain day", () => {
  assert.equal(finishDate({ date: "2026-08-26" }), "2026-08-26");
  assert.equal(finishDate({ date: "2026-08-26", dateEnd: "2026-08-27" }), "2026-08-26 至 08-27");
  assert.equal(finishDate({ date: "2026-12-31", dateEnd: "2027-01-01" }), "2026-12-31 至 2027-01-01");
});
