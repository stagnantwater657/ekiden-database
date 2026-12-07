# Phase 5.7E 验收与 Phase 5.8A 输入盘点

基线为 PR #31 的合并提交 `6fdab26117b652899a674adbd2e7bc2c5e84de85`。本阶段采用官方批量数据验收路径 A。严格研究完成认证为 NOT APPLICABLE。

## 名册入库与历史保护

五所大学的官方队员页面和第 103 回箱根驿传男子预选赛官方名单覆盖 20 所大学。确认 416 人，新建 363 个稳定 ID，复用 53 个。逐一在原身份库验证 53 个复用 ID 均为姓名与大学规则下的唯一候选。416 份名册档案与基线档案 ID 重合 13 份，净增 403 个去重档案 ID。

新增 900 项基础资料和 458 项公开成绩观测，后者包括 155 项官方 PB 声明，继续保存在资料观测层。当前有 2,048 个稳定 ID、1,341 个去重档案 ID、2,346 项公开成绩观测、1,249 项明确官方 PB 声明。原有 2,030 条驿传成绩、140 条普通比赛成绩、111 项 Verified PB、17 个历史研究批次及 680 条研究记录均通过内容核验。

逐校计数、正式身份绑定、页面定位、快照哈希、详情页请求和排除记录见 [来源证据](../data/rosters/second-scale-evidence.json) 与 [来源配置](../data/rosters/second-scale-sources.json)。主办方 [报名名单](https://www.hakone-ekiden.jp/_assets/2026/103yosen_startlist.pdf) 的来源定位为第 1 页、编号学校框内行号，采集日期为 2026-12-07。它支持当期报名身份与学校归属。报名序号和 DNS 均留在身份来源层，未据此创建比赛结果或推定当前所属。

排除 64 行，其中 32 行是工作人员或角色未确认，29 行缺少法政大学队员男子范围的确认，3 行有同名不同校的既有候选。另隔离 4 项字段冲突。11 次详情页访问失败未取消有独立名册依据的注册。PDF 行编号和法政名册的假名拆分有专门的解析回归测试。

两组单独重跑、合并重跑均无数据写入计划。使用实际回滚收据在隔离目录核验前后 SHA-256。还原顺序是筑波资料补充、第二组、第一组，同步撤回派生的来源配置和证据文件即可回到基线。

## 历史匹配器诊断

原测试使用当前正式身份库重算 578 条 Phase 5.6 候选，再要求 111 条可导入并逐条等于历史决策。未加时间约束的旧入口在干净 main 得到 199 条，在扩大后的旧入口得到 286 条。该结果来自测试预演，正式成绩库未变化。固定测试使用 PR #29 合并时的候选身份、学校别名、原始身份及完赛字段、原输出摘要和全部 111 个入库 ID，保持 578 条的原校验。独立测试使用当前正式身份库检查时间边界，另验证同名跨校、同校多候选、字形异常和 DNS、DNF、DQ。

旧入口把名册证据转换为空日期，因此晚采集名册也能触发早期成绩自动匹配。当前历史入口要求名册观测日期不晚于比赛日，并保留旧决策中已有的明确反证。较早已核实的比赛所属证据仍参与判断。若后续能核实该名册的更早生效时间，应先补齐有来源的同期证据。注册入口的稳定 ID 复用规则保持原语义。历史重匹配输出带独立规则版本。

## Python 失败分类

原生 Windows 可用 `python -m unittest discover -s tests -p "*test.py" -v` 复现。下表中 Windows 平台问题在 main 和当前分支均复现，旧历史断言仅在修复前复现。部署和 COS 测试使用离线或模拟输入。这些平台差异不影响身份数据及 Phase 5.8A 匹配，Linux CI 仍须通过其真实作业。

| 文件或用例 | 预期 | Windows 实际结果与根因 |
|---|---|---|
| `deployment_test.py`、`docker_archive_test.py`、`transfer_diagnostics_test.py` | 成功载入 POSIX 锁及部署协议 | `ModuleNotFoundError: fcntl`，原生 Windows 缺少 POSIX 模块。 |
| `source_deployment_test.py`、`source_download_test.py`、`source_resource_docker_test.py` | 成功载入资源限制及下载辅助模块 | `ModuleNotFoundError: resource`，原生 Windows 缺少 POSIX 资源接口。 |
| `bootstrap_docs_test.py::test_all_documented_python_and_bash_snippets_compile` | Bash 语法检查返回 0 | 返回 2，原生 Python 文本管道把 LF 转为 CRLF 后交给 WSL Bash。相同脚本以 LF 字节发送通过；WSL 的 UTF-16LE 启动提示也触发原生 UTF-8 捕获错误。 |
| `bootstrap_docs_test.py::test_backup_and_recovery_work_when_helpers_never_existed` | Bash 在临时根目录备份、恢复并返回 0 | 返回 1，独立复现确认 Windows 临时路径的反斜线被 Bash 处理，`mktemp` 无法创建目录。 |
| `bootstrap_docs_test.py::test_standalone_api_gate_main_ci_jobs_signature_and_credential_scope[ok]` | POSIX 权限位 `0600` | Windows 返回 `0666`，该环境的 `stat/chmod` 语义不同。 |
| `cos_benchmark_test.py` | 加载仓库锁定的 COS SDK | 初始环境缺 `qcloud_cos`。补装后单独测试确认 Windows 缺 `signal.SIGALRM` 和 `setitimer`，上传路径在请求前失败。 |
| `cos_benchmark_test.py::test_request_deadline_is_bounded_and_restores_previous_handler` | 启用并恢复进程定时信号 | `AttributeError: SIGALRM`。 |
| `cos_benchmark_test.py::test_exact_random_10mib_one_private_put_and_precise_metrics` | 单次模拟上传成功 | 返回 `failure`，调用请求前的 POSIX 定时信号失败。 |
| `cos_benchmark_test.py::test_main_saves_only_safe_metrics_and_returns_nonzero_for_failure` 与 `test_permission_error_does_not_retry_or_print_sdk_response[401,403]` | `PERMISSION_ERROR` | 返回 `INTERNAL_ERROR`。 |
| `cos_benchmark_test.py::test_redirect_cannot_be_mistaken_for_success` 与 `test_server_5xx_is_single_attempt` | `ENDPOINT_REDIRECT` / `COS_SERVICE_ERROR` | 均返回 `INTERNAL_ERROR`。 |
| `cos_benchmark_test.py::test_wrapped_typed_network_failures_and_total_deadline` | `CONNECT_TIMEOUT`、`READ_TIMEOUT`、`NETWORK_ERROR`、`TLS_ERROR` 或 `TOTAL_TIMEOUT` | 五个子用例均在模拟请求前返回 `INTERNAL_ERROR`。 |
| `roster_pipeline_test.py::test_all_578_rematched_and_nonfinish_excluded` | 固定样本 578 条、111 条可导入，原决策逐条一致 | 源库增长导致历史断言漂移。固定样本和独立当前库测试均通过。 |

## Phase 5.8A 准备

- 正式普通成绩库为 [results.json](../data/performances/results.json)。140 条成绩均有唯一的原始候选 ID。本阶段未执行新历史批配或导入。
- 原 Phase 5.6 的大学子集有 578 条。历史归档记录为 137 条自动关联、440 条未匹配以及渡邊 晄月的一条字形异常 `candidate-28c9d73eb4c0f2f437d23718`。441 个待处理候选均未进入 140 条正式成绩。440 条中原状态为完赛 372、DNS 57、DNF 10、DQ 1。137 条关联记录中 111 条已导入，另外 26 条是 DNS 24、DNF 1、DQ 1。440 条仍是原大学任务的待处理集合。原 Phase 5.4 的其余 662 条未匹配记录和早期单独隔离异常另行跟踪。
- 原输入及阶段清单保存在本地审计根目录的 `phase5-3-1/PHASE5-3-1-REMATCHED-RESULTS.json`、`phase5-4/PHASE5-4-UNMATCHED-CLASSIFICATION.csv`、`phase5-6/university-rematched.json` 和 `phase5-6/REMAINING-UNIVERSITY-RESULTS.csv`。前者对应 1,290 条和 5 个原始结果 JSON。未匹配清单摘要及哈希已保存至本轮本地证据 `PR-ACCEPTANCE-INVENTORY.json`。
- 已有可复核结果文件而未进入该五个 JSON 的候选资产包括早稻田第 5 回 `collector-v2/output/waseda5/results.pdf`、平成国际第 134 回 `collector-v2/output/hiu134/results.pdf`、东海第 251 回 `collector-v2/output/tokai251/results.pdf`。东海文件仍需核实计时口径。第 160 回日体大 PDF 不含目标赛项。另有上尾半马、MARCH、国士馆与日体大第 334 回的待核人工 PDF 线索。详见本地审计根目录 `phase5/2026-10-RACE-COLLECTION-STATUS.md`、`phase5/2026-11-RACE-COLLECTION-STATUS.md` 及 `phase5/source-file-manifest.json`。资产范围、官方依据与格式验收继续独立于选手匹配。
- [匹配入口](../scripts/roster_rematch.py) 使用 [身份规则](../scripts/identity_matching.py)。`AUTO_MATCHED` 为日期合格的精确姓名和唯一同校候选。`UNMATCHED`、`SCHOOL_MISSING_OR_UNRESOLVED`、`NAME_MATCH_SCHOOL_DIFFERENT`、`POSSIBLE_DUPLICATE_ID`、`UNCONFIRMED_NAME_VARIANT`、`IDENTITY_CONFLICT` 均保留待核或隔离。正式导入 [入口](../scripts/performance_import.py) 还识别存量 `HUMAN_APPROVED`，校验比赛规格、原始哈希和 JSON 定位，拒绝非有效完赛。用来源 ID 与原始记录位置生成的稳定成绩 ID，以及选手、赛事、日期、项目、组别、轮次组合共同去重。相同键内容冲突时停止，重复批次以清单哈希校验。
