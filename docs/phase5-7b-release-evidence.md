# Phase 5.7B release and verification

Phase 5.7B adds dated official roster profile facts and expands the athlete identity registry. Biography and PB are optional. The identity resolver continues to filter by name, then university, then the number of candidate stable IDs. The former CGU parser treated parenthesized kana as high school. The regression test now checks that the roster populates reading and leaves high school empty. All 70 existing CGU roster profiles at the starting main commit were already corrected at the roster layer. The new supplement uses explicit detail-page high school fields while retaining verified school data where present.

| Official discovery source | Season | Captured | Athletes | New IDs | Reused |
|---|---|---|---:|---:|---:|
| [Meiji long-distance roster](https://meiji-kyoso.com/genre/%E9%95%B7%E8%B7%9D%E9%9B%A2/) | 2026 | 2026-12-07 | 46 | 44 | 2 |
| [Surugadai ekiden roster](https://sports.surugadai.ac.jp/member/ekiden) | Unspecified | 2026-12-07 | 26 | 23 | 3 |
| [Yamanashi Gakuin athlete feature](https://www.ygu.ac.jp/sport/long-ekiden/member/) | 2026 | 2026-12-07 | 2 | 0 | 2 |
| Total | | | 74 | 67 | 7 |

Four explicit Surugadai manager records were excluded. The seven unresolved CGU roles retain their IDs, public profiles, and linked role evidence. They are omitted from the confirmed roster list. Yamanashi records the two athletes the official page names. University pages are discovery inputs and the application assigns no roster completeness status.

The current registry and searchable directory contain 1,322 unique IDs. There are 499 deduplicated profile IDs and 74 newly added minimal profiles. From the five-school review of 1,233 observations, 590 became new basic facts, 475 retained marks and 168 retained other evidence observations. In the full batch, 736 new basic facts cover 319 athletes. The existing 63 held observations remain isolated across equivocal role and same-school multiple-ID cases.

The 739 mark observations carry an athlete ID, official URL, locator, date and snapshot digest. All were checked against persisted evidence and for duplicate entries within each ID. The 182 explicit official best observations include 167 values in the five displayed events and 15 grouped other-event observations preserved in the data layer. The UI has a separate University Published Marks section. There are 78 linked unlabeled NSSU values and one in the Yoshida identity exception ledger. The 79 original values remain unclassified. The 111 verified PBs, 2,030 ekiden results and 140 ordinary race results did not change.

Verification included Node 211, Python profile/registration/import 33, E2E 38, TypeScript, Lint, Build, data validation and ordinary research validation. The HTTP test checked all 361 roster profile routes. Eight representative university and profile screenshots were reviewed. An unchanged batch replay created zero IDs and zero facts. Published records retain source URLs, row or detail locators and SHA-256 evidence digests in the source configurations and supplements. Raw captured HTML and modal payloads, screenshots, logs and rollback receipts remain in the local phase5-7b audit archive.

Strict research completion exits 1 for the prior ordinary-results batch without a completion plan. Three existing historical completion plans remain DENIED. The current CI workflow invokes ordinary research validation only. Independent completion approval was not added or changed.

Revert the two local JSON changes in reverse dependency order using their matching pre-images and checksums, profile supplement first and roster increment second. See [capture, schema and rollback instructions](official-profile-enrichment.md). The old results, approvals and verified PB records are outside the rollback.
