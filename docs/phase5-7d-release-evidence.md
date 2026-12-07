# Phase 5.7D release evidence

Phase 5.7D expands the athlete directory using official long-distance sources. It adds sourced optional profile fields and preserves historical affiliation dates. Roster observations do not assert current enrollment. The ordinary-results store and verified PB register are unchanged.

| Official source (collected 2026-12-07) | Athletes | New stable IDs | Reused stable IDs |
|---|---:|---:|---:|
| [創価大学](https://soka-ekiden.com/memt.html) | 46 | 34 | 12 |
| [帝京大学](https://www.teikyo-sports.jp/ekiden/member/) | 54 | 45 | 9 |
| [東海大学](https://www.go-tokai-ekiden.com/team/) | 66 | 55 | 11 |
| [國學院大學](https://www.kokugakuin.com/member/) | 54 | 43 | 11 |
| [中央大学](https://chuo-tf.com/member-long/1st-grade/) | 36 | 25 | 11 |
| [早稲田大学](https://waseda-ac.jp/team/member/block/3) | 44 | 32 | 12 |
| [青山学院大学](https://aogaku-tf.com/members) | 46 | 34 | 12 |
| [順天堂大学](https://juntendo-longdistance.com/team/) | 65 | 50 | 15 |
| [東京農業大学](https://nodai-track-field.jp/member/1st-year/) | 47 | 40 | 7 |
| [駒澤大学](https://komazawa-ekiden.com/record/record-active-player) | 13 | 5 | 8 |
| Total | 471 | 363 | 108 |

The batch adds 471 distinct minimal roster profile records. Of these, 363 correspond to new stable IDs and 108 to reused stable IDs. The intersection with the 499 baseline archive IDs is 32, all reused. The other 76 reused IDs gain their first independent profile record. The net gain is 439 archive IDs, for 938 deduplicated profile IDs and 1,685 unique stable IDs in the directory. Baseline identity matching was replayed for all 108 reused IDs and produced the same unique name-and-university matches, with no duplicate registrations or overwrites.

The batch adds 2,194 basic facts and 1,179 official marks, including 912 explicitly labeled PB claims. Claims and other sourced marks stay separate from verified PBs and derived known bests. Seventeen conflicting fields were isolated. Staff and unresolved roles were not registered from this batch. Historical exceptions remain isolated. One Teikyo detail request timed out; its roster card still supplied identity evidence. No whole roster page failed parsing. The source configurations describe actual captured inputs and do not model completeness.

Source evidence is linked by official URL, row or card locator, collection date, and SHA-256 in [source configurations](../data/rosters/scale-sources.json), [registrations](../data/registry/university-rosters.json) and [field observations](../data/rosters/profile-supplements.json). Raw HTML, collection logs, screenshots, conflict ledgers, and rollback receipts remain in the local phase5-7d audit archive. Source fields in committed data do not depend on workstation paths.

Verification covered Node 212, Python 37, E2E 39, TypeScript, Lint, Build, data validation and ordinary research validation. All new and reused roster IDs were checked through the data model and HTTP profile routes. The 823 baseline IDs without an independent profile retained working personal pages; 713 had existing historical university associations. Replaying this batch adds zero IDs, facts or marks. Historical approvals, the 17 research batches and 680 records, 2,030 ekiden results, 140 ordinary results and 111 verified PBs remain intact.

The changes follow path A in [AGENTS.md](../AGENTS.md) and the [task template](research/task-template.md). research:validate passed; research:complete is NOT APPLICABLE. Path B remains in effect for verified PB additions or revisions and formal individual research completion. No validator, historical plan, CI rule or deployment flow changed.

For rollback, restore the matching profile-supplement pre-image before restoring the roster pre-image using the guarded receipts in the local audit archive. Verify the after-hashes before restoring, and check that no later data references these new IDs. The baseline ordinary results and approvals are outside this rollback.
