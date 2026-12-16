import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import results from "../data/performances/results.json" with { type: "json" };
import { createFinishLookup, fasterFinish } from "../lib/pb-updates.ts";

type Finish = (typeof results.results)[number];
const boundary = results.batches.find(b => b.id === "r19-20261215")!;
const runner = "synthetic-runner";
const digest = (text: string) => createHash("sha256").update(text).digest("hex").slice(0, 24);

// Synthetic public export. Never append to, or mutate, the actual store.
function row(changes: Partial<Finish> = {}, line = 1): Finish {
  const pointer = "/pdf/page/1/line/" + line;
  const sha256 = "a".repeat(64);
  const id = "document-" + sha256;
  return {
    id: "performance-" + digest(JSON.stringify([id, pointer])),
    athleteId: runner, observedName: "Test", registeredName: "Test",
    universityId: "synthetic-university", observedAffiliation: "Synthetic",
    date: "2026-12-17", meetId: "synthetic-meet", meetName: "Synthetic meet",
    event: "5000m", surface: "track", distanceMetres: 5000, indoor: false,
    timeOriginal: "14:00.12", timeMilliseconds: 840120, precision: "centisecond",
    status: "finished", heat: 1, round: "final", variant: "regular", rank: null, rankScope: "unknown",
    identity: {
      sourceRecordId: "candidate-" + digest(id + pointer), ruleVersion: "university-results-v3",
      marker: "AUTO_MATCHED_BULK_SAME_SCHOOL", approval: null,
    },
    source: {
      id, pointer, sha256, url: "https://fixtures.example.jp/synthetic-results.pdf",
      snapshotPath: "archive-" + sha256 + ".pdf",
    },
    ...changes,
  };
}

function snapshot(...rows: Finish[]): typeof results {
  return {
    schemaVersion: 1, results: rows,
    batches: [
      { ...boundary, recordIds: [] },
      { id: "synthetic-append", ruleVersion: "university-results-v3", importedOn: "2026-12-20",
        inputHash: "b".repeat(64), recordIds: rows.map(r => r.id) },
    ],
  };
}

const match = (s: typeof results) => createFinishLookup(s)(runner, "5000m", 850000, false);

test("an appended faster finish is only a sourced review hint, without mutating the input", () => {
  const r = row();
  const state = snapshot(r);
  const original = structuredClone(state);
  const find = createFinishLookup(state);
  const expected = {
    kind: "recorded", time: "14:00.12", timeMilliseconds: 840120,
    url: r.source.url, locator: r.source.pointer, source: "官方原始成绩",
    achievedOn: r.date, meet: r.meetName,
  };
  assert.deepEqual(find(runner, "5000m", 840121, false, "2026-12-16"), expected);
  assert.deepEqual(match(state), expected);
  for (const existing of [NaN, Infinity, 0, -1, 840119, 840120])
    assert.equal(find(runner, "5000m", existing, false), null);
  for (const baseline of ["2026-12-17", "2026-12-18", "2026-12-32", ""])
    assert.equal(find(runner, "5000m", 850000, false, baseline), null);
  assert.equal(find("another-runner", "5000m", 850000, false), null);
  assert.equal(find(runner, "10000m", 1700000, false), null);
  assert.deepEqual(state, original);
  assert.equal(fasterFinish(runner, "5000m", 850000, false), null);
});

test("legacy ownership, ambiguous replay, missing batches and rollback never expose a candidate", () => {
  const change = (edit: (s: typeof results) => void) => {
    const state = snapshot(row());
    edit(state);
    assert.equal(match(state), null);
  };
  change(s => { s.batches.shift(); });
  change(s => { s.batches.pop(); });
  change(s => { s.batches[0].inputHash = "f".repeat(64); });
  change(s => { s.batches.reverse(); });
  change(s => { s.batches[1].importedOn = "2026-12-15"; });
  change(s => { s.batches[1].ruleVersion = "university-results-v2"; });
  change(s => { s.batches[1].inputHash = ""; });
  change(s => { s.batches.push({ ...s.batches[1], recordIds: [] }); });
  change(s => { s.batches[0].recordIds.push(s.results[0].id); });
  change(s => { s.batches[1].recordIds.push(s.results[0].id); });
  change(s => { s.results.push(row()); });
  change(s => { s.results = []; });
  change(s => { s.batches[1].recordIds = []; });
  change(s => {
    s.batches[0].recordIds = s.batches[1].recordIds;
    s.batches[1].recordIds = [];
  });
  const before = snapshot(row());
  assert.ok(match(before));
  const after = { ...before, batches: before.batches.slice(0, 1), results: [] };
  assert.equal(match(after), null);
  assert.deepEqual(match(before), match(snapshot(row())));
});

