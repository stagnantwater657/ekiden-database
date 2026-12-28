# Automation Phase B · 任务感知与交接

本轮基线是 PR #34 合入 main 的 `d90f48e29b2a724e2273b43429ec85de2c49f010`。Phase A 归档中的 `awaiting_review` 是提交前快照。GitHub 记录该 PR 已合并，Issue #33 仍开放。以下流程针对本轮及后续显式登记的自动化任务。[Phase A 合并记录](https://github.com/stagnantwater657/ekiden-database/pull/34)

## 能力核验与触发选择

Researcher 使用 Windows 桌面包 `OpenAI.Codex 26.1201.5006.0` 中的 `codex-cli 0.174.0-alpha.17`，以及 `gh 2.98.0`。通过 `codex features list`、`codex exec --help`、`codex app-server generate-json-schema --out <临时目录>`、同版官方源代码及真实 GitHub 只读查询进行核验。

| 机制 | 可获得的事实 | 本期使用方式 |
| --- | --- | --- |
| CLI 的 JSONL | `thread.started` 带线程 ID；`turn.started`、`turn.completed`、`turn.failed` 表示回合进展；`collab_tool_call.agents_states` 可含子线程状态和可空消息 | 可选读取已关闭的本地采集文件，按线程和最后一个回合归并，只映射预先登记的子线程 |
| app-server 协议 | `turn/completed` 通知中的 TurnStatus 可为 completed、interrupted、failed 等；线程可等待批准或用户输入；协作状态可为 pendingInit、running、interrupted、completed、errored、shutdown、notFound | 本机临时生成协议并核对；本期未连接长期订阅客户端 |
| 生命周期 Hook | 本机 `hooks stable true`；同版列出 Stop、SubagentStop、Interrupt、PermissionRequest。Stop 发生在准备结束回合时，回合仍可能继续 | 保留现有 Hook 和信任设置。任何 Hook 的成功返回都不能代替产物、测试或审计签收 |
| 当前桌面会话 | Orchestrator 可原生委派、收到 Agent 结果、读取运行状态。等待用户确认、中断和验收分别记录 | 正常入口为主会话收到结果后按 AGENTS.md 调用一次 finish。有序暂停写入 paused；进程直接退出可能没有最后一次写盘 |
| GitHub | `gh pr list/view`、`gh issue view`、`gh run list --commit` 提供各自对象的状态 | 读取同仓同分支、base main 且 head SHA 精确相符的 PR；列出仓库开放 PR、指定 Issue 和当前 HEAD 的 Actions 运行。无 PR、无检查与读取失败分开保存 |

CLI 客户端与 app-server 使用不同的事件名称。同版没有本项目的技术验收事件。研究阶段实际读取到 PR #34、其 head 的四项成功检查以及开放的 Issue #33。项目层 CLI 信任保持原状。[同版 CLI 事件](https://github.com/openai/codex/blob/rust-v0.174.0-alpha.17/codex-rs/exec/src/exec_events.rs) · [同版服务协议](https://github.com/openai/codex/blob/rust-v0.174.0-alpha.17/codex-rs/app-server-protocol/schema/json/ServerNotification.json) · [同版 Hook 定义](https://github.com/openai/codex/tree/rust-v0.174.0-alpha.17/codex-rs/hooks/schema/generated) · [官方 Hook 说明](https://learn.chatgpt.com/docs/hooks) · [GitHub CLI](https://cli.github.com/manual/gh_pr_list)

## 一次收尾如何工作

1. **采集。** `task_handoff.py` 从任务单恢复授权、期望目标与负责人。主会话负责把桌面协作工具的真实回报和独立签收写入任务单；工具自动读取分支、HEAD、索引、工作树、未跟踪及忽略路径、基线以来已提交的路径、交付文件指纹、项目计划、Phase A 归档和 GitHub。旧计划中的历史建议保留来源与日期。
2. **测试。** 当前许可配置 `phase-b` 只将三个实现模块和测试模块复制到临时目录，运行固定 unittest 入口。用例创建合成 Git 仓和固定 GitHub 响应。计划、Agent 消息、CLI 输出与生成的提示词均不能作为待执行命令。暂停、缺少授权或越权更改时不启动这套测试。
3. **判定。** `task_decision.py` 对当前交付指纹核对开发结果、独立 Auditor、独立 Tester、测试及相应 PR/CI 门槛。签收录入由 Orchestrator 执行，指纹包含交付路径与字节、索引差异、分支与基线、计划、归档、任务授权和参与者。任务单的动态结果/签收与生成文件不参与自引用哈希。它能发现漂移；对任意改写本地代码和签收记录的人不提供身份认证。
4. **生成与展示。** 只从可追溯到明确需求或计划原文的候选及历史待办中选择，过滤已经开始、完成或已经发出的任务 ID。没有后续业务依据时不猜测。明确要求交回用户审阅时，可以自动生成一个单独的只读审阅任务，无需手写下一任务的正文。通过本地交付验收后提示词保存在 outbox；缺证、失败或待授权时仅记录状态。生成后等待新的确认。
5. **保存。** `task_store.py` 在同机进程锁内分配版本号，以不覆盖的文件创建方式发布内容摘要命名的历史快照。每条记录绑定前一条摘要；已提交的历史快照是恢复依据。最新 JSON 是原子替换的视图，Markdown 是历史中同一段提示词的独立副本。进程中断后 `show` 可修复缺失或落后的视图；发现与历史冲突的人工编辑时停止。重放不产生第二个提示词。

### 给下一轮提供依据

