import { getResultHonors } from "../lib/scoreboard";
import { HonorBadges } from "./honor-badges";

export function ResultBadges({ resultId }: { resultId: string }) {
  const honors = getResultHonors(resultId);
  return honors ? (
    <HonorBadges award={honors.sectionAward} record={honors.sectionRecord}
      recordTie={honors.sectionRecordTie} locator={honors.locator} />
  ) : null;
}
