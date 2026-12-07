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
