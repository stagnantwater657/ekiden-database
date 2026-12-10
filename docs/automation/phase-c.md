# Phase C · GitHub 交接协议

前台 `finish` 把任务状态、证据和下一轮提示词保存在本地。操作员可以另行批准向指定 Issue 追加一条最小事件。事件提供任务状态、测试、独立签收、CI、阻塞类别和获取提示词所需的摘要。完整提示词由用户在选定的私有会话中提供。

```mermaid
flowchart TD
  F["finish：核对 Git、测试及独立签收"] --> H["私有归档、索引及 outbox"]
  H --> E["prepare：验证来源和附件字节，预览事件"]
  E --> A{"用户批准本次摘要及目标 Issue？"}
  A -->|是| J["持久记录发送意图，查询历史，最多发送一次"]
  A -->|等待| S["本地停止"]
  J --> I["GitHub Issue 评论"]
  I --> R["读者按需读取，核对作者、位置和独立事件摘要"]
  H -->|用户选择私下提供附件| R
  R --> W["展示结果，等待用户确认"]
```

## 公开字段和读者凭据

事件绑定任务 ID、序号、基线与当前提交、交付指纹及来源归档摘要。任务标签、证据链接和阻塞原因均从允许清单产生。程序对照归档原文校验 outbox 文件的 UTF-8 字节。未知字段、签收缺失、未完成或失败的相关 CI 都不能产生成功事件。对于失败、暂停和等待授权的交接，事件保留其原始状态。

