# 2026-12-16 选手重复建卡核对

按官方批量身份路径 A，基于 main `1f8836f`。本批仅调整身份对应关系及检索、匹配视图。原始 ID、成绩、参赛队、日期、学籍、出生资料、PB 与历史审批不动。未采集新完赛，不将缺赛计入成绩。research:complete: NOT APPLICABLE。

## 核对口径

- [核准映射](../../registry/athlete-merges.json)的 reviewedGroups 前 22 项与下面的 A01–22 顺序一致。逐条对照原卡姓名、学校、sourceId、出场和普通成绩。旧拼法仍可搜，只有该校明确核准且唯一的别名可复用于新成绩。学校名册 ID 优先，已有正式资料和 PB 的卡保留。A13 主卡保留报名表登记名，公开展示取学校原字。
- 22 组有 45 张卡。另查 50 组选拔队同名，44 组有当届逐人大学证据，6 组由海外队跨年回归说明核实。木戸颯跨两张清单，按一组计。共 71 组 156 张卡归为 71 张，新增 85 个旧链接跳转。另 19 组异校同名保持分立。只凭近名、同队、大学联队名称或成绩相似不合并。
- 检索以姓名两种写法、校名、赛季、区间及精确成绩反查。校方赛报、主办方逐人报名和实际赛果互证。原件按校方、赛事组织方各自使用条件仅用于核实，保留链接和定位，不公开转载。此前普通成绩源在 [原成绩](../../performances/results.json) 的 source.url、sha256、pointer 中，原名和计时按原始行保留。原校册见 [登记表](../../registry/university-rosters.json)。
- 归属未明的选拔出场不补写 representingUniversityId。历史名册中的选拔身份与真实大学证明分开。既有跨校同名保护继续有效。普通成绩重放截止 r19-20261215 的批次用归并前的身份视图。回退须同时撤回本次视图、匹配规则和映射，出现后续批次时先核对对新主卡的引用。

## 逐组依据

