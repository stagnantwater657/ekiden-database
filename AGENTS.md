# Ekiden Database：AI 协作入口

多 Agent 任务由当前主会话担任 Orchestrator。接手时运行 `python -B scripts/automation/task_handoff.py show` 恢复本地交接，按[委派与验收流程](docs/automation/README.md)核对授权和文件所有权。任务结束、失败或收到暂停指令时，主会话将实际执行回报记入私有任务单，调用一次前台 `finish` 收尾。遇到 `awaiting_review` 或 `awaiting_authorization` 即停止；outbox 中的提示词须由用户明确确认后才可执行。

适用于 Codex、DSH 及其他助手。先检查分支、最新 main 与工作区；保留用户未提交修改。按任务边界创建独立 PR，不自动合并或部署，不修改 SSH、sudoers、BuildKit、部署授权机制。

阶段交付、阻塞或下一步规划交给独立的 [Project Supervisor](docs/project-supervisor/README.md) 复核；其提案待用户决定，Orchestrator 持有任务单写权。

## 数据验收路径

普通记录会和公路赛使用 [R19 固定流程](docs/university-results-triage.md)。先查主办方及校队官方 X 的成绩单和更正，比赛日只需日期，多日赛事可保留官方区间。只录正式完赛，不核分段。校方姓名优先，按当场大学匹配。选拔队不证明学校，只有外校或无大学证据的同名卡时为已确认的新学校独立建卡。同一次完赛以主办方最新正式成绩为准。同日同场同项不同明确组次或经核准的明确多次出走分别收录，排除配速员及非正式成绩。非关键组次和名次存疑时留空。主办方 HTTP 网页仅按固定流程逐行核准。新批次只用当前普通成绩规则，历史批次按原版重放。

- **A · 官方批量数据**：官方大学名册、身份及稳定 ID、基础档案与资料、官方 PB 声明、官方赛事成绩、历史身份匹配及数据库已知最佳。核对证据 URL、原始定位和哈希、解析与角色、身份和字段冲突、有效性、去重、幂等、页面关联、历史保护及回滚；运行项目测试、数据验证和 `research:validate`。报告 `research:complete: NOT APPLICABLE`，无需 completion plan。
  - 查 PB 时优先查赛事原榜及更正。当届官方转播机构明确引用主办方或大会官方材料中的 PB 时，按[研究手册](docs/research/athlete-research-playbook.md#a-类官方-pb-声明的取证)逐人逐项核对。独立复核通过的仅按 A 类官方 PB 声明写入本地正式库，有疑点的单独留存待核。转述不计独立第二来源。
- **B · 深度逐人研究**：Verified PB 新增或修订、指定个人深度研究及正式完成声明。沿用真实 v2 日志、搜索步骤、独立授权、completion plan、`research:complete` 及独立事实复核。官方声明和数据库已知最佳不能自动升级为 Verified PB。
- 混合任务分别验收。历史未完成状态保持，不为普通导入批次执行严格检查。普通验证发现的结构、引用或未经授权变更仍须处理。

## 资料研究前必读

涉及出生日期、出身高中、所属经历、5000m/10000m/半马 PB、三大驿传历史成绩、区间纪录、奖项或统计时，先读：

1. [研究手册](docs/research/athlete-research-playbook.md)与[具体来源目录](docs/research/source-catalog.md)。
2. [日志契约](docs/research/audit-log.md)、[回归案例](docs/research/regression-cases.md)、[持续改进流程](docs/research/lessons-learned.md)。
3. 选手资料：[生产数据契约](docs/athlete-pb-phase1.md)；历史赛事：[导入流程](docs/historical-data-import.md)及[受控修订](docs/data-revisions.md)；纪录、累计与奖项：[认定口径](docs/official-records-completion.md)。

## 不可省略的原则

- 不编造无来源事实，不从其他距离或驿传区间推算 PB；正式比赛不要求必须被 World Athletics 收录。
- 搜索失败不证明没有成绩；访问首页不等于检索整个网站。优先核验有赛事、日期与成绩的一手资料。
- 区分当前 PB 与历史 PB、正式结果与参考成绩、当届所属与永久身份；不能仅凭同名合并选手。
- 遵守具体来源的访问与使用条件，不绕过限制，不推断已经取得授权。
- 不自行放宽来源或验证标准。规则变更提交独立评审，不由执行者自批生效。

## 每次研究的交付

读规则 → 分层检索（发现、反向检索、最终核验）→ 如实记录关键词、具体来源与结果 → 验证 → 报告缺口、错误与改进建议。日志只记录实际执行的步骤，不补造旧任务访问历史。

新增/修改事实须附 `data/research/batches/` 日志；旧数据不要求一次性补录。运行 `npm run research:validate`、`npm run data:validate` 及任务要求的测试。CI 只能检查结构和部分一致性，访问真实性、身份归属、最新 PB 和证据充分性仍须独立复核。交接可用[启动模板](docs/research/task-template.md)。
