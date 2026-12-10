import ordinaryAthletes from "../data/registry/ordinary-athletes.json" with {type:"json"};
import { officialRosterRole } from "../lib/roster-registry.ts";
import test from "node:test";
import assert from "node:assert/strict";
import { database } from "../data/index.ts";
import roster from "../data/registry/university-rosters.json" with {type:"json"};
import historical from "../data/registry/entities.json" with {type:"json"};
import performance from "../data/performances/results.json" with {type:"json"};
import meets from "../data/performances/meet-specifications.json" with {type:"json"};
import { athleteArchive, searchAthleteDirectory, universityArchive } from "../lib/profiles.ts";
import { athletePerformances } from "../lib/performance-results.ts";
import { knownBests } from "../lib/best-performances.ts";
import { athleteSupplementFor } from "../lib/athlete-facts.ts";

test("all roster identities resolve through the search, profile, university and performance models", () => {
  const index = searchAthleteDirectory(database, "");
  const ids = new Set(index.map(a => a.id));
  assert.equal(ids.size, index.length);
  assert.equal(ids.size, historical.athletes.length + roster.athletes.length + ordinaryAthletes.athletes.length);
  assert.equal(new Set(roster.profiles.map(p => p.athleteId)).size, roster.profiles.length);
  const schools = new Map(roster.snapshots.map(s => [s.university_id, universityArchive(database, s.university_id)!]));
  for (const profile of roster.profiles) {
    const id = profile.athleteId;
    const archive = athleteArchive(database, id);
    assert.ok(archive, id);
    assert.equal(archive.supplement, athleteSupplementFor(id));
    assert.equal(searchAthleteDirectory(database, archive.athlete.name).filter(a => a.id === id).length, 1, id);
    for (const source of profile.identitySources) {
      assert.ok(archive.rosterAffiliations.some(e => e.sourceId === source.sourceId && e.university.id === source.universityId), id);
      assert.equal(schools.get(source.universityId)?.rosterAthletes.filter(a => a.id === id).length, officialRosterRole(id)?.status === "ROLE_UNCONFIRMED" ? 0 : 1, id);
    }
    const rows = athletePerformances(id);
    assert.deepEqual(rows.map(r => r.id).sort(), performance.results.filter(r => r.athleteId === id).map(r => r.id).sort());
    assert.ok(knownBests(rows, meets.meets).every(best => best.results.every(r => r.athleteId === id)));
  }
  assert.ok(roster.athletes.every(a => ids.has(a.id) && roster.profiles.some(p => p.athleteId === a.id)));
  assert.ok(performance.results.every(row => ids.has(row.athleteId)));
});
