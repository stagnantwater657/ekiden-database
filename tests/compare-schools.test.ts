import { test } from "node:test";
import assert from "node:assert/strict";
import { normalizeSchool, pairFor, ranked, schoolTable, passing, squads, readLineup, assign, fillBlanks, lineupMean } from "../lib/compare-schools.ts";
import { kitSource, kitDesign } from "../lib/team-kits.ts";

test("Hakone 103 pairs all 20 school kits with distinct official references", () => {
  assert.equal(squads.length, 20);
  assert.equal(new Set(squads.map(t => kitSource(t.name)?.url)).size, 20);
  for (const team of squads) {
    assert.match(kitSource(team.name)?.url ?? "", /^https:\/\/www\.hakone-ekiden\.jp\/_assets\/\d+\/img_univ_\d+\.jpg$/);
    assert.equal(team.runners.length, 16);
  }
  assert.equal(squads.flatMap(t => t.runners).filter(p => p.athleteId).length, 315);
  assert.equal(normalizeSchool("法政大学"), "法政大");
  assert.equal(normalizeSchool("専修大学"), "専修大");
  assert.equal(normalizeSchool("未收录大学"), "未收录大学");
  assert.equal(kitDesign("constructor"), null);
  assert.equal(kitSource("未知大学"), null);
});

test("comparison uses declared averages and never compares the same school twice", () => {
  const [a,b] = pairFor();
  assert.equal(b.means[1]! - a.means[1]!, 786);
  assert.deepEqual([a,b].map(t=>passing(t.runners,1,1)), [13,14]);
  assert.equal(pairFor("未知")[0], a);
  assert.notEqual(pairFor(b.name,b.name)[1], b);
  for(const event of [0,1,2]){
    const rows = schoolTable(event,true);
    for (let i=1;i<rows.length;i++){
      assert.ok(rows[i-1].count>=rows[i].count);
      if(rows[i-1].count===rows[i].count) assert.equal(rows[i-1].rank,rows[i].rank);
    }
  }
});

test("depth keeps missing marks last and filters grades without mutating registration order", () => {
  for(const team of squads) {
    assert.equal(ranked(team,0,"junior").length+ranked(team,0,"senior").length,16);
    for (const event of [0,1,2]) {
      const values = ranked(team,event).map(r => r.times[event] ?? Infinity);
      assert.deepEqual(values,[...values].sort((a,b)=>a-b));
      assert.ok(ranked(team,event,"1").every(r=>r.grade===1));
    }
    assert.ok(team.runners.every((p,i)=>p.slot===i));
  }
  const [a] = pairFor();
  const row = {...a.runners[0],times:[81000,174000,null] as [number,number,null]};
  assert.equal(passing([row],0,0),1);
  assert.equal(passing([row],1,1),0);
  assert.equal(passing([row],2,2),0);
});

test("lineup recovery rejects corrupt, duplicate and out-of-range slots", () => {
  assert.deepEqual(readLineup([0,2,2,17,-1,"3",false,NaN,1.5,16,5],16),[0,2,...Array(8).fill(null)]);
  assert.deepEqual(readLineup({},16),Array(10).fill(null));
});

test("lineup fills only empty legs, swaps assignments and averages only listed times", () => {
  const [team] = pairFor();
  const blank = readLineup([],16);
  assert.deepEqual(lineupMean(blank,team,1),{count:0,mean:null});
  const custom = assign(blank,1,15);
  const full = fillBlanks(custom,team);
  assert.equal(new Set(full).size,10);
  assert.equal(full[1],15);
  assert.equal(lineupMean(full,team,1).count,10);
  const swap = assign(full,0,15);
  assert.equal(swap[1],full[0]);
  assert.equal(swap[0],15);
  assert.deepEqual(fillBlanks(full,team),full);
  assert.equal(assign(swap,1,null)[1],null);
  assert.equal(custom[0],null);
});
