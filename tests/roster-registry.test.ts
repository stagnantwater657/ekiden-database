import ordinaryAthletes from "../data/registry/ordinary-athletes.json" with {type:"json"};
import test from 'node:test';
import assert from 'node:assert/strict';
import entities from '../data/registry/entities.json' with {type:'json'};
import type { Registry } from '../lib/model.ts';
const base=entities as Registry;
import additions from '../data/registry/university-rosters.json' with {type:'json'};
import {withRosterRegistry,withoutRosterAdditions,rosterProfile} from '../lib/roster-registry.ts';

test('roster registry exposes new identities without modifying historical entities',()=>{
 const before=structuredClone(base);const combined=withRosterRegistry(base);
 assert.equal(combined.athletes.length,base.athletes.length+additions.athletes.length+ordinaryAthletes.athletes.length);assert.deepEqual(base,before);
 assert.deepEqual(withRosterRegistry(combined),combined);
 assert.ok(rosterProfile(additions.athletes[0].id));
 assert.deepEqual(withoutRosterAdditions(combined,base),base);
});
test('ekiden importer retains its own future additions separately from official roster IDs',()=>{
 const combined=withRosterRegistry(base);
 combined.athletes.push({...base.athletes[0],id:'future-ekiden-id'});
 const persisted=withoutRosterAdditions(combined,base);
 assert.equal(persisted.athletes.length,base.athletes.length+1);
 assert.ok(persisted.athletes.some(a=>a.id==='future-ekiden-id'));
 assert.equal(withRosterRegistry(persisted).athletes.length,base.athletes.length+additions.athletes.length+ordinaryAthletes.athletes.length+1);
});
