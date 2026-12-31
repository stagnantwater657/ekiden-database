import assert from "node:assert/strict";
import test from "node:test";
import { canonicalAthleteId } from "../lib/athlete-merges.ts";
import { ordinaryResultsStore } from "../lib/ordinary-data.ts";
import { getRepository } from "../lib/repository.ts";
import { seasonSchools } from "../lib/season-schools.ts";
import { universitySeasonBests } from "../lib/university-season-bests.ts";

test("homepage counts match eligible personal season bests for every school", async () => {
  const db = await getRepository().catalog();
  const results = ordinaryResultsStore.results;
  const counts = new Map(seasonSchools(db, results).map(s => [s.id, s.counts]));
  const athletes = new Map(db.athletes.map(a => [a.id, a]));
  const identities = db.identities.filter(i => i.status === "needs-review");
  const season = results.filter(r => r.date >= "2026-04-01" && r.date < "2027-04-01");
  for (const [school, rows] of Map.groupBy(season, r => r.universityId)) {
    const ids = new Set(rows.map(r => canonicalAthleteId(r.athleteId)));
    const catalog = { athletes: [...ids].map(id => athletes.get(id)!), identities };
    const boards = universitySeasonBests(catalog, school, "2027-03-31", rows)
      .filter(board => board.season === 2026);
    const expected = ["5000m", "10000m", "half-marathon"].map((event, k) => {
      const marks = boards.filter(b => b.event === event).flatMap(b => b.rows);
      const byRunner = Map.groupBy(marks, r => r.athleteId);
      return [...byRunner.values()].filter(records => {
        const ms = Math.min(...records.map(r => r.marks[0].ms));
        return k === 0 ? ms <= 840000 : k === 1 ? ms >= 1680000 && ms < 1740000 : ms <= 3840000;
      }).length;
    });
    assert.deepEqual(counts.get(school) ?? [0, 0, 0], expected, school);
  }
});

test("pending identities and roles stay out of the counts without removing team appearances", async () => {
  const db = await getRepository().catalog();
  const finish = ordinaryResultsStore.results.find(r => r.athleteId === "athlete-hk25-17-2" &&
    r.event === "5000m" && r.timeOriginal === "13:37.28")!;
  const rows = [finish, { ...finish, athleteId: "athlete-e44ff157-f3c0-4f1b-9cdd-5968f78b4a2f" }];
  const teams = seasonSchools(db, rows);
  assert.ok(teams.some(team => team.races.some(Boolean)));
  assert.deepEqual(teams, seasonSchools(db, []));
});
