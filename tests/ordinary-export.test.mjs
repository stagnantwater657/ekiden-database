import test from "node:test";
import assert from "node:assert/strict";
import store from "../data/performances/results.json" with { type: "json" };
import athletes from "../data/registry/ordinary-athletes.json" with { type: "json" };
import { ordinaryResultsStore, ordinaryAthleteStore } from "../lib/ordinary-data.ts";

test("ordinary results satisfy the exported JSON contract", () => {
  const strings = (obj, fields) => {
    for (const field of fields.split(" ")) assert.equal(typeof obj[field], "string", field);
  };
  assert.equal(store.schemaVersion, 1);
  assert.ok(Array.isArray(store.results) && Array.isArray(store.batches));
  for (const r of store.results) {
    strings(r, "id athleteId observedName registeredName universityId observedAffiliation meetId meetName date event surface variant round timeOriginal precision rankScope status");
    assert.equal(new Date(r.date).toISOString().slice(0, 10), r.date);
    if ("dateEnd" in r) {
      assert.equal(new Date(r.dateEnd).toISOString().slice(0, 10), r.dateEnd);
      assert.ok(r.dateEnd > r.date);
    }
    strings(r.source, "id url snapshotPath sha256 pointer");
    strings(r.identity, "marker ruleVersion sourceRecordId");
    const a = r.identity.approval;
    assert.ok(a === null || (typeof a === "object" && !Array.isArray(a)));
    assert.ok(Number.isFinite(r.distanceMetres) && Number.isSafeInteger(r.timeMilliseconds));
    for (const n of [r.heat, r.rank]) assert.ok(n === null || Number.isSafeInteger(n));
    assert.ok(r.indoor === null || typeof r.indoor === "boolean");
  }
  for (const batch of store.batches) {
    strings(batch, "id inputHash importedOn ruleVersion");
    assert.ok(Array.isArray(batch.recordIds) && batch.recordIds.every(id => typeof id === "string"));
  }
});

test("standalone data loader preserves the complete formal stores", () => {
  assert.deepEqual(ordinaryResultsStore, store);
  assert.deepEqual(ordinaryAthleteStore, athletes);
});
