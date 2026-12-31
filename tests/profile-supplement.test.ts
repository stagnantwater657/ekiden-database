import test from "node:test";
import assert from "node:assert/strict";
import { officialProfile } from "../lib/roster-registry.ts";
import data from "../data/rosters/profile-supplements.json" with {type:"json"};

test("profile observations retain source provenance, dates and PB labels", () => {
  for (const profile of data.profiles) {
    assert.ok(officialProfile(profile.athleteId));
    for (const fact of [...profile.facts, ...profile.marks, ...profile.observations]) {
      assert.match(fact.source_url, /^https?:\/\//);
      assert.match(fact.snapshotSha256, /^[0-9a-f]{64}$/);
      assert.ok(fact.locator && fact.date);
    }
    for (const mark of profile.marks) assert.notEqual(mark.verification, "verified");
  }
});

test("roster evidence conforms to the declared JSON types", () => {
  assert.equal(data.schemaVersion, 1);
  assert.ok(Array.isArray(data.profiles));
  for (const profile of data.profiles) {
    assert.equal(typeof profile.athleteId, "string");
    for (const rows of [profile.facts, profile.marks, profile.observations]) {
      assert.ok(Array.isArray(rows));
      for (const row of rows) {
        for (const value of [row.field, row.stage, row.universityId, row.date, row.locator]) {
          assert.equal(typeof value, "string");
        }
        assert.ok(row.label == null || typeof row.label === "string");
        assert.ok(row.season === null || Number.isInteger(row.season));
      }
    }
    for (const fact of profile.facts) assert.equal(typeof fact.raw, "string");
    for (const mark of profile.marks) assert.equal(typeof mark.verification, "string");
    for (const { raw, context } of [...profile.marks, ...profile.observations]) {
      assert.ok(context === undefined || typeof context === "string");
      if (typeof raw === "string") continue;
      assert.ok(Array.isArray(raw));
      assert.ok(raw.every(v => typeof v === "string") ||
        raw.every(v => typeof v === "object" && v && typeof v.locator === "string" && typeof v.raw === "string"));
    }
  }
  for (const role of Object.values(data.roles)) {
    const { evidence } = role;
    for (const value of [role.name, role.status, evidence.raw, evidence.source_url,
      evidence.stage, evidence.locator, evidence.date]) assert.equal(typeof value, "string");
    assert.ok(evidence.label == null || typeof evidence.label === "string");
    assert.ok(Array.isArray(role.same_season_official_results));
  }
});