公开仓的 Issue 评论可被第三方读取，评论也可被编辑或删除。生产端固定目标仓库、Issue 及发布者数值身份。消费端核对作者、评论位置、编辑状态和事件摘要。应从独立的可信渠道取得摘要。仅凭评论中自报的哈希不能验证其来源。[Issue 评论 API](https://docs.github.com/en/rest/issues/comments#create-an-issue-comment)

## 评论格式和第 5 号历史事件

新增评论使用同一种 v1 格式，全篇四行，用 LF 分隔，末尾没有换行。

~~~~text
<!-- ekiden-relay-v1 {event_id} -->
```json
{单行规范事件 JSON}
```
~~~~

事件键是对数组 `[仓库名, 36, task_id, sequence]` 的规范 JSON 计算 SHA-256。事件摘要则覆盖完整事件对象。两者都使用 UTF-8、按键排序、ASCII 转义、无多余空格的 JSON，禁用 NaN。消费者重算两者，比较标记与正文身份，并核对从可信交接取得的事件摘要。普通评论及评论中自报的摘要不能提供签收依据。

唯一的历史例外是 [Issue #36 的原评论 7543409167](https://github.com/stagnantwater657/ekiden-database/issues/36#issuecomment-7543409167)。它使用 `<!-- phase-c-relay-event:v1 -->`、标题、摘要说明和多行 JSON，只供读取。该任务的序号 5 已占用；原评论缺失、换 ID、改写或与规范格式重复时停止，保留原历史。发布者数值 ID 为 `173926957`，Issue 数值 ID 为 `6885850232`。

| 校验对象 | 第 5 号固定值 |
| --- | --- |
| Event ID | `df4fbe805704cb73eb2ed7d3288e3ad6e98ce825ef994a25ebcc8653f2ae3b88` |
| 公开事件规范 JSON SHA-256，供 `consume --event-digest` 使用 | `21ad61f87b7c7cdee09a0c44b88e020a45e31ee5adfcced9abdf2df8adda0f8c` |
| 原评论正文 UTF-8 字节 SHA-256，含标记与说明文字 | `a645d7544672eae74683ec6ec9ce1026c862e5c0ff311918dcbf950192e021d8` |
| 私有来源归档摘要 | `b9eb4df002dd71a9f6ccb6df607d8d6cab41f3fa26c0ffa4b6550c6503097add` |
| 原归档中的交付指纹 | `c764bf645a32eebf33579cec34f40eecfc866235124d70ed851f2a029568b4e5` |

原归档生成的事件摘要为 `eefd8f1fa2c2ee2e738cf82640a9a793244d576a4f510efbf8f06423e8226b6f`。线上事件的 `delivery_fingerprint` 取隐私分离后双签的公开文件指纹 `8c7a6f7457bb50b7bda8f2eac99a525a1e58f3143833cd14a85e329219c9b8d0`；其他事件字段相同。旧发送意图不能作为最终事件的回执。恢复时保留两份材料及各自摘要，使用最终事件的独立摘要核验原评论。

### 评论编辑状态

REST 分页 GET 提供评论 ID、作者、位置和秒级时间戳。同秒编辑或改回原文需要额外的编辑证据。真实适配器使用评论的 REST `node_id` 查询 `IssueComment.lastEditedAt`，核对响应类型、节点 ID、URL 和显式空值；错误、缺字段或仅有 schema 均无法签收。GitHub 对该只读 Query 使用 HTTP POST，需单独授权；只允许 GET 时保持未验证。隔离测试可验证判定逻辑，实际评论的字段值仍须在授权后读取。[GitHub GraphQL 调用约定](https://docs.github.com/en/graphql/guides/forming-calls-with-graphql)

获得这项具体授权后，操作者可为当次 `consume`、`read`、`reconcile` 或 `publish` 指定 `--allow-graphql-post`。该参数只启用固定的编辑状态查询。创建评论仍须独立的发布批准；第 5 号历史序号始终只读。

调用方提供其他适配器时也须提供明确的未编辑核验结果。缺少这项能力或证据时，消费者拒绝签收。发布前还须确认该适配器有权执行编辑状态查询。

## 通道与权限

| 通道 | 读取和保留条件 |
| --- | --- |
| 指定 Issue 评论 | 适于短摘要。当前实现按页查询，对单次发送和恢复作本地登记。新评论需要目标库的 Issues 写权限。 |
| 固定提交中的文件 | 可按 SHA 取回，公开提交会长期保留内容。 |
| Release 与附件 | 创建 Release 需要 Contents 写权限，并引入发布和标签的生命周期。 |
| Actions 工件 | 读取取决于仓库访问权与工件保留期。 |
| 用户选择的私聊附件 | 可传递完整提示词。用户先审阅内容、确认受众，再以事件中的 SHA-256 核对文件。 |

ChatGPT 的 GitHub 连接能力随产品界面和仓库授权而异。支持的连接器可按需读取仓库内容。读取端应先查询指定 Issue，再展示通过校验的记录。普通 Issue 评论的实时监听不属于此接口。[OpenAI GitHub 连接说明](https://help.openai.com/en/articles/11145903-connecting-github-to-chatgpt)

## 本地操作

从仓库根目录运行。已有交接的工作树使用 `docs/automation/.local/`，其中 `tasks/` 是任务单，`history/` 是不可覆盖的源记录，`task-handoff.json` 是可重建的最新索引，`outbox/` 保存完整附件。新进程使用同一工作树即可恢复；在新克隆中恢复个人交接需由用户从可信私有备份还原这些文件。公开仓库中的 Phase B 文件是历史发布快照。操作员从可信交付取得任务 ID、序号和来源摘要。

任务单中的通用约定包括任务 ID、阶段、完成目标、测试配置和各角色的文件所有权。每次运行的实际授权、执行结果、签收、分支观测和提示词属于本地数据。现有冻结任务单中的旧 `record_path` 可以保留；创建新的带有真实内容的任务单时，应写入私有目录。普通 `git add` 遵从仓库的定向忽略规则。手动强制添加或把私有文件复制到其他未忽略的位置仍可能将内容放入索引。

```text
python -B scripts/automation/task_handoff.py show --json
python -B scripts/automation/relay_issue.py prepare --task <任务ID> --sequence <序号> --source-digest <来源SHA256>
python -B scripts/automation/relay_issue.py read --task <任务ID> --sequence <序号> --source-digest <来源SHA256>
```

`prepare` 为离线预览。实际发布前，用户需审阅本次事件的完整公开字段，并批准指定仓库的 [Issue #36](https://github.com/stagnantwater657/ekiden-database/issues/36) 及事件摘要。发布端需要已获授权的绑定身份、可用 GitHub CLI、Issues 写入权限，以及对 Issue、评论及编辑元数据的读取权限。使用 `publish` 和 `--approve` 提交事先确认的批准串。同一任务由同一台机器、同一操作系统账户发送并保留登记。

若 POST 后回执丢失，`reconcile` 可使用原序号和来源摘要查询评论，并在本地补记回执。评论缺失、被改写或同序冲突时停止。没有本地归档的读者可以用 `consume --task <任务ID> --sequence <序号> --event-digest <可信事件SHA256>` 验证记录。收件人授权 GitHub 连接器读取仓库即可查看已发布摘要；取用、分享或执行完整提示词各需用户确认。

## 验证入口

```text
python -B tests/automation_phase_b_test.py
python -B tests/automation_phase_c_test.py
```

测试在隔离目录使用合成任务、归档和 GitHub 响应。测试入口覆盖状态与附件的匹配、单次发送、网络中断、重复触发、旧序号回执恢复、可信读回及拒绝篡改。
