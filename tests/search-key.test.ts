import assert from "node:assert/strict";
import test from "node:test";
import { database } from "../data/index.ts";
import { compareAthletes } from "../lib/compare-athletes.ts";
import { identityCandidates } from "../lib/identity.ts";
import { rankedDirectoryMatches, universityDirectoryMatches } from "../lib/profiles.ts";
import { parseFilters } from "../lib/query.ts";
import { getRepository } from "../lib/repository.ts";
import { nameSearchKey } from "../lib/search-key.ts";

const repo = getRepository();
const db = await repo.catalog();
const pick = (q: string) => compareAthletes(db, { q, pick: "left" }, "2026-12-31").search!;

test("simplified, traditional and Japanese spellings find the same card, starts and comparison option", async () => {
  const id = "athlete-07c3d6a7-328d-5e2b-bfef-0eba05216424";
  const expected = db.results.filter(row => row.athleteId === id).map(row => row.id).sort();
  assert.ok(expected.includes("hk23-result-02-10"));
  for (const q of ["西泽侑真", "西澤　侑真", "西沢侑真", "西泽 侑眞"]) {
    const rows = rankedDirectoryMatches(db, q);
    assert.deepEqual(rows.map(({ athlete, match }) => [athlete.id, athlete.name, match]),
      [[id, "西澤 侑真", 2]], q);
    const results = await repo.search(parseFilters({ q }));
    assert.deepEqual(results.rows.map(row => row.id).sort(), expected, q);
    assert.deepEqual(pick(q).rows.map(row => row.id), [id], q);
  }
  assert.deepEqual(identityCandidates("西泽侑真", [db.athletes.find(a => a.id === id)!]), []);
});

test("search keeps namesakes separate and preserves their ranking and roster readings", () => {
  const original = rankedDirectoryMatches(database, "古橋希翁");
  assert.ok(original.length > 1);
  assert.deepEqual(rankedDirectoryMatches(database, "古桥 希翁"), original);
  for (const q of ["あちわゆうた", "ｱﾁﾜﾕｳﾀ", "アチワユウタ"]) {
    assert.deepEqual(rankedDirectoryMatches(db, q).map(row => row.athlete.id),
      ["athlete-2dbd63a1-97c7-4c30-ab7f-30199a15a976"], q);
  }
});

test("school names and abbreviations work in the university directory and comparison picker", () => {
  for (const [id, query] of [
    ["komazawa", "驹泽大学"], ["komazawa", "駒沢大學"],
    ["kokugakuin", "国学院大学"], ["waseda", "早稻田大學"],
    ["tokyo-international", "东京国际大"],
  ]) {
    const university = db.universities.find(u => u.id === id)!;
    assert.deepEqual(universityDirectoryMatches(db, query), [university], query);
    const found = pick(query);
    assert.ok(found.total > 0);
    assert.deepEqual(found.rows, pick(university.name).rows, query);
  }
});

test("simplified queries retrieve documented Japanese variants without rewriting names", () => {
  for (const [typed, printed] of [
    ["西胁翔太", "西脇 翔太"], ["水口涉", "水口 渉"],
    ["镰田匠马", "鎌田 匠馬"], ["桥本櫂知", "𣘺本 櫂知"],
  ]) {
    const results = rankedDirectoryMatches(db, typed);
    assert.ok(results.some(row => row.athlete.name === printed && row.match === 2), typed);
    assert.deepEqual(results, rankedDirectoryMatches(db, printed), typed);
  }
});

test("name variants preserve distinctions between similar surnames and given names", () => {
  for (const [typed, printed] of [
    ["渡边优辉", "渡邉優輝"], ["滨口大和", "濵口大和"], ["齐藤大空", "齊藤大空"],
    ["斋藤龙之介", "斎藤竜之介"], ["高桥骏", "髙橋駿"], ["鸟井健太", "鳥井健太"],
    ["东海学联选拔", "東海学連選抜"], ["东京艺术大学", "東京藝術大学"],
    ["吉崎", "𠮷﨑"], ["远藤大成", "遠藤大成"], ["Ｖ.きむたい", "v.キムタイ"],
  ]) {
    const key = nameSearchKey(printed);
    assert.equal(nameSearchKey(typed), key, typed);
    assert.equal(nameSearchKey(key), key, printed);
  }
  assert.notEqual(nameSearchKey("斉藤"), nameSearchKey("齋藤"));
  assert.notEqual(nameSearchKey("佑"), nameSearchKey("祐"));
  assert.notEqual(nameSearchKey("連"), nameSearchKey("聯"));
});
