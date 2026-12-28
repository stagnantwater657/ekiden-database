import type { NextConfig } from "next";
import merges from "./data/registry/athlete-merges.json" with { type: "json" };

const config: NextConfig = {
  output: "standalone",
  // The guide is already compiled into a server chunk. Its three dynamic
  // imports also trace the original TSX, which must stay out of the runtime.
  outputFileTracingExcludes: {
    "/compare/sections/**": ["./components/hakone-section.tsx"],
  },
  outputFileTracingIncludes: {
    "/*": ["./data/performances/results.json", "./data/registry/ordinary-athletes.json", "./data/history/archive.json"],
  },
  poweredByHeader: false,
  // Resolve retired links before streaming the page, including for non-browser clients.
  async redirects() {
    return merges.groups.flatMap(({ primaryId, sameSchoolIds, selectionIds }) =>
      [...sameSchoolIds, ...selectionIds].map(id => ({
        source: `/athletes/${id}`,
        destination: `/athletes/${primaryId}`,
        permanent: true as const,
      })),
    );
  },
  experimental: { cpus: process.env.EKIDEN_BUILD_CPUS === "1" ? 1 : 2 },
};
export default config;
