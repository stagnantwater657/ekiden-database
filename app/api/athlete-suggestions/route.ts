import { rankedDirectoryMatches } from "../../../lib/profiles.ts";
import { getRepository } from "../../../lib/repository.ts";
import { nameSearchKey } from "../../../lib/search-key.ts";

export async function GET(request: Request) {
  const query = new URL(request.url).searchParams.get("q")?.trim().slice(0, 100) ?? "";
  if ([...nameSearchKey(query)].length < 2) return Response.json([]);

  const db = await getRepository().catalog();
  const suggestions = rankedDirectoryMatches(db, query).slice(0, 6).map(({ athlete, schools }) => ({
    id: athlete.id,
    name: athlete.name,
    schools,
  }));
  return Response.json(suggestions);
}
