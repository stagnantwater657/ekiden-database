# 项目阶段与证据索引

以 2026-12-10（上海）为观察日。GitHub 返回的远端 main 为 `8a7a81e222ffe66f6652ee1a9cf8ad5d6ae510e4`。下表链接指向已合并 PR；短 SHA 指合并后提交。历史报告描述各自交付时的观测。恢复到其他分支、其他机器或更晚日期时，先核对实际 HEAD、源文件、线上状态和用户授权。

## 产品、身份和成绩

| 历史交付 | 经 PR 正文和关联提交核对的内容 |
| --- | --- |
| [#13](https://github.com/stagnantwater657/ekiden-database/pull/13)、[#16](https://github.com/stagnantwater657/ekiden-database/pull/16) `6bbad3c` | 三大驿传覆盖 11 届，后续补充官方累计成绩、区间赏、区间新纪录及现行路线纪录。届次、区间和累计顺位采用不同口径。 |
| [#17](https://github.com/stagnantwater657/ekiden-database/pull/17) `0c4918f` | 赛事页区间表头双向排序、顺位变动和纪录表的展示体验。排序需通过用户入口回归。 |
| [#18](https://github.com/stagnantwater657/ekiden-database/pull/18) `505052d`、[#24](https://github.com/stagnantwater657/ekiden-database/pull/24) `6f383d1` | 建立可追溯档案与 PB，首批 5 人，随后有 20 人批次；单个项目的证据和状态决定可公开的结论。 |
| [#26](https://github.com/stagnantwater657/ekiden-database/pull/26) `71ac638` | CSV 与现有 PB 的本地差异预演，结果交人审。此工具没有生产写入职责。 |
| [#28](https://github.com/stagnantwater657/ekiden-database/pull/28) `4c3dc25` | 备案页脚修复，保留 Ekiden Database 品牌。 |
| [#29](https://github.com/stagnantwater657/ekiden-database/pull/29) `c066b62` | 五校名册 288 人，新增 265 个 ID、补充或新建 287 份最小档案。578 条历史大学成绩重评，111 条正式写入，加原有 29 条得 140 条。包含普通成绩、已知最佳及搜索入口。[验收证据](../phase5-5-6-release-evidence.md) |
| [#30](https://github.com/stagnantwater657/ekiden-database/pull/30) `37b5843` | 5.7B 新增 67、复用 7 个 ID，新增 74 份档案。该批后 1,322 个 ID、499 个去重档案。[验收证据](../phase5-7b-release-evidence.md) |
| [#31](https://github.com/stagnantwater657/ekiden-database/pull/31) `6fdab26` | 5.7D 471 份名册档案，其中新增 363、复用 108 个 ID。该批后 1,685 个 ID、938 个去重档案。[验收证据](../phase5-7d-release-evidence.md) |
| [#32](https://github.com/stagnantwater657/ekiden-database/pull/32) `85fd177` | 5.7E 经大学和主办方来源确认 416 名，新增 363、复用 53 个 ID，新增 458 条成绩观测，其中 155 条明确为官方 PB。修复历史成绩关联必须有同期所属证据的约束。[验收证据](../phase-5-7e-acceptance.md) |

**一次已知的历史勘误。** 5.7E 文档记载 2,346 项成绩观测；Phase A 按资料补充文件各档案的 `marks` 重算为 2,376，明确官方 PB 声明 1,249。交付报告应注明分母、去重键和 SHA。稳定 ID、档案、驿传区间记录、官方 PB 声明、正式普通成绩和 Verified PB 要分别统计。[5.7E 报告](../phase-5-7e-acceptance.md) · [Phase A 复核](../automation/phase-a-report.md)

## Collector 与 5.8A 私有证据

2026-12-04 归档中的十月覆盖表记载 9 个采集目标，5 个完整、2 个部分、1 个缺失、1 个无目标项目。完整率为 5/9，剔除无目标项目后为 5/8。十一月旧清单记载原定 5 个目标、其中 1 个完整，另有人工 PDF 线索。附件中“单批新增 3 份 JSON、205 条”的说法缺少本轮独立的前后清单，应保留为待核历史陈述。赛事实例包括日体大第 333 回、世田谷、早稻田、平成国际、东海、上尾、MARCH、国士馆、箱根预选及 Legacy 半马。来源发现、下载、覆盖核验、解析、身份匹配和完成授权导入各有独立证据。PDF 可读只说明原件可读。

本轮读取了 5.8A 私有验收清单列明的五份官方原始成绩 JSON，逐文件重算均命中归档 SHA-256。该固定集合在库存表中的 1,290 个记录分为 1,023 个完赛、232 个 DNS、32 个 DNF、3 个 DQ，同一成绩的两个排序视图只计一次。不同来源的全量生产覆盖尚需按赛事另行盘点。公开仓库可从[上期移交说明](../phase-5-7e-acceptance.md)追溯采集线索。

5.8A 私有包的 `DELIVERY-MANIFEST.json` 对应 `85fd177b3b61f24718851a261e10e5831747b7c6`，本轮 41/41 个清单文件原始摘要一致。`IMPORT-READY-CANDIDATES.json` 的 SHA-256 为 `c1d69106304048b366f27a111d73cccdf43b95d753aec30e83a1976ddc055e7e`，包含 101 个不同候选记录、100 个不同选手 ID。历史独立验收记录有 1,117 条重评、122 条严格关联、101 条可申请导入。历史预演为 140 → 241、写入标志为 false，模拟重放为 0 新增、101 重复。整体案件池另保有冲突和时间证据缺口，不能把全池都认作已通过。

本轮将 101 个拟导入正式成绩 ID 与 main 的 140 个正式记录比对，交集为零，正式成绩文件 SHA 与历史验收登记相同。这个检查只证明当前仓库和既有预演的关系。若需提交正式导入申请，应重新复核来源哈希、比赛当期身份、自然键重复与退赛状态，并提交用户逐批决定。新工作区缺少私有包时标注“原件未核验”，不得用文档数字补造候选或签收。[正式成绩数据](../../data/performances/results.json) · [成绩契约](../performance-results.md)

## 部署证据的有效期

历史 Phase 3 留有 HTTPS、备份和访问验收报告。Phase 4.3/4.6 交付对应 `df895e0` 和 `4c3dc25`，2026-12-04 的公网浏览器日志为 33/33 通过。12 月 10 日，本轮重新验证两个域名的 TLS 握手，证书覆盖 `ekiden.cn` 和 `www.ekiden.cn`，有效期截止 2027-03-03 00:31:06 UTC。当前运行容器的 Git SHA、备份可恢复性和回滚点尚无本轮服务器侧证明。需要此类证明时再申请只读运维核验；不得从 main 或旧 E2E 推导生产已同步。[网站](https://ekiden.cn) · [部署文档](../DEPLOYMENT.md)

## Automation 时间线

| 边界 | 经独立读取确认 | 仍取决于历史报告或私有材料 |
| --- | --- | --- |
| [Issue #33](https://github.com/stagnantwater657/ekiden-database/issues/33)、[PR #34](https://github.com/stagnantwater657/ekiden-database/pull/34) | 2026-12-08 合并。基线 `85fd177`，PR head `819c77d`，合并 `d90f48e29b2a724e2273b43429ec85de2c49f010`。11 文件、+608/-0，含 5 个原生角色、配置、交接与冻结校验。合并后 [CI #105](https://github.com/stagnantwater657/ekiden-database/actions/runs/48089541662) 的 4 个 job 成功。#33 仍开放。 | [阶段报告](../automation/phase-a-report.md)登记运行过的角色、212 项 Node、37 项 Python、28 个隔离场景、Developer 正式工作树只读自查偏差及项目层未开启信任。历史过程与本轮实测应分开引用。 |
| [PR #35](https://github.com/stagnantwater657/ekiden-database/pull/35) | 2026-12-09 合并。PR head `ed5e6bd`、合并 `8a7a81e222ffe66f6652ee1a9cf8ad5d6ae510e4`。13 文件、+2797/-4，[main CI](https://github.com/stagnantwater657/ekiden-database/actions/runs/48212507600) 成功。前台 finish、证据判定、不可覆盖的历史、可恢复索引和 outbox 已进入 main。 | 历史交接的 awaiting_review 反映创建时状态；恢复时应对照后继合并和授权。[既有交接说明](../automation/phase-b.md) |
| [Issue #36](https://github.com/stagnantwater657/ekiden-database/issues/36) | 问题开放，有一条真实的[序号 5 评论](https://github.com/stagnantwater657/ekiden-database/issues/36#issuecomment-7543409167)。本轮读取的远端 main 未含 Phase C relay。 | 先前独立审阅记录了线上旧包裹格式与冻结读取端不兼容，真实节点编辑状态核验待授权。公开评论可读与端到端消费成功是两项验收。保留独立工作树及事件，不因建设 Supervisor 重做或执行 Phase C。 |

Phase A 前、Phase A 合并后与 Phase B 合并后的 Git `data` 树对象均为 `704bfcebe76575712ca604968ed2aaeb2ccbf870`。这一证据覆盖三个提交中已跟踪的数据内容。临时目录的历史测试输出、当时的独立 Agent 身份以及生产数据库不能仅凭相同树对象重建。

