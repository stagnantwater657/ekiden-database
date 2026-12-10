# 多 Agent 任务交接

接手时先运行 `python -B scripts/automation/task_handoff.py show`，读取[最新交接](task-handoff.json)及其指向的完整提示词。首次运行前从当轮任务单恢复。项目正式事实继续遵守根 AGENTS.md。[Phase A 状态](phase-a-state.json)保留为当时的验收快照。

### 当前收尾入口

以下示例针对既有 Phase B 归档。含真实执行回报或私有 Prompt 的新任务，请改用仓库外的专用目录和 `inspect/finish/show --private-dir <目录>`，任务单为目录中的 `task.json`。默认模式会把历史和 outbox 写到工作树内。参见[私有交付与恢复](../project-supervisor/README.md)。

1. 主会话在[本轮任务单](tasks/phase-b.json)登记任务 ID、用户原始要求、授权、明确的完成目标及各角色回报。新任务复制格式并使用独立 ID。带有明确来源的后续需求可放入候选列表，选择、去重、当前进度及提示词正文由程序生成。
2. 在仓库中运行 `python -B scripts/automation/task_handoff.py inspect --task docs/automation/tasks/phase-b.json`。独立 Auditor 与 Tester 各自核验同一 Git / 交付指纹后回报 ID 和结论，由 Orchestrator 登记。缺签收、暂停和失败也要如实交接。
3. 运行 `python -B scripts/automation/task_handoff.py finish --task docs/automation/tasks/phase-b.json`。前台入口查询 Git、GitHub 并运行适用的隔离测试，自动判定、归档并展示结果。测试命令来自代码中许可的项目测试配置。后续任务若需其他测试配置，要在该任务的授权范围内增加实现。
4. 从任意新进程运行 `show`，可加 `--json`。终端显示状态、Agent、测试、PR/CI、阻塞原因和完整提示词。[能力矩阵、状态模型和恢复细节](phase-b.md)说明了哪些证据必须由主会话交回。

## 复验冻结的 Phase A

以下是历史 Phase A 的专用验收入口。须在其原始基线和规定分支的隔离副本中覆盖当时的 11 份交付文件，再运行以下检查。Phase B 的日常恢复使用上面的 `show`。新会话不能根据上一轮建议推定用户已批准。

```powershell
git branch --show-current
git rev-parse HEAD
git ls-remote origin refs/heads/main
git status --short --branch --untracked-files=all
python -B scripts/automation/verify_phase_a.py
```

## 分工与所有权

Orchestrator 使用根会话，持有任务单、状态和报告的唯一写权。项目角色定义在 `.codex/agents/`。从受信任的项目工作区启动支持该机制的新会话；仅在确认角色可选时按名称派发。当前工具若只提供任务名和消息，主会话须在消息里显式交代角色约束，日志记录实际调用方式。角色文件只能缩减部分工具能力。需要操作系统强制只读时，另开只读父会话或使用只读挂载，再核实其实际权限。

| 接受委派者 | 输入与交付 | 写权限 |
| --- | --- | --- |
| Researcher | 具体问题、截至日期 → 出处、定位、证据缺口 | 只读 |
| Data Engineer | 契约、日期和冻结的输入 → 计数、冲突、幂等评估 | 默认只读 |
| Developer | 已授权的单一任务 → 文件清单、复现步骤和限制 | 仅分给自己的路径 |
| Auditor | 已冻结的交付 → 带定位的发现、复验结果 | 只读，不能参与所审变更 |
| Tester | 已审交付 → 命令、退出码、反例和恢复结果 | 只读交付；测试临时文件在隔离目录 |
| Project Supervisor | 已归档任务、当前授权与交付证据 → 产品验收、知识修订建议、待批准 Prompt | 独立只读；Orchestrator 按[恢复与通知协议](../project-supervisor/README.md)登记结果 |

主会话一次最多派发三个子任务，子 Agent 不再委派。每次派发前在状态的任务表登记任务、实际负责人、读写范围、依赖和状态。只有读集合与其他任务的写集合不相交，且写集合也互斥，才能并行。文件移交前原负责人必须结束写入；与既有未提交修改重叠时停止并报告。主会话逐次更新完整状态，写入时使用同目录临时文件加原子替换；中断后从最后完整的状态与磁盘差异恢复。

## 数据任务沿用现有契约

执行前按根 AGENTS.md 选择 A 或 B，沿用[研究任务模板](../research/task-template.md)。A 走官方数据批量验收，B 涉及 Verified PB 或逐人完成声明，须保留独立授权、v2 日志、completion plan 与独立事实复核。混合任务分别验收。官方 PB 声明、Verified PB 和数据库已知最佳分别保留来源和口径。历史匹配只接受符合比赛日期的证据，禁止用后来的名册倒推；稳定 ID 与历史人工审批保持原义。详见[历史匹配验收](../phase-5-7e-acceptance.md)和[受控修订](../data-revisions.md)。

将来如获正式导入授权，主会话冻结输入、日期、候选清单与基线，指定**唯一写入者**使用现有项目入口。其他 Agent 只读取冻结副本。即使涉及多个数据文件，整批导入也只能交给一个写入流程；核对去重、幂等与回滚证据后再交接。Phase A 的权限只覆盖自动化搭建，5.8A 的 101 条候选停在待导入状态。

## 验收顺序

1. 执行者交付实际差异、独占路径与证据，主会话冻结本轮版本。
2. 独立 Auditor 核对作者身份、全部差异（含未跟踪文件）、授权、冻结数据及证据路径，只向主会话返回发现。
3. Tester 对同一版本运行适用测试，在新进程或新上下文复读交接。记录每条命令的结果、未执行项和原因。
4. 主会话仅将发现退给原文件所有者作有限修复；如需扩大授权，保持 blocked。没有发现则记录无需修复。
5. Auditor 复核修改，Tester 对修改后的版本复跑受影响检查。发现未关闭时回到有限修复或保持 blocked。
6. 主会话汇总实际 Agent 标识、测试结果、Git 状态、数据哈希、剩余限制及下一步，更新状态为 awaiting_review 并停止。

状态 JSON 是可复制的交接格式。开启新任务时更新阶段、仓库/分支/基线 SHA、数据基线、任务、状态、授权来源与范围、任务所有权、阻塞、实际参与者、证据路径及下一步；保留前一阶段的报告。当前校验脚本固定核对 Issue #33 的范围和基线，只适用于本轮。恢复时先读状态，不清理旧目录、不从角色名称推断已有执行。

## 可选本地调度

今后若另获授权，Windows 任务计划程序可定期从指定工作区运行上述只读校验，将退出码和摘要写入工作区外的运行日志。维护者需先确定运行账户、可用的 Python/Git 路径、运行时间、日志保留和通知方式，设置重复实例跳过，并用一次前台执行验证退出码。若需要模型值守，还需另行确认客户端、访问凭据、使用额度和可用权限；固定只读父环境，遇到 blocked、awaiting_review、基线变化或下一阶段即退出。此方案尚未启用。