新任务使用独立的 `task_id` 和一份任务单。沿用示例中的 `authorization`、`requirements`、`agents`、`reviews` 与 `test_profiles`；`record_path` 填自己的仓库相对路径，并列入确切授权文件。每条 `candidates` 指定稳定 ID、标题、目标、来源原文、拟议文件、测试与验收条件。来源须对应当前明确需求或项目计划内的一行。按候选排列顺序选择，没有依据时保留空列表。提示词的十二个部分由实际 Git/GitHub、测试、历史交接和选中目标组合生成。

CLI 已保存 JSONL 时，可在任务单登记 `cli_thread_id`，并给已知子 Agent 登记 `thread_id`，然后运行 `python -B scripts/automation/task_handoff.py finish --task <任务单> --events <已关闭的JSONL文件>`。只接受匹配的线程，记录输入摘要；断流时按中断处理。捕获文件可能含私有输出，应放在工作区外。没有采集文件时，使用桌面前台委派和实录结果。自动监听、调用下一轮 Codex 和重新授权都不在这条入口内。

## 状态与判定目标

| 状态 | 触发条件或使用方式 |
| --- | --- |
| pending / running | 已登记或正在执行，可保存中间交接 |
| failed | 执行失败、适用测试失败、独立复核未通过，或对应 PR 的 CI 失败 |
| interrupted | 用户暂停、回合或子 Agent 中断 |
| awaiting_authorization | 缺少当前任务的用户授权依据 |
| blocked | 关键信息无法核实、基线/范围不符或交接冲突 |
| awaiting_review | 等待签收、PR 或运行中的 CI；本地交付已验收但用户尚待审阅时也使用此状态 |
| completed | 任务单规定的目标取得全部所需证据 |

`technical_complete` 独立表达技术验收。目标 `local_review` 允许授权范围内保留未提交修改；`completed` 要求工作区可交付；`pr` 另要求对应 PR 和成功的 CI；`merged` 还要求该 PR 已合并。运行在同一 SHA 上的 main 分支 CI 单独列为历史事实，不证明本地未提交修改已通过 CI。部署状态需要独立的部署证据，本期不认定部署。

对于要求 PR 或合并的任务，先冻结静态任务单和实际交付，再在同一 HEAD 上取指纹和收签。相对 HEAD 只更新回合事件、角色状态/回报和签收，且未暂存时，采集器如实列入 `git.receipt_changes`。重新分配文件、修改授权或实现、暂存任务单都会重新触发交付检查。`finish` 正常退出表示交接已成功落盘；调用方应读 `status`、`reason`、`technical_complete` 决定停在哪里。

### GitHub 临时查询失败

`inspect` 和 `finish` 只重试失败的那条只读查询，覆盖 PR 列表与详情、Issue 详情、Actions 运行列表和合并后的作业补查。请求超时、连接中断、临时 DNS 故障以及 HTTP 408、500、502、503、504 可重试。首次失败后等 1 秒，再次失败后等 2 秒，单次超时 25 秒，每条查询最多尝试 3 次。

权限、凭据、证书、限流、无法识别的错误和无效 JSON 不做短时重试。命令行错误明确包含 `Retry-After` 或 `retry after` 时也会停止。恢复后沿用同一次收尾，成功的查询、测试、归档和通知不会因为重试而重做。重试次数不写入成功快照，避免同一份证据产生额外历史。持续失败仍按原规则判定，作业补查失败不会掩盖其他工作流的已知失败。此机制不重试发布、合并或部署，也不在后台重跑任务。

### 合并后工作流缺少 PR 关联

优先使用 GitHub 工作流记录里的 PR 编号。仅当同仓库、同分支、同提交的唯一 PR 已合并到 main，且对应的 `pull_request` 运行明确返回 `pull_requests: []` 时，才按运行编号和尝试次数[只读查询本次作业](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt)。逐项比对 PR 检查详情链接、作业编号、工作流名、作业名、分支、提交与执行结果。失败和进行中的检查仍按原规则处理。缺字段、归属冲突、列表不全或无法核实时不认定通过。

私有交接保留原始空列表和精简的作业证据，排除步骤、运行器信息与日志。恢复旧任务时，在原任务工作树用修复后的 `task_handoff.py` 对原私有目录执行 `finish`，再用 `show` 复读。新证据追加到历史，已有快照保持原样。单独执行 `show` 不联网补证。Supervisor 和 Relay 使用同一组证据重新核对归属。

## 文件、验证与边界

- [任务单](tasks/phase-b.json)保存本轮输入、实际委派和签收。最新交接在 `task-handoff.json`；`history/` 保存历次事实，`outbox/` 保存每个来源任务最多一份的提案。运行 `show` 可在新会话直接获得可复制全文。
- `python -B tests/automation_phase_b_test.py` 为离线回归入口，覆盖用户指定的 15 类场景及并发、恢复、异常输入。真实网络另由本轮收尾查询。数据保护对比采用已冻结的 96 个数据文件及 5 个匹配/导入规则文件清单。
- 现有测试 profile 服务本项目自动化模块，GitHub 查询最多列 100 条开放 PR / 对应分支 PR / SHA 上运行。运行依赖 Git、GitHub CLI 的现有只读访问、Python 3.10+ 与同一台机器支持原子替换和硬链接的本地文件系统。网络中断时保留不可用状态。多个机器同时写入同一共享目录不在验证范围内。
- 若以后另行授权实时运行，需确认客户端版本、Hook/自有 app-server 客户端的信任与停止语义，绑定线程标识、重复投递与中断恢复，再验证权限和输出路径。当前没有安装服务、启用调度或配置项目级 Hook。
