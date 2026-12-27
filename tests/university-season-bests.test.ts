import test from "node:test";
import assert from "node:assert/strict";
import type { Performance } from "../lib/best-performances.ts";
import { schoolRankingView, universitySeasonBests } from "../lib/university-season-bests.ts";

const primary = "athlete-iz24-13-5";
const retired = "athlete-aj25-18-5";
const roleUnconfirmed = "athlete-e44ff157-f3c0-4f1b-9cdd-5968f78b4a2f";
const db = {
  athletes: [primary, "a", "b", "pending", roleUnconfirmed].map(id => ({ id, name: "同名" })),
  identities: [{ athleteId: "pending", status: "needs-review" as const }],
};
function finish(id: number, change: Partial<Performance> = {}): Performance {
  return {
    id: "r" + id, athleteId: primary, universityId: "school", meetId: "meet-" + id,
    meetName: "Meet " + id, date: "2026-03-31", event: "5000m", surface: "track",
    distanceMetres: 5000, indoor: null, variant: "regular", heat: 3, round: "final",
    timeMilliseconds: 840100, timeOriginal: "14:00.10", precision: "centisecond",
    rank: 7, rankScope: "group", status: "finished",
    source: { id: "source-" + id, url: "https://example.jp/results", pointer: "/line/" + id, sha256: "a".repeat(64) },
    ...change,
  };
}
const rank = (rows: Performance[]) => universitySeasonBests(db, "school", "2026-12-31", rows, []);
const slower = { timeOriginal: "14:01.05", timeMilliseconds: 841050 };

test("reviewed IDs share one place, equal times retain all sources, and names never merge people", () => {
  const alias = finish(2, { athleteId: retired, precision: "decisecond", timeOriginal: "14:00.1", date: "2026-01-03" });
  const rows = [finish(1), alias, finish(3, { athleteId: "a" }), finish(4, { athleteId: "b", ...slower }),
    finish(5, { athleteId: retired, ...slower })];
  const [group] = rank(rows);
  assert.deepEqual(group.rows.map(r => [r.rank, r.athleteId]), [[1, "a"], [1, primary], [3, "b"]]);
  assert.deepEqual(group.rows[1].marks.map(m => [m.time, m.locator]),
    [["14:00.1", "/line/2"], ["14:00.10", "/line/1"]]);
  assert.equal(alias.athleteId, retired);
  assert.deepEqual(rank(rows.reverse()), [group]);
});

test("only published, eligible race-day school finishes supply the ranking", () => {
  const invalid: Partial<Performance>[] = [
    { universityId: "previous-school" }, { universityId: undefined, observedAffiliation: "school" },
    { athleteId: "pending" }, { athleteId: roleUnconfirmed }, { athleteId: "unregistered" },
    { date: "2027-01-01" }, { dateEnd: "2026-04-01" }, { event: "5000mW" },
    { distanceMetres: 3000 }, { surface: "road" }, { timeMilliseconds: 0 },
    { source: { ...finish(1).source, pointer: "" } },
    ...["DNS", "DNF", "DQ", "PM", "OP", "needs-review"].map(status => ({ status })),
  ];
  const rows = invalid.map((change, index) => finish(index, change));
  assert.deepEqual(rank(rows), []);
  assert.deepEqual(rank([...rows, finish(99, slower)])[0].rows[0].marks.map(m => m.id), ["r99"]);
});

test("the April season boundary, meet windows, venue evidence and road results stay independent", () => {
  const rows = [
    finish(1, { date: "2025-12-31", dateEnd: "2026-01-01" }),
    finish(2, { indoor: false }), finish(3, { indoor: true }), finish(4),
    finish(5, { date: "2026-04-01" }), finish(6, { indoor: false }),
    finish(7, { event: "half-marathon", surface: "road", distanceMetres: 21097.5,
      timeOriginal: "1:04:05", timeMilliseconds: 3845000, precision: "second" }),
  ];
  const groups = universitySeasonBests(db, "school", "2026-12-31", rows, [4, 6].map(n => ({
    meetId: "meet-" + n, indoor: true, venue: "Arena", sourceUrl: "https://example.jp/venue", note: "Indoor",
  })));
  assert.equal(groups.length, 5);
  const ids = (season: number, spec: string) => groups.find(g => g.season === season && g.spec === spec)
    ?.rows[0].marks.map(m => m.id);
  assert.deepEqual(ids(2025, "unknown"), ["r1"]);
  assert.deepEqual(ids(2025, "outdoor"), ["r2"]);
  assert.deepEqual(ids(2025, "indoor"), ["r3", "r4"]);
  assert.deepEqual(ids(2025, "road"), ["r7"]);
  assert.deepEqual(ids(2026, "unknown"), ["r5"]);
});

test("links select only existing boards, keeping the year and venue if possible", () => {
  const next = { date: "2026-04-01" };
  const long = { event: "10000m", distanceMetres: 10000, timeOriginal: "29:00.00", timeMilliseconds: 1740000 };
  const groups = rank([finish(1), finish(2, next), finish(3, { ...next, athleteId: "a" }),
    finish(4, { ...next, indoor: false }), finish(5, long), finish(6, { ...long, ...next })]);
  const view = schoolRankingView(groups, {})!;
  assert.equal(view.current.season, 2026);
  assert.equal(view.current.event, "5000m");
  assert.equal(view.current.spec, "unknown");
  assert.deepEqual(view.specChoices.map(g => g.spec), ["unknown", "outdoor"]);
  assert.deepEqual(view.seasonChoices.map(g => g.season), [2026, 2025]);
  const previous = schoolRankingView(groups, { season: "2025", event: "5000m", spec: "unknown" })!;
  assert.equal(previous.eventChoices.find(e => e.label === "10000m")?.group.season, 2025);
  assert.equal(schoolRankingView(groups, { season: "2025", spec: "outdoor" }), null);
  assert.equal(schoolRankingView(groups, { event: ["5000m", "10000m"] }), null);
  assert.equal(schoolRankingView(groups, { spec: "invalid" }), null);
  assert.equal(schoolRankingView([], {}), null);
});

test("a real school finish remains independent from the athlete's published PB", () => {
  const athlete = { id: "athlete-aj26-03-1", name: "榅山 一颯" };
  const groups = universitySeasonBests({ athletes: [athlete], identities: [] }, "aoyama-gakuin", "2026-12-26");
  const view = schoolRankingView(groups, { season: "2026", event: "5000m", spec: "unknown" })!;
  assert.deepEqual(view.current.rows[0].marks.map(m => [m.time, m.date]), [["13:57.30", "2026-09-26"]]);
});
