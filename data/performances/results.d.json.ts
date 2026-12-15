// Stable shape of the ordinary results export. Inferring a union of thousands
// of JSON objects exhausted TypeScript's type comparison map at this volume.
// The adjacent JSON remains the only runtime store. Tests check its shape.
interface Finish {
  id: string;
  athleteId: string;
  observedName: string;
  registeredName: string;
  universityId: string;
  observedAffiliation: string;
  meetId: string;
  meetName: string;
  date: string;
  /** Inclusive meet interval if the race day is unknown. */
  dateEnd?: string;
  event: string;
  surface: string;
  distanceMetres: number;
  indoor: boolean | null;
  variant: string;
  heat: number | null;
  round: string;
  timeMilliseconds: number;
  timeOriginal: string;
  precision: string;
  rank: number | null;
  rankScope: string;
  status: string;
  identity: {
    marker: string;
    ruleVersion: string;
    sourceRecordId: string;
    approval: Record<string, unknown> | null;
  };
  source: {
    id: string;
    url: string;
    snapshotPath: string;
    sha256: string;
    pointer: string;
  };
}

declare const store: {
  schemaVersion: 1;
  results: Finish[];
  batches: {
    id: string;
    inputHash: string;
    recordIds: string[];
    importedOn: string;
    ruleVersion: string;
  }[];
};
export default store;
