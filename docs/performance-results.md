# 普通赛事历史成绩

新批次使用 [R19 普通成绩规则](university-results-triage.md) 和 `university-results-v3`。历史批次仍按各自版本重放。新建资料卡只记录官方姓名和来源，比赛日学校保存在成绩上。身份补证不能充当正式完赛记录。

独立 schemaVersion 1 存储 `data/performances/results.json`；不加入驿传 Database.results，不更新档案 PB。`lib/performance-results.ts` 提供按稳定ID读取的接口，选手页面独立展示普通比赛与数据库已知最佳成绩，驿传履历仍使用原模型。null indoor 表示行级尚未核实；可通过有官方来源的赛事级 meet-specifications.json 提供共同规格。正式普通成绩保存比赛、日期、项目、距离、组别、轮次、原始精度、当时所属与逐条来源hash/pointer、身份规则及原审批。

选手页「PB / 更快完赛」对照同一选手、同一项目的已发布 PB 与合格的正式完赛。若完赛用时更短，优先显示该成绩，并保留原 PB 的类别和用时。展开后可分别查看两者的日期、赛事、来源和定位。对照不推断 PB 的取得日期或先后顺序，不改写官方声明、已核实 PB 或新增成绩复核规则。

通用场地 PB（未指定室内或室外）可对照室外和场地未标的完赛，取用时更短者，同成绩优先显示有场地依据的记录。场地未标的成绩始终标明「场地未标」。明确室内或室外的 PB 只对照同一场地类别，公路成绩只对照同一公路项目。本站最佳、赛季最佳和历年最佳仍按场地类别分别统计。从 PB 资料补入的赛果不参与更快完赛对照。

新批次统一按下方原件清单预演。旧 JSON 仅允许原批次重放。不自动写入选手、大学或 PB。

同源ID或选手/赛事/日期/项目/组别/轮次重复时，相同记录跳过，不同内容报错。不同来源同一次表现也拒绝自动覆盖，需另行合并来源证据。批次与结果在同一JSON内原子替换；先保存完整前镜像及后hash。串行执行，暂不支持并发写入。

回滚预览：`python scripts/performance_import.py --rollback --backup <receipt.json>`；加 `--write` 执行。目标路径和后hash必须相符，否则拒绝，以免删除后续批次。备份不可覆盖；重复导入不写新备份。

测试：`python -m unittest discover -s tests -p performance_import_test.py -v`；`npm test`包含读取接口测试。测试导入器真实来源使用本机审计快照；其他环境需提供原快照后运行，不跳过来源检查。普通成绩审计采用data/research/batches中的Markdown日志，旧研究JSON的race-result仅接受驿传edition，不能伪造届次或改作PB。

## 检索与日期

先按[固定顺序](university-results-triage.md)生成校队与主办方的官方 X 检索清单。CSV 必含记录键、赛事、日期、项目，可带所属、分组和原因。用举办地比赛日或赛期起日作为搜索线索，不要求具体几点。日期线索不明时先查官方赛程，不能用发帖日代填。清单只提供待执行的查询，不抓取或自动批准。

```sh
python -B scripts/performance_search.py --input <held.csv> --output <private-new.json>
```

核实账号后可加 `--account <账号>`。多场输入为该账号覆盖的每场重复传 `--account-meet "<准确赛事名>"`，其他赛事单独核实。按清单记录真实搜索和更正情况。官网登录受限时不绕过限制。

## X 原帖成绩单

原帖链接到主办方成绩 PDF、HTML 或官方计时结果时，使用最终原件网址和相应解析器，私下留存原帖溯源。原帖直接发布图片时，按图和项目核准。主办方分组图或大学官方本队成绩图可单独采用。无需取得整场全榜或重复发布。转发和未确认的快报不自动取得资格。

1. 保留原图 JPEG 或 PNG 和同目录的 `<原文件名>.rows.json`。转录为数组，每行含从 1 起算的原图物理行号 `row`、确认为正式完赛的 `status="FINISHED"`、`name`、`team`、`time`，按有无写入 `heat`、`rank`、`rank_scope`。不得把表内相邻时间、PB 或报名时间抄入完赛栏。原图不清或仅 OCR 未核对时保留。
2. 私有目录清单沿用下文格式，改用 `kind="x-image"`、`layout="x-photo-1"`（图序 1 至 4）、`pages=[]`、指向原图的 `path`、该图摘要、原帖永久地址 `https://x.com/<账号>/status/<数字ID>`。同图多项分别保存相应项目的转录及定位。
3. 经独立核对账号归属、原图、日期、正式状态及转录后，按分区在 [official_x.json](../scripts/official_x.json) 登记一项。字段为 `entry`（去掉本机 path 的上述清单项）、`account_source`（能证明官号的主办或校方 HTTPS 页）、`publisher`（organizer 或 team）、`school`（主办方填 null，校队填转录中的本校原名）、`rows_sha256`（转录文件原始字节摘要）。不将图片或转录本身提交到仓库。未核准时登记表保持为空。
4. 提取和导入均重验图、转录、网址、日期、项目及行定位。程序不判读图片，也不自动核验账号归属，独立审阅者须确认图文一致。正文或其他未支持格式先作线索，不能改标为通用网页绕过核准。

