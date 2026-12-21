import assert from "node:assert/strict";
import test from "node:test";
import { allRunners, average, band, counts, entryTime, rankAt, standings, universities } from "../lib/hakone-board.ts";

test("103rd Hakone bins count each entrant once, including empty declarations", () => {
  assert.equal(universities.length, 20);
  assert.deepEqual(counts(universities.flatMap(t => t.runners), 1), [19,140,127,17,17]);
  assert.deepEqual(counts(allRunners, 1), [19,148,135,17,17]);
  assert.deepEqual(counts(allRunners, 2), [1,19,56,235,25]);
  assert.equal(counts(allRunners, 0)[0], 17);
  assert.equal(band(81000, 0), 0);
  assert.equal(band(81001, 0), 1);
  assert.equal(band(168000, 1), 1);
  assert.equal(band(174000, 1), 2);
  assert.equal(band(360000, 2), 1);
  assert.equal(band(366000, 2), 2);
  assert.equal(band(null, 2), 4);
});

test("only ten valid marks form a mean; published 10000m figures and ties are preserved", () => {
  assert.equal(average({...universities[0], runners:universities[0].runners.slice(0,9)}, 0), null);
  const leaders = [0,1,2].map(k => standings(k,-1)[0]);
  assert.deepEqual(leaders.map(r => r.team.name), ["中央大","中央大","國學院大"]);
  assert.deepEqual(leaders.map((r,k) => entryTime(r.mean,k,k===2 ? 1 : 2)),
    ["13:32.57","28:02.00","1:01:03.8"]);
  assert.equal(entryTime(86930, 0, 1), "14:29.3");
  assert.equal(entryTime(358900, 2), "59:49");
  assert.equal(entryTime(null, 1), "—");
  const scores = [5,5,2];
  assert.deepEqual(scores.map((_,i) => rankAt(scores,i,x=>x)), [1,1,3]);
});