| 组 | 选手或旧写 | 核对位置与结果 |
| --- | --- | --- |
| A01 | ヴィクター キムタイ | [城西大](https://www.josai.ac.jp/tjp/news/%E3%80%90%E7%94%B7%E5%AD%90%E9%A7%85%E4%BC%9D%E9%83%A8%E3%80%91%E7%AC%AC102%E5%9B%9E%E7%AE%B1%E6%A0%B9%E9%A7%85%E4%BC%9D%E3%81%AF%E7%B7%8F%E5%90%887%E4%BD%8D%EF%BC%81%E5%88%9D%E3%81%AE4%E5%B9%B4/)第102回箱根2区全名 1:05:09 对应Ｖ.キムタイ。2023–25赛季三赛事年级衔接。 |
| A02 | スティーブン ムチーニ | [创价大](https://www.soka.ac.jp/news/2026/01/50000201/)与[主办个人页](https://www.hakone-ekiden.jp/record/record06.php?rid=7617)第100–102回2、3、2区，末次第5。 |
| A03 | シャドラック キップケメイ | [102回区间报名](https://www.kgrr.org/files/competition/125/40/102kukanentry.pdf#page=14)与[实际出场](https://www.ntv.co.jp/hakone/backnumber/102/team/nihon.html)同名、同校、三年级二区 1:05:42。 |
| A04 | リチャード エティーリ | 东京国际大[101回](https://www.tiu.ac.jp/sports/news/detail/ekiden_20250103_02.html)及[102回](https://www.tiu.ac.jp/sports/news/detail/ekiden_20260108.html)二区。学部记载有别，未采学部。 |
| A05 | ピーター ワンジル | [大东文化大](https://www.daito.ac.jp/sports/news/details_33796.html)第100回八区三年级 1:09:40 对照[当日换入](https://www.ntv.co.jp/hakone/backnumber/100/team/daito.html)。 |
| A06 | ピーター カマウ | 国士馆大[第100回箱根](https://www.kokushikan.ac.jp/sports/hakone-ekiden/100th/)二区 1:08:22 与[55回全日本](https://www.kokushikan.ac.jp/sports/daigaku-ekiden/)二区 32:47。 |
| A07 | ブライアン キピエゴ | 山梨学院大[第100回](https://www.ygu.ac.jp/news/2832/)和[102回](https://www.ygu.ac.jp/sport/long-ekiden/result/569/)二区、[全日本](https://www.ygu.ac.jp/sport/long-ekiden/result/612/)八区。 |
| A08 | スティーブン レマイヤン | [校方报名](https://sports.surugadai.ac.jp/post/231229)与[第100回换入](https://www.ntv.co.jp/hakone/backnumber/100/team/suruga.html)一区 1:01:34，高中和年级相符。保留英文拼法差别。 |
| A09 | エヴァンス・キプロップ | [旧批次](2026-12-14-bulk-rules.md)中点待核。大东文化大[2024出云](https://www.daito.ac.jp/sports/news/article1301_03296)三区 25:18、[2026全日本](https://www.daito.ac.jp/sports/club/trackfield/article1304_07367)六区 37:51、[校队名册](https://dbu-ekiden.com/members/)三年级英語学科。中点与姓名倒序对应同一人。 |
| A10 | サミュエル ガユ | [103回箱根名单](https://www.hakone-ekiden.jp/_assets/2026/68fa4648555752ea477a8b3387d2a1dd30f01441.pdf#page=14)专修大一年级同一行 28:05.46、1:02:49 横跨两卡。 |
| A11 | ビニアム テスファイ・ゼラツィオン | [预选赛](https://www.kgrr.org/files/competition/147/40/103yose_kozin.PDF#page=1)404号，1:00:59。日体大原行两场末字丢失但全读音一致。缺字仅限原行。 |
| A12 | ブライアン キプトゥー | [岐阜招待名单](https://www.gifu-marathon.jp/manage/wp-content/uploads/2026/04/invited_runners2026_men.pdf#page=1)与[比赛结果](https://www.gifu-marathon.jp/sokuhou/rel00105.html)114号、丽泽大 1:01:35，长短两名互证。 |
| A13 | ダウニング 隆太エイダン | [樱美林大学](https://www.obirin.ac.jp/sports/ekiden/staff/t87r1f000003yaam.html)及[教练说明](https://www.obirin.ac.jp/sports/ekiden/topics/y_2026/t87r1f000005tc5l.html)命中 14:48.49、31:35.40。预选赛365号，保留原报名表无浊点表记。 |
| A14 | 𣘺本 櫂知 | 日本大校册和成绩均读ハシモトカイチ，出云与全日本相互列为候选，保留校方异体字。 |
| A15 | 藤﨑 潤慈 | 创价大校册与日体大原始结果フジサキヒロナリ，缺字行 14:49.06。 |
| A16 | 德山 博貴 | [中央大学](https://chuo-tf.com/member-long/1st-grade/)与德山、徳山两份成绩及「山 博貴」原表トクヤマヒロキ。 |
| A17–18 | 宮 太陽、橋 功平 | 日体大第333回两条 DNS，原行定位、摘要见 dns。ミヤザキタイヨウ与駿河台大姓名及罗马字相符，タカハシコウヘイ与神奈川大同校同读音同年标。 |
| A19 | 谷田 琥太朗 | [校方名册](http://asiauniv-ekiden.com/member/2839/)本次未能在线打开。使用12月7日校方存档第3行第5、9项，14:22.58 和 1:06:01 均与郎卡吻合，[预选赛](https://www.kgrr.org/files/competition/147/40/103yose_kozin.PDF#page=11)426号。 |
| A20 | ルト アロン | [关东学联](https://www.kgrr.org/files/upload/202605/58zennichi_lastentry.pdf#page=5)和[月刊陆上竞技](https://www.rikujyokyogi.co.jp/archives/222756)同校、同年级、生日一致，13:52.88 和 1:01:15 分见两卡。 |
| A21 | 中村 漣 | [上尾](https://ageocity-marathon.com/result/img/2026/1_h_m_daigaku.pdf#page=2)833号第39原字蓮。[箱根名单](https://www.hakone-ekiden.jp/_assets/2026/68fa4648555752ea477a8b3387d2a1dd30f01441.pdf#page=9)同一行 14:28.44、29:49.72 和 1:02:13，[校方](https://www.teikyo-sports.jp/ekiden_member_detail/id%3D3475)取漣。 |
| A22 | 木戸 颯 | 丸龟[2025](https://gold.jaic.org/kagawa/2024/2025marugamehalf/rel001.html)3906号颯及[2026](https://gold.jaic.org/kagawa/2025/2026marugame-half/rel001.html)591号楓均为冈山大 KIDO Hayate。两届出云名单另证原校。 |

## 选拔队

逐人按原始 resultId 查当年、队号、区间、姓名及年级，核对个人所属大学栏。54 个旧 ID 各有 selection 中的出场键、所属大学、URL 与原件 SHA-256，按届次保留原队名。第35届出云以[日本学联会报169号第5页](https://iuau.jp/kaiho/kaiho169.pdf#page=5)逐区对应，北海道首区 M.ディラング 由[当日名单](https://www.joqr.co.jp/qr/article/100897/)补全姓名。该名单把東北六区関尚輝列为東北福祉大，采用会报和[东北学联原名单](https://tgrr.jp/convention/2023/izumo/%E9%81%B8%E8%80%83%E7%B5%90%E6%9E%9C.pdf)一致的東北学院大。第37、38届按文化放送[2025](https://www.joqr.co.jp/qr/article/159782/)和[2026](https://www.joqr.co.jp/news/article/182639/)最终名单逐人核对。近江周的三次出云分别为山形大四年级、M1、M2。佐藤匠的北海道选拔只指向札幌学院大，信州大另留。

全日本第55、57届核对主办方朝日新闻旗下 4years 当日名单（第26、27队各区间）及学联正式出场。第58届核对[文化放送最终区间名单](https://www.joqr.co.jp/news/article/184087/)的逐人学校、年级及[日本学联正式赛果](https://www.iuau.jp/ev2026/58meki/58meki_result.pdf#page=2)，替补不计出场。森下翔太当届属于明治大，保留法政大学同名者。中嶋希两处高中不一致，[校方](https://www.gku.ac.jp/campuslife/club/ekiden.html)与[学联](https://gold.jaic.org/jaic/tgrr/schedule/youkou/2023/09-2gakurensenbatsu/senkokekka.pdf)可确认大学和当届出场，不改高中。

本轮前期曾自动取回两处赛事站点材料，发现项目记录的使用限制后停止使用。上述 37 次出场以独立出版的学联和文化放送资料重新核对，不采用受限页面或其摘要。检索包括「出雲駅伝 中国四国学連選抜 木戸 赤澤 site:ac.jp」和「第58回 全日本大学駅伝 区間エントリー 確定版 2026 小柴裕士郎 南部悠陽 兵藤 文化放送 site:joqr.co.jp」。

海外队按[队方历届出场](https://www.ivyekiden.com/past-results)、[2024介绍](https://www.ivyekiden.com/2024-team)和[2026介绍](https://www.ivyekiden.com/copy-of-2025-team)逐人核对回归经历。guestReturns 绑定 6 人姓名、队伍、14 次出场和区间秒数，仅合并身份，不将毕业学校当参赛大学。
