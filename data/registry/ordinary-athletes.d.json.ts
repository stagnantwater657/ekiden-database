// Avoid inferring thousands of registry rows in the memory-limited build.
// Only the type is declared here. The server still loads the original JSON.
import type { Registry } from "../../lib/model.ts";

declare const store: Pick<Registry, "athletes" | "sources">;
export default store;
