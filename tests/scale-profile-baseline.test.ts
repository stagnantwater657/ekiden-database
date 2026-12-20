import test from "node:test";
import assert from "node:assert/strict";
import historical from "../data/registry/entities.json" with {type:"json"};
import legacyProfiles from "../data/presentation/athlete-profiles.json" with {type:"json"};
import roster from "../data/registry/university-rosters.json" with {type:"json"};
import {database} from "../data/index.ts";
import {athleteArchive, searchAthleteDirectory} from "../lib/profiles.ts";

test("823 baseline IDs without physical profiles continue to have historical athlete archives", () => {
  const baselineProfileIds = new Set([...legacyProfiles.profiles, ...roster.profiles.slice(0,361)].map(p => p.athleteId));
  const previouslyRegistered = historical.athletes.slice(0, 990);
  assert.equal(previouslyRegistered.filter(a => !baselineProfileIds.has(a.id)).length, 823);
  // Record-scoped reassignment may leave later provisional cards without starts.
  const candidates = previouslyRegistered.filter(a => !baselineProfileIds.has(a.id));
  const directory = new Set(searchAthleteDirectory(database,"").map(a => a.id));
  for (const candidate of candidates) {
    const archive = athleteArchive(database,candidate.id);
    assert.ok(archive, candidate.id);
    assert.ok(directory.has(candidate.id));
    assert.ok(archive.athlete.name && archive.sources.length && archive.starts > 0,candidate.id);
  }
});