test("reject backfills, nonfinishes, splits, net times and inexact or inconsistent marks", () => {
  const invalid: Partial<Finish>[] = [
    { date: "2026-12-15" }, { date: "2025-10-30" }, { date: "2026-12-21" },
    { date: "2026-11-31" }, { dateEnd: "2026-12-18" }, { meetName: "" },
    { timeOriginal: "14:00.12 net" }, { timeOriginal: "13:59.99" }, { precision: "second" },
    { timeMilliseconds: -1 }, { timeMilliseconds: 840120.5 },
    { variant: "net" }, { variant: "split" }, { round: "split" }, { variant: "relay" },
    { status: "DNF" }, { status: "DQ" }, { status: "PM" }, { status: "OP" },
    { surface: "road" }, { distanceMetres: 5001 }, { indoor: true }, { indoor: null },
  ];
  for (const change of invalid) assert.equal(match(snapshot(row(change))), null, JSON.stringify(change));
  assert.equal(match(snapshot(row({ variant: "NCG", timeOriginal: "14:00.1", precision: "decisecond", timeMilliseconds: 840100 })))?.time, "14:00.1");
});

test("reject broken source bindings, unapproved sheets and unsupported identities", () => {
  const { source, identity } = row();
  for (const patch of [
    { id: "unreviewed" }, { pointer: "" }, { pointer: "/pdf/page/2/line/3" }, { sha256: "1" },
    { snapshotPath: "" }, { url: "http://fixtures.example.jp/unknown.pdf" },
    { url: "https://x.com/unknown/status/111" }, { url: "https://127.0.0.1/test" },
    { url: "https://fixtures.example.jp/results?token=private" }, { url: "javascript:void(0)" },
  ]) assert.equal(match(snapshot(row({ source: { ...source, ...patch } }))), null);
  for (const patch of [{ marker: "HELD" }, { sourceRecordId: "other" }, { ruleVersion: "v2" }])
    assert.equal(match(snapshot(row({ identity: { ...identity, ...patch } }))), null);
  assert.equal(match(snapshot(row({ id: "unrelated" }))), null);
});

test("keep indoor and outdoor distinct, resolving unknown track rows only from sourced shared specs", () => {
  const meet = {
    meetId: "synthetic-meet", indoor: true, venue: "Synthetic venue",
    sourceUrl: "https://fixtures.example.jp/venue", note: "Synthetic spec",
  };
  const state = snapshot(row({ indoor: null }));
  const indoor = createFinishLookup(state, [meet]);
  assert.equal(indoor(runner, "5000m", 850000, false), null);
  assert.equal(indoor(runner, "5000m", 850000, true)?.time, "14:00.12");
  assert.equal(createFinishLookup(state, [{ ...meet, sourceUrl: "" }])(runner, "5000m", 850000, true), null);
  assert.equal(createFinishLookup(snapshot(row()), [meet])(runner, "5000m", 850000, false), null);
  assert.equal(createFinishLookup(state, [meet, { ...meet, indoor: false }])(runner, "5000m", 850000, true), null);
});

test("only the six exact events are eligible; road times retain whole seconds", () => {
  for (const n of [1500, 3000, 5000, 10000, 800, 2000]) {
    const event = n + "m";
    const find = createFinishLookup(snapshot(row({ event, distanceMetres: n })));
    assert.equal(!!find(runner, event, 850000, false), n !== 800 && n !== 2000);
  }
  for (const [event, distanceMetres] of [["half-marathon", 21097.5], ["marathon", 42195], ["5km", 5000]] as const) {
    const road = row({ event, distanceMetres, surface: "road", indoor: null, precision: "second",
      timeOriginal: "2:01:02", timeMilliseconds: 7262000 });
    const find = createFinishLookup(snapshot(road));
    assert.equal(find(runner, event, 7300000, false)?.time, event === "5km" ? undefined : "2:01:02");
    assert.equal(find(runner, event, 7300000, true), null);
    assert.equal(createFinishLookup(snapshot({ ...road, variant: "net" }))(runner, event, 7300000, false), null);
  }
});

test("choose the fastest later eligible date, using a stable source on ties", () => {
  const first = row();
  const tie = row({ date: "2026-12-18" }, 2);
  const slower = row({ date: "2026-12-19", timeOriginal: "14:01.00", timeMilliseconds: 841000 }, 3);
  for (const rows of [[slower, tie, first], [first, slower, tie]]) {
    const find = createFinishLookup(snapshot(...rows));
    assert.equal(find(runner, "5000m", 850000, false)?.locator, first.source.pointer);
    assert.equal(find(runner, "5000m", 850000, false, tie.date)?.locator, slower.source.pointer);
  }
});
