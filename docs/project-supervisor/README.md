# Project Supervisor · 项目监督与规划

在新会话中从本页恢复项目。先看任务对应的工作树，再判断历史结论是否仍然适用。一个账号或一台电脑的聊天记录不能作为项目的唯一依据。

| 要回答的问题 | 从哪里取得证据 |
| --- | --- |
| 网站为谁建设、优先服务什么查询、数据口径与长期决策 | [产品和数据](PRODUCT.md)、[项目愿景及早期规划](../PROJECT_PLAN.md)、[研究入口](../../AGENTS.md) |
| 哪些阶段已经合并，历史统计在什么时间有效 | [阶段来源索引](HISTORY.md)、对应 PR 的合并 SHA、实际文件树及 Actions |
| 当前任务、交付、CI、剩余阻塞和最近授权 | 本轮用户指令、当前 Git、GitHub 与[前台交接](../automation/README.md)。已提交的 Phase A/B 状态文件是当时快照 |
| 如何独立审阅、何时提醒、怎样写下一步 | [审阅与恢复规约](REVIEW.md) |
| 本次任务与最新监督结论 | [建设与演练记录](ACCEPTANCE.md)。其中的日期、分支与证据摘要用于识别此轮工作 |
| 如何取得私有提示词 | 原任务的私有交付目录或经用户提供的附件；凭摘要比对。缺少私有文件时记录缺口 |

## 调用与恢复

主会话收到阶段完成、CI 改变、用户要求规划或阻塞消息后，先核实授权、任务 ID、分支、HEAD、文件所有权和审阅来源。默认从 Git 忽略的 `docs/automation/.local/` 恢复。已有私有任务也可显式指定库外目录，三种操作共用同一 `--private-dir <目录>`；目录中的 `task.json` 省略仓库相对的 `record_path`。公开 Phase B 历史用于核对旧事实。Orchestrator 先 `inspect`，两方签收相同交付后 `finish`，新进程用原目录 `show`。终端输出可能含私有资料。

1. 在支持命名角色的前台 Codex 会话中委派 `project_supervisor`，使用独立上下文。交代工作树、具体任务、来源和只读范围，要求返回证据、判断和待批准的 Prompt。用户也可说“请用 Project Supervisor 审阅这次交付，并给出下一步草案”。
2. 当前桌面若仅提供任务名与消息，启动真正的独立子 Agent，要求它先读取 [角色 TOML](../../.codex/agents/project_supervisor.toml) 的持久指令和本页。交付记录写明实际启动方式。模型随父会话，角色配置请求高推理；工具与沙箱取决于宿主。需要技术强制只读时使用只读父环境。
3. Orchestrator 可把监督角色加入原任务的 `agents`，使用真实 ID 和空 `scope`。独立 Auditor、Tester 继续各自签收。Orchestrator 独占任务单、交接、知识记录和批准后的文档写入。
   如需归档 Supervisor 的原文，先在该私有目录保存 `<候选ID>.md`，将候选按原 Phase B 的 `candidates` 格式登记，另加 `"supervisor_draft": {"id": "<候选ID>", "sha256": "<原文的UTF-8字节摘要>"}`。只有已有判定器接受当前交付、从有来源的队列选中同一候选且摘要吻合时，正文才能进入该私有归档的 outbox。未签收的输入草案始终待用户批准。
4. 已知上次审阅的归档摘要时，运行下列前台只读检查。首次建档使用 `--initial`。结果中的 cursor 是当前历史位置；将它连同任务 ID、最后通知、未决事项和提示词摘要写入本次私有审阅记录后再交接。提交给用户的消息由主会话发送；检查器自身不会投递消息。

```text
python -B scripts/automation/supervisor_review.py --archive docs/automation/.local --after <上次已处理的归档摘要>
```

换机器时从可信仓库恢复公共知识，从用户提供的私有备份恢复任务历史、审阅游标和附件，核对 SHA。换分支时先核实该记录归属的交付，只有相同历史链的游标才可继续。收件人尚未拿到相应私有归档时可以做公共证据审阅，涉及私有签收或正文的部分保持证据不足。

## 领取一次已批准的私有提案

Orchestrator 将候选原文以 UTF-8 保存到专用库外决策目录的 `<候选ID>.md`，在用户批准准确的正文、来源和范围后写入 `<候选ID>.approval.json`。从独立的批准记录取得该 JSON 原始字节的 SHA-256。决定必须明确 `granted`、`source_task_id`、`candidate_id`、已签收源记录的 `source_digest` 和 `delivery_fingerprint`、`prompt_sha256`、执行工作树的 `branch` 和 `head`、精确文件列表 `files`、带时区的 `expires_at`。撤销时在同一目录保留 `<候选ID>.revoked`。候选来自已有交接时，正文与文件范围须与该交接相符。

在指定执行工作树内运行：

```text
python -B scripts/automation/supervisor_approval.py --decision-dir <库外决策目录> --source-task <源任务ID> --candidate <候选ID> --approval-sha256 <独立批准摘要>
```

源归档位于库外时另加 `--private-dir <源归档目录>`。命令只登记一次领取，返回允许范围，不执行提示词。领取记录位于当前账户主目录的 `.ekiden-supervisor/claims/`。有效期与撤销在领取时核验；领取后中断，先人工对账。跨设备恢复应恢复同一份私有台账；各自独立的账户和备份不共享防重状态。完整提示词、授权和回执均保留在私有位置。
