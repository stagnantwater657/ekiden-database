# 同校近名逐行复核与追加

批次 `ordinary-near-rescan-20261217`，2026-12-17。复核前次[跨年普通成绩批次](2026-12-17-ordinary-rescan.md)的 236 条同校近名。使用 R19 及现有文档导入程序，保持前次批次与所有已入库事实原样。

## 身份与原件

- 复用冻结的 80 份主办方、计时或学校原件的 93 个分区，用原件摘要和页、栏、行或表格指针重提正式完赛。原始姓名、当场所属、组次、名次和用时均保留。此前各来源的 X 和更正检索限制仍适用，本批未重做全年检索。
- 校内已有裁决只复用已确认的选手和大学组合，仍为当前每一行建立[独立映射](../../../scripts/ordinary-evidence.json)。按学校、年级、读音与同次完赛核对异写，明确不同人的同校近名分立建卡。4 条简称只绑定[原表行](../../../scripts/identity-school-aliases.json)。没有新增全局替换、合并旧 ID 或修改校方档案。
- 比对[中央学院大学赛季成绩](https://www.cgu.ac.jp/club/sports/ekiden/result/result2024.html)、[平成国际大学赛季成绩](https://sites.google.com/hiu.ac.jp/rikujo/ホーム/result/2024r6)、[武藏野学院赛后报告](https://sites.google.com/view/musariku2024/競技会結果)及[日本学生半马报名表](https://iuau.jp/ev2023/27mhalf/27mhalf_entry_number.pdf)。报名资料只核对姓名和参赛编号。对[明治大学](https://meiji-kyoso.com/grades/2025/)、[立教大学](https://www.rikkyo-ekiden.jp/2024-11-17-第37回2024上尾シティハーフマラソン/)比对同场排名与时间。[桜美林大学队报](https://www.obirin.ac.jp/sports/ekiden/schedule/y_2025/t87r1f000003j8ud.html)的 68 分 59 秒对应原榜净计时，比赛用时取枪声 1:09:04。网页旁证未全部存档。
- 同校归属还参考了[京都产业大学部员名册](https://www.cc.kyoto-su.ac.jp/circle/trackandfield/long.html)和[第 6 回](https://trackfield.kkse.jp/app/uploads/2024/11/c14e479beac5b5dbad6571311f4a6e55.pdf#page=17)、[第 7 回](https://trackfield.kkse.jp/app/uploads/2025/01/dbe0b050999a3b52d778533ae5ced9f7.pdf#page=13)校内赛。注册号按赛季交叉比对，不能单独用于跨场合并。对长音和罗马字异写只作逐行判断。
- 原先有明确结论的 129 条，加上核实读音、学年或校队成绩后确认的 69 条。76 条关联既有卡，122 条落到 26 张新卡。38 条未形成唯一证据或有冲突，保留在本地待核。原有其他 267 条待核不在此次范围。只涉及普通完赛及基础身份，未将成绩升级为 Verified PB。

| 比赛年份 | 5000 米 | 10000 米 | 半马 | 全马 | 新增 |
|---|---:|---:|---:|---:|---:|
| 2024 | 101 | 46 | 38 | 1 | 186 |
| 2025 | 0 | 0 | 1 | 0 | 1 |
| 2026 | 7 | 2 | 2 | 0 | 11 |

原正式库 37,540 条，追加 198 条后 37,738 条。未决名单、原件、清单和回退副本在仓库外保存。

- 逐行输入 SHA-256 `4a5e1f649f37b30a202bcd7e1e48babd693732ccb57dcdfe7b78b8eb6ca876e4`
- 原件目录 SHA-256 `c41e1d1c009d370900241bf9df830aafc8ac9e8defe7ad1067e6244ada064d0d`
