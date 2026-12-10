# 普通赛事历史成绩

独立 schemaVersion 1 存储 `data/performances/results.json`；不加入驿传 Database.results，不更新档案 PB。`lib/performance-results.ts` 提供按稳定ID读取的接口，选手页面独立展示普通比赛与数据库已知最佳成绩，驿传履历仍使用原模型。null indoor 表示行级尚未核实；可通过有官方来源的赛事级 meet-specifications.json 提供共同规格。正式普通成绩保存比赛、日期、项目、距离、组别、轮次、原始精度、当时所属与逐条来源hash/pointer、身份规则及原审批。

预览：`python scripts/performance_import.py --input <manifest.json> --batch <unique-batch-id> --backup <new-receipt.json>`；加 `--write` 才写入。清单为 Phase5.3.1 格式，明确身份与有效FINISHED成绩独立校验。导入前验证原始快照，仓库不复制原始文件。只复用现有选手/大学ID，不执行身份搜索或PB计算。

同源ID或选手/赛事/日期/项目/组别/轮次重复时，相同记录跳过，不同内容报错。不同来源同一次表现也拒绝自动覆盖，需另行合并来源证据。批次与结果在同一JSON内原子替换；先保存完整前镜像及后hash。串行执行，暂不支持并发写入。

回滚预览：`python scripts/performance_import.py --rollback --backup <receipt.json>`；加 `--write` 执行。目标路径和后hash必须相符，否则拒绝，以免删除后续批次。备份不可覆盖；重复导入不写新备份。

测试：`python -m unittest discover -s tests -p performance_import_test.py -v`；`npm test`包含读取接口测试。测试导入器真实来源使用本机审计快照；其他环境需提供原快照后运行，不跳过来源检查。普通成绩审计采用data/research/batches中的Markdown日志，旧研究JSON的race-result仅接受驿传edition，不能伪造届次或改作PB。

## 大学范围分流

新批次先执行[大学普通成绩固定分流](university-results-triage.md)，随后进入既有导入流程。
