import type { Database } from "./model.ts";
import { isRankedSectionFinish } from "./section-leaders.ts";

/** Apply the display rule to published section ranks, including ties and corrections. */
export function deriveRankAwards(db: Database, explicitAwards: ReadonlySet<string>) {
  const editions = new Set(db.editions
    .filter(e => ["hakone", "all-japan", "izumo"].includes(e.raceId))
    .map(e => e.id));
  const sections = new Map(db.sections.map(s => [s.id, s]));
  const entries = new Map(db.entries.map(e => [e.id, e]));
  const teams = new Map(db.teams.map(t => [t.id, t]));
  const sources = new Map(db.sources.map(s => [s.id, s]));
  const awards = [];
  for (const result of db.results) {
    if (result.rank !== 1 || explicitAwards.has(result.id)) continue;
    const entry = entries.get(result.entryId);
    const team = entry && teams.get(entry.teamId);
    const section = sections.get(result.sectionId);
    if (!entry || !team || !section || section.editionId !== entry.editionId ||
        !editions.has(entry.editionId) || !isRankedSectionFinish(result, entry, team)) continue;
    const source = sources.get(result.sourceId);
    // Older results can cite the entire table without a per-row locator.
    const locator = result.locator?.trim() || source?.locator?.trim();
    if (!source || !locator) throw new Error("Missing section rank evidence: " + result.id);
    awards.push({
      resultId: result.id,
      type: "section-award" as const,
      sourceId: result.sourceId,
      locator: `按正式区间第1名认定（${locator}）`,
      timeSeconds: result.timeSeconds,
    });
  }
  return awards.sort((a, b) => a.resultId < b.resultId ? -1 : a.resultId > b.resultId ? 1 : 0);
}
