import test from "node:test";
import assert from "node:assert/strict";
import { batches } from "../data/index.ts";
import { editionPresentations } from "../lib/presentation.ts";

const history = [
  ["all-japan-2019", 51, 27, 216, 25, 18795],
  ["hakone-2020", 96, 21, 210, 20, 38723],
  ["all-japan-2020", 52, 25, 200, 25, 18668],
  ["hakone-2021", 97, 21, 210, 20, 39364],
  ["izumo-2021", 33, 20, 120, 20, 7930],
  ["all-japan-2021", 53, 27, 216, 25, 18778],
  ["hakone-2022", 98, 21, 210, 20, 38622],
  ["izumo-2022", 34, 20, 120, 20, 7712],
  ["all-japan-2022", 54, 27, 216, 25, 18407],
  ["hakone-2023", 99, 21, 210, 20, 38831],
] as const;

test("all ten missing relay editions retain official winning times, team and section counts", () => {
  assert.equal(batches.length, 22);
  assert.equal(batches.some((batch) => batch.edition.id === "izumo-2020"), false);
  for (const [id, number, teams, legs, ranked, winningTime] of history) {
    const edition = batches.find((batch) => batch.edition.id === id)!;
    assert.equal(edition.edition.number, number, id);
    assert.equal(edition.entries.length, teams, id);
    assert.equal(edition.results.length, legs, id);
    assert.equal(edition.entries.filter((entry) => entry.finalRank !== null).length, ranked, id);
    assert.equal(edition.entries.find((entry) => entry.finalRank === 1)?.totalTimeSeconds, winningTime, id);
    assert.equal(new Set(edition.results.map((row) => row.athleteId)).size, legs, id);
    for (const entry of edition.entries) {
      if (entry.rankingEligibility !== "reference") continue;
      assert.equal(entry.universityId, null, id);
      assert.equal(entry.finalRank, null, id);
    }
  }
});

test("official relay sections retain printed ranks without assigning association teams a university", () => {
  const allJapan = batches.find((batch) => batch.edition.id === "all-japan-2019")!;
  const mixed = allJapan.entries.filter((entry) => entry.rankingEligibility === "reference");
  assert.equal(mixed.length, 2);
  assert.ok(allJapan.results.some((result) => mixed.some((entry) => entry.id === result.entryId) && result.rank !== null));
  assert.ok(allJapan.results.some((result) => mixed.some((entry) => entry.id === result.entryId) && result.representingUniversityId === null));
  const hakone = batches.find((batch) => batch.edition.id === "hakone-2020")!;
  const selection = hakone.entries.find((entry) => entry.rankingEligibility === "reference")!;
  assert.ok(hakone.results.filter((result) => result.entryId === selection.id).every((result) => result.rank === null && result.representingUniversityId));
  for (const id of ["izumo-2021", "izumo-2022"]) {
    const edition = batches.find((batch) => batch.edition.id === id)!;
    const ranks = edition.entries.filter((entry) => !entry.universityId);
    assert.ok(ranks.length > 0 && ranks.every((entry) => entry.finalRank !== null));
    const presentation = editionPresentations.find((item) => item.editionId === id)!;
    assert.equal(presentation.cumulative.length, 120);
  }
});

test("officially cross-checked historical starts link to the existing stable athlete cards", () => {
  const historical = [
    ["hakone-2023", "hk23-result-13-3", "athlete-aj24-06-3", "キムタイ"],
    ["all-japan-2019", "aj19-result-18-5", "athlete-aj23-18-8", "横山 昇太郎"],
    ["all-japan-2022", "aj22-result-18-7", "athlete-aj23-18-8", "横山 昇太郎"],
    ["all-japan-2020", "aj20-result-18-3", "athlete-iz24-13-3", "松林 直亮"],
    ["izumo-2021", "iz21-result-14-3", "athlete-iz24-13-3", "松林 直亮"],
    ["izumo-2022", "iz22-result-13-1", "athlete-iz24-13-3", "松林 直亮"],
    ["all-japan-2022", "aj22-result-26-6", "athlete-iz24-13-3", "松林 直亮"],
    ["all-japan-2020", "aj20-result-06-6", "athlete-hk24-07-7", "諸冨 湧"],
    ["hakone-2021", "hk21-result-07-5", "athlete-hk24-07-7", "諸冨 湧"],
  ] as const;
  for (const [edition, result, athlete, observedName] of historical) {
    const batch = batches.find((row) => row.edition.id === edition)!;
    const identity = batch.identities.find((row) => row.recordId === result)!;
    assert.equal(batch.results.find((row) => row.id === result)?.athleteId, athlete);
    assert.equal(identity.athleteId, athlete);
    assert.equal(identity.status, "confirmed");
    assert.equal(identity.observedName, observedName);
    assert.ok(identity.evidenceSourceIds.some((id) => id.startsWith(edition + "-historical-identity-")));
  }
});

test("row-scoped review preserves the recorded grade and independent athlete IDs", () => {
  const selected = [
    ["all-japan-2019", "aj19-result-20-6", "athlete-iz19-15-2", "3", "confirmed"],
    ["all-japan-2019", "aj19-result-27-5", "athlete-aj19-27-5", null, "new"],
    ["all-japan-2021", "aj21-result-10-2", "athlete-aj21-10-2", "3", "new"],
  ] as const;
  for (const [edition, id, target, grade, status] of selected) {
    const batch = batches.find((item) => item.edition.id === edition)!;
    const start = batch.results.find((row) => row.id === id)!;
    const identity = batch.identities.find((row) => row.recordId === id)!;
    assert.equal(start.athleteId, target);
    assert.equal(start.grade, grade);
    assert.equal(identity.athleteId, target);
    assert.equal(identity.status, status);
    assert.ok(identity.evidenceSourceIds.length >= 2);
  }
  const originalIzumo = batches.find((item) => item.edition.id === "izumo-2019")!;
  assert.equal(originalIzumo.results.find((row) => row.id === "iz19-result-03-4")?.athleteId, "athlete-iz19-03-4");
  assert.equal(originalIzumo.identities.filter((row) => row.status === "needs-review").length, 22);
});
