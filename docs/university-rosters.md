# 官方大学长距离名册管线

只主动注册有大学官方长距离/駅伝队员证据的日本大学选手。无三大驿传出场、生日、高中、PB或完整介绍也可注册。姓名标准化与大学唯一匹配直接复用；无匹配生成 UUID；同校多ID、明确反证隔离。现存ID不改名、不迁移、不合并。名册无日期时保留未知，不伪造入学时间。

按顺序串行执行（先预览，确认输出符合当前已授权范围后加 `--write`；无需逐人审批）：

```powershell
python scripts/roster_collect.py --config data/rosters/sources.json --snapshots <snapshot-directory> --output <members.json>
python scripts/roster_registration.py --members <members.json> --decisions <decisions.json> --backup <new-registry-receipt.json>
python scripts/roster_registration.py --members <members.json> --decisions <decisions.json> --backup <new-registry-receipt.json> --write
python scripts/roster_rematch.py --previous <phase531-results.json> --classification <phase54-classification.csv> --output <rematched.json> --manifest <ready.json>
python scripts/performance_import.py --input <ready.json> --batch <unique-batch-name> --backup <new-import-receipt.json>
python scripts/performance_import.py --input <ready.json> --batch <unique-batch-name> --backup <new-import-receipt.json> --write
node --experimental-strip-types scripts/performance-report.ts <best-performance-report.json>
```

采集默认复用有SHA256的快照；`--collect`可采集配置支持的HTML来源。遇403、登录或挑战不绕过，文本适配器使用已存的官方公开页面工具提取文本。页面变更须新快照、新指纹；不能覆盖原件。提取范围与页面位置写入观察值。来源配置和结构化事实纳入仓库，原始HTML/PDF留在审计目录。

正式补充注册表 `data/registry/university-rosters.json` 与旧 `entities.json` 合成读取。注册追加实体、最小档案和带来源的可选观察值；已有档案/PB不覆盖。身份处理、成绩有效性/导入、最佳成绩计算各自独立。未知室内外规格与已知室内/室外分组独立；官方PB标记只形成候选。

每次变更在原子替换前保存前镜像及后SHA256。重复注册/导入不写新备份，不增加ID或关联。不支持并发写入。回滚必须逆序，先成绩再名册；以下均默认预览，`--write`才执行：

```powershell
python scripts/performance_import.py --rollback --backup <import-receipt.json>
python scripts/roster_registration.py --rollback --backup <registry-receipt.json>
```

目标路径或后SHA256漂移拒绝回滚；仍有成绩引用的新身份也拒绝回滚。历史正式ID与旧PB从不属于该回滚范围。本轮未对真实数据执行回滚，回滚功能在临时工作目录验证。上线前仍需正常代码评审；本轮无Git提交、推送或部署。

测试：`python -m unittest discover -s tests -p "roster*_test.py" -v`。真实管线测试依赖审计原件，缺失时失败，不跳过证据核验。运行完整项目测试、类型检查、Lint、Build、数据与研究验证、E2E见阶段测试报告。
