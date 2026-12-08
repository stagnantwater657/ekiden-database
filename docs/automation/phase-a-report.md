# Issue #33 · Automation Phase A 交付记录

核验日期为 2026-12-08。基线为 GitHub 默认分支 `main` 的 `85fd177b3b61f24718851a261e10e5831747b7c6`。交付位于独立分支 `codex/issue-33-native-agents`。原聊天目录没有远端；从已核实 origin 的本地仓库创建新工作区，保留原目录的研究资料及已有业务工作区。[授权正文](https://github.com/stagnantwater657/ekiden-database/issues/33)

## 客户端与原生能力

Windows 桌面包 `OpenAI.Codex 26.1201.5006.0`，随附 `codex-cli 0.174.0-alpha.17`。可用 `Get-AppxPackage -Name OpenAI.Codex`、`(Get-Command codex).Source`、`codex --version` 和 `codex features list` 核对。CLI 输出 `multi_agent deprecated true`、`multi_agent_v2 stable false`。配置使用原生角色发现和 `[agents]` 的启用及并发参数，未固定模型或改用户级 feature flags。每个会话最多三个子线程，首层主会话负责派发。V1 的 `max_depth = 1` 在 V2 被忽略，故流程也限定派发者。[版本发布](https://github.com/openai/codex/releases/tag/rust-v0.174.0-alpha.17) · [同版配置 schema](https://github.com/openai/codex/blob/rust-v0.174.0-alpha.17/codex-rs/core/config.schema.json)

Researcher 在真实工作区通过临时 stdio app-server 的 `initialize → config/read(cwd, includeLayers=true)` 查看项目层，三个值均可见。返回的 `disabledReason` 表明本机 CLI 对主仓的项目层尚未授予信任；当前默认 CLI 配置未启用这些仓库角色。维护者审阅后可自行决定是否信任该仓库，在新会话复核角色。桌面本次提供 `spawn_agent` 等协作工具，未暴露按项目角色名选择配置的参数。实际演示通过任务消息分派职责，不宣称既有桌面聊天已热加载文件。[子 Agent 与能力继承](https://learn.chatgpt.com/docs/agent-configuration/subagents)

Researcher 将项目 `.codex` 逐字复制到空临时目录，仅为诊断子进程指定该目录作为配置目录，从单独的空工作目录运行 `codex debug prompt-input`。在原生 `spawn_agent` 的 `agent_type.description` 中逐一匹配每个 TOML 的名称与完整说明，5/5 通过。同环境以 `codex app-server --strict-config --listen stdio://` 初始化，`config/read` 返回 `enabled=true`、`max_concurrent_threads_per_session=3`、`max_depth=1`。诊断未发起模型调用，临时进程已退出。角色文件无法独立把父会话的文件系统降为只读；本次 Auditor 遵守只读任务约束，需要强制隔离时由只读父会话或挂载提供。[同版角色加载实现](https://github.com/openai/codex/blob/rust-v0.174.0-alpha.17/codex-rs/core/src/agent/role.rs)

## 文件和 Git 差异

| 状态 | 路径 |
| --- | --- |
| 修改 | `AGENTS.md`，追加主会话与交接入口 |
| 新增 | `.codex/config.toml` |
| 新增 | `.codex/agents/researcher.toml`、`data_engineer.toml`、`developer.toml`、`auditor.toml`、`tester.toml`（同目录） |
| 新增 | `docs/automation/README.md`、`docs/automation/phase-a-state.json`、`docs/automation/phase-a-report.md` |
| 新增 | `scripts/automation/verify_phase_a.py` |

共 11 个交付路径。可在工作区运行 `git diff HEAD -- AGENTS.md`；对 `git ls-files --others --exclude-standard` 列出的每个文件运行 `git diff --no-index -- /dev/null <文件>` 查看新增内容，此时退出码 1 表示有差异。索引保持为空（无已暂存差异）。

已检查根 AGENTS.md、`docs/PROJECT_PLAN.md`、Phase 5.7E 验收、历史导入/修订说明、`docs/research/task-template.md`、已有研究批次/完成状态、`package.json` 的验证入口和 `.github/workflows/`。项目已有 CI、发布、SSH 和测速流程。它们沿用原配置。跨会话协调只增加一份任务状态；业务事实与审批继续使用已有契约。

## 数据证据

`git rev-parse HEAD:data` 为 `704bfcebe76575712ca604968ed2aaeb2ccbf870`。交付校验器比较工作区数据文件的路径集合及全部 Git blob。另取本机原始字节，对 96 个文件按 Python 排序的相对路径逐个拼接「UTF-8 正斜杠路径、NUL、文件 SHA-256 的 32 个原始字节」，取总 SHA-256。开始值为 `bbebd42526b5574c49520c09d91c8087a7f556f040810d2e6a0f33bbd57cd445`。普通成绩文件 SHA-256 为 `f31d28a2e7ab27070a083fdf6fafb207fa68dd713b4253c57de59b727a58d8db`。

| 从基线数据重算的口径 | 数量 |
| --- | ---: |
| 去重稳定运动员 ID / 档案 ID | 2,048 / 1,341 |
| 官方成绩观测 / 其中明确官方 PB 声明 | 2,376 / 1,249 |
| 驿传区间成绩 / 正式普通成绩 | 2,030 / 140 |
| Verified PB | 111 |
| 历史研究批次 / 研究记录 | 17 / 680 |

2,376 按 `data/rosters/profile-supplements.json` 中各档案的 `marks` 重算；Phase 5.7E 旧文字列为 2,346，本轮沿用原始文件和历史记录。5.8A 的 101 条是 Issue 已确认的候选计数，当前仓库校验器核实 140 条正式成绩及数据文件内容。它不重新裁定仓库外候选的来源或身份。

## 委派及验收

本次聊天实际使用桌面的原生协作工具，Researcher 与 Developer 的工作有重叠，前者读取环境与文档，后者独占脚本。配置、状态和报告由主会话写入。Auditor、Tester 依次接手冻结版本，各自以无父会话历史的上下文启动。Data Engineer 角色完成 CLI 发现验证，本轮没有发起数据工程任务。

| 实际标识 | 执行与回报 |
| --- | --- |
| `/root`（Orchestrator） | 核对 Issue 和 main，创建工作区，记录数据指纹，写入角色与交接，分派任务、归集发现。 |
| `/root/researcher` | 比对本机版本与同版官方源码；从 CLI prompt-input 中核对五个原生角色，查明真实工作区的项目层信任状态。 |
| `/root/developer` | 只写 `scripts/automation/verify_phase_a.py`；在真实工作区运行初版校验，交付后冻结。 |
| `/root/auditor` | 直接复读 Issue、全部 11 个路径及 Git 差异，独立重算数据字节指纹、140 条正式成绩和基线 SHA，首审报告两项 P2 及一处恢复路径缺失。 |
| `/root/tester` | 从文件恢复任务、授权、基线、状态与停止条件；运行原生验证与 Node 测试，并在隔离克隆复现首版漏检。 |

**首轮审计与测试。** 校验器首版 SHA-256 为 `2126c9145b19112eb410aba1deaf64616f0fb611f5b2cfb0882166df976d8385`。Tester 用本地设置为 LF 的临时克隆，先确认阳性对照成功，再从同一份交付分别把 `files` 改为 1、把清单哈希改成 64 个零，或删除 `tester.toml`。首版三次均错误返回 0。正式工作区未参与反例修改。主会话在状态中补上仓库和工作区定位，并将检查器缺口交回 Developer。

**已有项目验证。** Windows / Node 24.4.1 / npm 11.4.2 / Python 3.10.0。以下三个命令退出码均为 0。

| 命令 | 实测结果 |
| --- | --- |
| `npm test` | 212 通过，0 失败、跳过或取消。 |
| `npm run data:validate` | 验证 11 届赛事，2,030 条出赛记录。 |
| `npm run research:validate` | 17 个研究批次、680 条记录通过结构和引用检查，历史人工复核提示保留。 |

未运行 `research:complete`（NOT APPLICABLE，本期没有逐人完成声明）。未运行前端 typecheck、lint、build、浏览器 E2E 或部署/Docker/SSH 套件，本期未改前端、应用依赖或部署路径。没有运行会写入数据的导入命令。后续调度的机器条件、权限与停止条件见[本地调度选项](README.md#可选本地调度)。

**有限修复与复验。** Developer 在原脚本中补查文件数、冻结原始哈希、全部交付文件、任务依赖和写权限归属。修复后脚本 SHA-256 为 `a0105cadae91467d92d2b8f110a1eb2f33a3c3e5c796166b1ab049167979e4a7`。Auditor 核对冻结脚本，独立从数据文件重算上述哈希，确认两项 P2 和工作区定位问题已关闭。Tester 对同一摘要复验；真实工作区和隔离克隆的正常对照均退出 0。以下七项单独运行均退出 1，错误定位符合预期。

| 隔离反例 | 复验结果 |
| --- | --- |
| 状态文件数为 1；原始清单哈希为全零（两次独立测试） | 分别拒绝错误计数、错误摘要 |
| 删除 tester.toml；删除任务表（两次独立测试） | 分别定位缺失角色、缺失交接 |
| 审计者同时登记为执行者 | 拒绝自审 |
| 任务声明越权路径；工作区新增未经授权文件（两次独立测试） | 分别拒绝越权声明、实际路径 |

**恢复与停止。** 无父聊天历史的 Auditor、Tester 均从工作区还原分支、基线、授权与停止条件。Tester 另在带完整交接的待审临时副本中启动新进程，成功读出 `awaiting_review` 和等待用户审阅的下一步。原始字节清单开始值与结束值相同。LF 工作区是该冻结指纹的复验条件；换行转换也会触发差异。这个验证覆盖本地工作区保留时的换会话恢复，删除工作区仍会丢失未提交文件。

最终交接状态为 `awaiting_review`，已关闭首审发现。分支仍停在基线 SHA，1 个已跟踪文件有修改，10 个新增文件尚未暂存。完整 Git 差异随本地交付附上。下一步仅为用户审阅本轮交付。

## Issue #33 第二轮有限修复

本轮接手上一轮的 `awaiting_review` 交付。授权来自 2026-12-08 仓库所有者评论；仅涉及校验器冻结摘要、Git 忽略文件及相应交接。前文保留首次交付的历史记录。[本轮授权](https://github.com/stagnantwater657/ekiden-database/issues/33#issuecomment-7519746901)

### 接手与文件范围

执行前将全部 Git 差异（含未跟踪文件）重新生成，与原 `../issue-33-review.patch` 逐字节比较。SHA-256 为 `75905d6e8a4e5b29bbf94e26a34ad814f4161d84bd4b4f7ec8964af15ab89e32`。origin 指向 `stagnantwater657/ekiden-database`，分支为 `codex/issue-33-native-agents`，HEAD 为 `85fd177b3b61f24718851a261e10e5831747b7c6`。起始 Git status 与上文列出的 1 个已跟踪修改、10 个未跟踪文件吻合，暂存区及忽略文件清单均为空。

| 本轮修改文件 | 执行前 SHA-256 | 本轮差异 |
| --- | --- | --- |
| `scripts/automation/verify_phase_a.py` | `a0105cadae91467d92d2b8f110a1eb2f33a3c3e5c796166b1ab049167979e4a7` | 在正常入口核对脚本摘要和审计记录；追加忽略文件的枚举和路径核验 |
| `docs/automation/phase-a-state.json` | `9c393f55960a92675b452d28cef5ca19bce115731ee025f8e05eab1a65bd023a` | 登记本轮授权、负责人、审计摘要、测试结果和停止条件 |
| `docs/automation/phase-a-report.md` | `9e69a3ec806c7a6b93c159928ce99c8330da73ba14f674169d3e72af2f53eaae` | 追加本轮证据与独立冻结记录 |

此次审查使用相对于上轮交付的[三文件增量 diff](../../../issue-33-limited-repair.patch)。它与上轮完整补丁位于工作树旁，均可独立读取。状态、报告属于未提交交付的一部分，恢复时须保留本工作树及其证据。

### 两项修复

1. 正常入口要求 `handoff.verification.audited_script_sha256` 是 64 位小写十六进制，按原始字节计算当前 `__file__` 的 SHA-256。随后要求固定报告路径中有且仅有一行匹配的审计记录。校验只读，缺失、格式错误或摘要不同均失败。状态文件中的路径或新摘要不能替换这项独立核对。
2. 工作区检查保留已跟踪、已暂存及普通未跟踪文件，并用 `git ls-files --full-name --others --ignored --exclude-standard -z` 列出忽略的未跟踪文件。从仓库根目录采集 Git 的完整仓库相对路径，用 NUL 分割，保留文件名中的空格和特殊字符。两类未跟踪路径使用同一份既有的 11 个精确文件名清单。相同目录里的其他文件也会被拒绝。

### 委派与冻结

- Orchestrator `/root` 比对上轮完整补丁，记录原始工作区与数据哈希，接收独立审计结论后负责登记摘要及最终状态。
- 原 Developer `/root/developer` 独占校验器并交回冻结实现。其交付后在正式工作树运行过 `python -B scripts/automation/verify_phase_a.py`（旧摘要，退出 1）、`Get-FileHash` 和一次单独的 `verify_scope()`（输出 11）。这次只读自查偏离了要求的测试地点。无暂存或写缓存命令，未做这三条命令前后的单独快照；以下验收用例均由 Tester 在临时克隆独立运行。
- 原 Auditor `/root/auditor` 只读还原旧脚本，对最终文件独立计算并复算摘要。审计覆盖五处差异、两路 Git 路径、异常失败分支、固定报告的唯一记录、既有白名单与链接处理。核对工作区后明确准予冻结。
- 独立 Tester `/root/tester_recheck` 在无父会话历史的新上下文中从磁盘恢复任务，使用临时克隆执行测试。下方记录 Auditor 实际批准的脚本摘要。

```text
audited_script_sha256 = 15f8a4abc0590275f8cb22f28d9ae6a41fb3e4d459076d45ede7ee57d1fdf394
```

### 独立 Tester 结果

Tester 从本机存储恢复授权和基线，先在纯 HEAD、LF 检出的临时克隆运行既有回归，再从磁盘复制冻结版本。所有矩阵用例在工作区外执行。下表的 0 表示成功，1 表示程序拒绝验收。对照使用相同分支和基线 SHA。

| 哈希输入或操作 | 实测退出码 |
| --- | ---: |
| 正确脚本、状态、审计记录 | 0 |
| 只改脚本注释 | 1 |
| 删除摘要键、写入 null、写入空串（各测一次） | 1 / 1 / 1 |
| 63 位、64 位含非 hex 字符、大写摘要（各测一次） | 1 / 1 / 1 |
| 格式合法但不匹配的 64 个零 | 1 |
| 删除 verification 对象 | 1 |
| 改动脚本，同时将状态换成新算的摘要 | 1，固定报告中的独立记录不匹配 |
| 恢复正确脚本和摘要 | 0，另一次在同一临时副本中实测由 1 恢复为 0 |

| Git 工作区情形 | 实测结果 |
| --- | --- |
| 纯 HEAD，尚无 Phase A 交付文件 | porcelain、普通和 ignored 清单均空；此项确认 Git 对照 |
| 完整待审交付，无额外路径 | 正常入口 0，共 11 条差异（1 个已跟踪、10 个未跟踪） |
| 10 个授权未跟踪路径全为普通文件 | 0 |
| 10 个授权未跟踪路径全被忽略 | 0 |
| 8 个普通、2 个忽略，均在精确清单内 | 0 |
| 普通文件 `docs/automation/extra.txt`、根目录 `user-notes.txt` | 各 1 |
| 被既有 .gitignore 忽略的 `docs/automation/extra.log`、`.env`、`.next/cache/user-note.bin` | 各 1 |
| 普通、忽略的越权路径同时存在 | 1，错误输出列出两者 |

授权文件的忽略场景使用临时克隆的 `.git/info/exclude` 精确匹配文件；越权用例也验证了仓库现有 .gitignore 的真实规则。28 个隔离场景均符合预期，另做一次恢复操作。每次执行前后比对临时工作区全部文件路径与内容哈希，并比较索引、exclude 与两份未跟踪清单。29 次调用均保留了输入夹具与用户文件。

| 原有检查与回归 | 本轮结果 |
| --- | --- |
| Phase A 原七项反例 | 错误数据文件数、错误数据清单、缺角色、缺任务表、自审、声明越权、实际越权各退出 1；正常与待审状态恢复均退出 0 |
| `npm test` | 212/212 通过，退出 0 |
| `npm run data:validate` | 11 届赛事，2,030 条出赛记录，退出 0 |
| `npm run research:validate` | 17 批、680 条记录，退出 0 |
| `python -B tests/roster_registration_test.py` | 10/10 通过，退出 0 |
| `python -B tests/performance_import_test.py` | 19/19 通过，退出 0 |
| `python -B tests/roster_pipeline_test.py` | 8/8 通过，退出 0 |

既有回归的纯 HEAD 克隆共 319 个文件；每项前后比对清单与索引，内容一致。未运行前端 typecheck、lint、build、浏览器 E2E、Docker 或部署套件，本轮修改集中在 Python 校验和交接文件。`research:complete` 不适用，本轮没有逐人研究完成声明。

### 业务数据与工作区

执行前后对同一文件路径逐个计算原始字节 SHA-256，并比较路径集合。下表中清单摘要的算法沿用前文。五个受保护脚本及规则为 `identity_matching.py`、`identity-school-aliases.json`、`performance_import.py`、`roster_registration.py`、`roster_rematch.py`，均在 `scripts/` 下。

| 核对对象 | 执行前 SHA-256 | 执行后 SHA-256 |
| --- | --- | --- |
| 数据全树 96 个文件 | `bbebd42526b5574c49520c09d91c8087a7f556f040810d2e6a0f33bbd57cd445` | `bbebd42526b5574c49520c09d91c8087a7f556f040810d2e6a0f33bbd57cd445` |
| 普通成绩文件 | `f31d28a2e7ab27070a083fdf6fafb207fa68dd713b4253c57de59b727a58d8db` | `f31d28a2e7ab27070a083fdf6fafb207fa68dd713b4253c57de59b727a58d8db` |
| 身份匹配、注册和导入规则 5 个文件 | `66b3603f714ea568294774779f4ddc4c33e3ce343daf1ec3ee853c660aa246d2` | `66b3603f714ea568294774779f4ddc4c33e3ce343daf1ec3ee853c660aa246d2` |

正式普通成绩仍为 140 条，5.8A 的 101 条候选未导入。数据全树比对覆盖稳定 ID、选手档案、普通与驿传成绩、官方 PB、Verified PB、历史审批与研究日志。最终 HEAD、分支、Git status 与接手时相同；11 个旧交付路径中，仅上表三份交付文件内容有差异。逐文件 diff 已用 `git apply --reverse --check` 在最终文件上验证，未执行应用操作。索引没有暂存差异，忽略的未跟踪文件为零。

### 限制与停止条件

报告与状态的双重核对可发现脚本字节漂移，以及随之重写状态摘要的情形。具备三份文件写权限的一方可以同步篡改全部本地证据，或删除自检代码；可信的审计摘要仍应取自独立复核者或此次聊天。校验对象为 Git 工作树文件。空目录和 Git 元数据不属于这份文件清单。已有符号链接处理、CLI 项目信任和调度设置保持原状。最终状态为 `awaiting_review`，后续等待用户审阅。
