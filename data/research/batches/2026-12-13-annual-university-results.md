# 2026 男子场地普通成绩分批核验

2026-12-13 整理，采集范围截至 12 月 12 日。按[大学成绩规则](../../../docs/university-results-triage.md)执行官方批量路径。以原有 521 条正式普通成绩及[日体大首批 61 条记录](2026-12-11-nssu-328-332.md)为输入。没有调整历史 ID、过往审批、驿传分段、名册观察或 Verified PB。

## 来源及处理

在本地已采集材料中按赛事名、比赛日、男子 5000 米或 10000 米定位主办方原件。按项目与两种排序反查原行，复算 SHA-256、分组、状态、名次、百分秒及姓名所属。每条新增成绩附原件 URL、摘要与 JSON 指针。仅摘取核验所需事实和定位，未将原件整表、凭据或个人研究资料写入仓库。未推定公开资料获再发布许可。

- 日本体育大学的[第 327 回](https://nittai-honbu.pecori.jp/nittai-result/0411%20327L/shtml/result/track/20260411_2-5-6-0-4-3-3-0-5_ResultTrackA.json)、[第 328 回](https://nittai-honbu.pecori.jp/nittai-result/328042526/shtml/TimeTable.html)、[第 330 回](https://nittai-honbu.pecori.jp/nittai-result/2026061314/shtml/result/track/20260613_2-7-6-0-1-3-3-0-5_ResultTrackA.json)、[第 331 回](https://nittai-honbu.pecori.jp/nittai-result/331ld/shtml/result/track/20260628_3-6-6-0-11-3-3-0-5_ResultTrackA.json)与[第 332 回](https://nittai-honbu.pecori.jp/nittai-result/2026092627/shtml/TimeTable.html)按场次分组，普通和 NCG 区分。328、332 沿用前批赛事标识和原文。
- 西日本医科学生赛按计时站[万米](https://toyama-park.or.jp/Portal%20site/2026/2026_nishiitai/shtml/result/track/20260815_129-66982-6-0-1-3-3-0-5_ResultTrackA.json)和[5000 米](https://toyama-park.or.jp/Portal%20site/2026/2026_nishiitai/shtml/result/track/20260816_129-66980-7-0-3-3-3-0-5_ResultTrackA.json)分别登记。年级不解析成生日。
- 原始排名只对应原组。未核实赛场规格的室内属性为 null。数据库内已有成绩与新增成绩通过来源指针、稳定 ID 及比赛自然键检查重复。

| 批次 | 新增 | 输入清单 SHA-256 |
|---|---:|---|
| nssu-328-332-annual-20261213 | 707 | 6ac30b230de8bf5aaaf9de9e3260d46273226f3caad73a7841f26d3a96b4b555 |
| nssu-327-330-331-annual-20261213 | 681 | dbe95ade7f3fea78f60455e946009915a79ab5908acc8911d5b203efec2a4aa3 |
| regional-track-annual-20261213 | 9 | 1dd4154bacd62bebb53465d2fec9cb2250fad9675f6f054b3b27fbf5b6895af4 |

上表是存档输入文件的原始字节摘要。导入程序在成绩库中另记规范化清单摘要。新增 5000 米 1,102 条、10000 米 295 条，涉及 999 人。本地普通成绩合计 1,979 条。

## 身份与保留范围

以现有登记、同校姓名及已知不同人决定为基础，逐行核对比赛日所属，核查已有读音和年份注记反证。不用后来的名册倒推参赛学校。75 条有本场以前或同日独立同校证据，611 条唯一登记姓名和读音吻合，275 条唯一登记姓名同校，4 条按既有同名分校决定定位，4 条按同校字形变体及选择符归一。其余 428 条涉及 309 名新登记选手。采用官方原行建立最小资料卡，生日留空。新增 13 个有全称依据的大学条目，大学登记与成绩写入独立判定。防衛大学、防衛大学校按原件同校同名对照归并到防衛大学校，保留原始写法。

日体大 328、332 回剩余 748 条中，新增 475 和 232 条，另 41 条保留。全年 1,532 条原生计时 JSON 候选中，83 条有身份或计时风险，51 条缺明确新校全称，1 条未提供导入器要求的原始成绩字段。小島光稀、木村駿太涉及既有身份跨校风险，本批不新增关联。其余网页、PDF、队报和待溯源材料保留在库外，没有生成替代原件或绕过原始行校验。

research:complete: NOT APPLICABLE