## PDF 和 HTML 成绩原件

在私有目录保留原始字节与一份经复核的 UTF-8 来源清单。安装依赖时使用 `scripts/requirements-performance-documents.txt`。历史 JSON 重放不需要这些依赖。新路径只读本地原件，不下载、不注册选手、不修改身份规则或 PB。

清单以唯一来源号为键。例如下面的摘要位置应换成归档时已经记录的原件 SHA-256。清单本身的 SHA-256 也须从独立复核的版本取得。不要在失败后自动重算并接受摘要。

```json
{
  "meet-a-5000": {
    "kind": "html", "layout": "jaic", "pages": [],
    "event": "5000m", "meet_id": "meet-a", "meet_name": "Example Meet",
    "date": "2026-08-15", "path": "original/result.html",
    "url": "https://example.org/result.html", "sha256": "<64 lowercase hex digits>"
  }
}
```

- [R12 校方本队成绩](university-results-triage.md)通过 `scripts/official_teams.json` 固定公开出处、原件摘要和项目分区。仅本校成员的正式成绩可以替代全场总榜。来源目录另存本地路径，导入时由 `Catalogue` 对照归档字节和原始位置重提。校方未公布或存在歧义的名次和组次留空，须确认身份、正式用时和去重均不受影响。对照二次表的逐行核查和身份反证仍在批次预审中执行。
- 清单确认主办方或校方、公开来源（默认 HTTPS）、比赛日期、同场统一赛事 ID、项目、页码和版式。只接受可信本地文件，不接收网络路径。链接仅作出处引用，程序不验证网站当前内容。多日赛事若仅确认赛期，清单以 `date` 和 `date_end` 绑定起止日期。原始记录保留 `race_date_end`，公开记录用 `dateEnd` 展示区间。单日不填结束日期。仅有 HTTP 时按[固定流程](university-results-triage.md)分别验证 R11 官方 PDF 分区和主办方确报 HTML。网页必须逐条登记到 `reviewed-http-html.json`，保留原始网址、两次下载摘要、定位和核准范围。其余 HTTP 或来源存疑的材料暂挂。
- 项目支持 `5000m`、`10000m`、`half-marathon`、`marathon`。HTML 的 `pages` 为空，支持 jaic、jaic-region-first、athleteranking、runnet。PDF 限文本层，一基页码升序且不重复。场地 `track-pdf` 与公路 `road-pdf` 的版式见对应模块和测试，用已复核的页面选择版式，不尝试按最快时间猜测。未经核准的图片、未知版式、缺校名、非完赛、OP/OPN、参考或非公认标记、净计时与分段不能直接入库。
- 以 PDF 页、行和同排列位置（场地版式按非空行，公路按保留空行的物理行），或 HTML 表、行号定位。成绩来源记录只保留逻辑文件名、原件摘要、公开网址与定位。保留私有清单、定位映射和预览回执以便恢复。不得把候选清单或备份加入 Git。

在仓库根目录进行只读提取和预演。所有参数均为占位示例。

```sh
python -B scripts/performance_documents.py --catalog <catalog.json> --catalog-sha256 <catalog-hash> --output <new-private-candidates.json>
python -B scripts/performance_import.py --input <reviewed-batch.json> --batch <unique-id> --backup <new-private-receipt.json> --catalog <catalog.json> --catalog-sha256 <catalog-hash>
```

提取结果只有 `record_id` 和 `source_record`，需按大学范围分流。用 `load_document_registry` 读取登记和历史，以本批原件行初始化 `OrdinaryIdentities`，整批筛查并核对反证和同日重复。对通过的行保留 `decision` 原字段及 `source_record`，输出 `rule_version` 为 `university-results-v3` 的 `records` 批次。旧版匹配器不得用于新批次。

默认只预演。获准写入时还需 `--write` 及 `--input-sha256` 绑定复核过的输入摘要，不能只凭预演成功批准。原件、日期、位置、名次、完赛用时、身份与依据不符时拒绝。依[普通成绩流程](university-results-triage.md)对同一次完赛优先选主办方定稿。同校同场不同明确组次、不同计时的正式完赛可并存。明确多次出走但无组号时，仅准入 `reviewed-attempts.json` 核对过的原件段落及出走序号。组次仍为空。不能区分的同日冲突仍暂挂。依旧使用原有备份和回滚流程，串行执行。

运行合成回归可用 `python -B -m unittest discover -s tests -p performance_documents_test.py`，另以 performance_html_test.py、performance_track_test.py 和 performance_road_test.py 逐一执行。真实批次需单独复核未命中、比赛范围、留存的官方来源与旧定位差异，合成回归不替代原件复核。
