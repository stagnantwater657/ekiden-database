# Phase 5.5 and 5.6 release evidence

The athlete directory contains 1,255 unique stable IDs (990 existing, 265 new). The batch added 287 minimal profiles, including supplements for 22 reused IDs. The 426 profile records cover 425 distinct IDs. The ordinary results store contains 140 records (29 prior, 111 added). The 2,030 ekiden results and 111 verified PBs were preserved.

| Official roster | Season | Parsed | Reused | New IDs | Minimal profiles | Rematched | Imported |
|---|---|---:|---:|---:|---:|---:|---:|
| [Nippon Sport Science University](https://nssu-athletic.com/player) | Unspecified | 80 | 4 | 75 | 79 | 41 | 40 |
| [Musashino Gakuin University](https://sites.google.com/view/musariku2024/選手スタッフ紹介) | Unspecified | 35 | 1 | 34 | 35 | 26 | 23 |
| [Chuo Gakuin University](https://www.cgu.ac.jp/club/sports/ekiden/member/) | 2026 | 70 | 11 | 59 | 70 | 24 | 18 |
| [Tokyo International University](https://www.tiu.ac.jp/sports/ekiden/members/) | 2026 | 65 | 6 | 59 | 65 | 24 | 14 |
| [Asia University](http://asiauniv-ekiden.com/member/) | 2026 | 38 | 0 | 38 | 38 | 22 | 16 |
| Total | | 288 | 22 | 265 | 287 | 137 | 111 |

All five rosters were collected on 2026-12-07. The Musashino Gakuin direct request timed out and the Chuo Gakuin direct request returned HTTP 403. Their public official pages were captured as reader text. The [source register](../data/rosters/sources.json) persists the official URLs, collection dates, snapshot filenames and SHA-256 digests. The [structured observations](../data/rosters/observations-2026-12-07.json) persist the extracted factual roster entries and their page locators. Both text snapshots were rehashed against the register before release. The full reader captures, HTML and backup receipts remain in the local phase5-6 audit archive because they are raw evidence and contain source material or workstation paths.

The unmatched original university results were re-evaluated: 137 matched, 440 remained unmatched and one remained an unconfirmed name variant (渡邊 晄月). Matched non-finishes (24 DNS, one DNF, one DQ) were excluded. 吉田 黎大 was the one roster record isolated for two same-school IDs (athlete-aj25-17-5 and athlete-hk26-15-8). The 14 prior exceptions remain in the audit archive.

Known best uses athlete ID, normalized event, distance, surface and environment. 5000m has 100 results from 97 athletes because three athletes have both outdoor and unknown-environment groups. The latter are displayed separately. 10000m has 40 results from 40 athletes. The database gained 111 groups with no updates to the prior 29 groups. Known bests do not change verified PBs.

Node 210, historical regression 64, Python import 19, registration 10, pipeline 6 and E2E 37 passed locally. The directory checks cover all 265 new and 22 reused IDs, including their routes and five university lists. Fifteen screenshots were reviewed locally and remain in the audit archive. The ordinary research validator passed. Strict research completion remains unassessed/failed for this batch because no completion plan exists. Three historical plans remain DENIED. The checked-in CI workflow calls ordinary research validation only.

The public result store uses snapshot filenames and repository-relative references where the private evidence used absolute workstation paths. Source URLs, hashes, pointers and approval facts remain intact. Re-import checks passed with the public representation. The private audit archive retains the pre-publication copy and a matching publication rollback receipt. Follow [the rollback procedure](university-rosters.md) in reverse dependency order, ordinary results first and registration second.
