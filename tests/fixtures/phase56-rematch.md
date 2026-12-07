# Phase 5.6 historical rematch fixture

The frozen registry, aliases and dated affiliation inputs come from the state at PR #29 merge commit `c066b6264a7262ff43683b03f6cd23ea1019982b`. The input IDs were selected by the archived Phase 5.4 university classification from the Phase 5.3.1 decisions. Only fields consumed by historical rematching are retained. The registry keeps all school and team aliases, and limits athletes to the normalized names present in the inputs, including spelling variants and rival candidates.

The original Phase 5.6 run was reproduced byte-independently using the original Python entry point and compared to all 578 archived decisions before projecting the source records. The fixture records the digest of those decisions, the digest of the projected decisions, per-state counts and all 111 expected import-ready IDs in order. Digests use `performance_import.digest`.

This fixture preserves the historical policy's blank dates for roster affiliations. The live integration check exercises the current entry point and requires independent evidence for dates earlier than a roster observation. Keep the archived expectations fixed when the live registry grows.
