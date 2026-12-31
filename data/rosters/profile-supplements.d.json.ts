// Bound type-checking memory for the roster evidence. The adjacent JSON
// is validated directly in profile-supplement.test.ts.
interface Evidence {
  raw: string;
  stage: string;
  source_url: string;
  locator: string;
  date: string;
  label?: string | null;
}

interface Fact extends Evidence {
  field: string;
  snapshotSha256: string;
  universityId: string;
  season: number | null;
}

interface Observation extends Omit<Fact, "raw"> {
  raw: string | string[] | { locator: string; raw: string }[];
  context?: string;
}

declare const supplements: {
  schemaVersion: number;
  profiles: {
    athleteId: string;
    facts: Fact[];
    marks: (Observation & { verification: string })[];
    observations: Observation[];
  }[];
  roles: Record<string, {
    name: string;
    status: string;
    evidence: Evidence;
    same_season_official_results: unknown[];
  }>;
};

export default supplements;
