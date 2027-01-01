// Retrieval only. Keep the printed spelling and the reviewed IDs for each hit.
// Groups cover forms used in athlete and school names. The first character
// is an internal key, never a display label. Keep 齊/齋 and 佑/祐 distinct.
const groups = `
万萬 与與 专專専 业業 东東 丝絲糸 两兩両 丰豐豊 为為爲 丽麗 举舉挙 义義 乐樂楽 乔喬 乘乗 习習
乡鄉鄕郷 云雲 亘亙 亚亞亜 产產産 亩畝 亲親 亿億 从從従 仓倉 仪儀 价價価 优優 会會 伟偉 传傳伝
伦倫 体體 余餘 佛仏 俣俁 值値 假仮 儿兒児 兰蘭 关關関 兴興 养養 内內 冈岡 军軍 农農
冢塚 冰氷 冲沖 准準 凉涼 凑湊 凛凜 几幾 凤鳳 凯凱 刘劉 则則 刚剛 创創 别別 剑劍剣
务務 励勵 劲勁 势勢 勋勳勲 医醫 华華 协協 卫衛 卷巻 厨廚 县縣県 双雙 发發発髮髪 台臺 叶葉
号號 吉𠮷 后後 吕呂 吞呑 启啟啓 咏詠 响響 团團団 园園 国國圀 图圖図 圆圓円 圣聖 场場塲 坚堅
垒壘塁 增増 壮壯 声聲 壹壱 备備 头頭 奖獎奨 奥奧 妇婦 姬姫 孙孫 学學 宁寧 宝寶 实實実
宪憲 宫宮 宽寬寛 富冨 对對対 寻尋 导導 寿壽夀 将將 尔爾 尧堯尭 岁歲歳 岚嵐 岛島嶋嶌 岩巖巌 岭嶺
岳嶽 峡峽 峰峯 崎﨑嵜 帅帥 师師 带帶帯 干幹 并並 广廣広 庄莊荘 庆慶 库庫 应應応 开開 张張
弥彌 弹彈弾 强強 归歸帰 当當 录錄録 彦彥 彻徹 径徑 徕徠 德徳 忧憂 怀懷懐 怜憐 总總総 恋戀
悦悅 悬懸 惠恵 愿願 户戶戸 托託 执執 扩擴拡 护護 报報 拔抜 择擇択 挂掛 挥揮 搅攪撹 摄攝摂
摇搖揺 收収 数數 斋齋斎 无無 时時 旷曠昿 昼晝 显顯顕 晋晉 晒曬 晓曉暁 晖暉 曾曽 术術 朴樸
机機 杂雜雑 权權権 条條 来來 杨楊 杰傑 枪槍鎗 枫楓 柜櫃 柳栁 栈棧桟 栉櫛 栋棟 栌櫨枦 栏欄
树樹 栖棲 桑桒 桥橋𣘺 桦樺 桧檜 梦夢 棱稜 楼樓 槙槇 横橫 樱櫻桜 欢歡歓 欧歐 步歩 每毎
气氣気 汉漢 汤湯 沟溝 泷瀧滝 泻潟 泼潑溌 泽澤沢 洁潔 洼窪 浅淺 济濟済 浓濃 涉渉 涌湧 涟漣
润潤 涧澗 涩澀澁渋 清淸 渊淵渕 温溫 游遊 湾灣 溃潰 溪渓 满滿満 滨濱濵浜 濑瀨瀬 灯燈 灿燦 炉爐
炜煒 炼煉鍊錬 烨燁 热熱 熙熈煕 爱愛 独獨 狭狹 狮獅 猪豬 环環 现現 电電 畅暢 疗療 皋皐
盐鹽塩 监監 盖蓋 真眞 矶磯 矿礦鉱 研硏 礼禮 祢禰 祯禎 禀稟 禄祿 禅禪 秃禿 种種 积積
税稅 稳穩穏 稻稲 穗穂 穰穣 竖豎竪 笃篤 笼籠篭 筑築 筱篠 简簡 类類 粝糲 粹粋 红紅 纤纖繊
纪紀 纬緯 纯純 纱紗 纲綱 纳納 纶綸 纹紋 纺紡 绀紺 练練 组組 绅紳 细細 织織 绊絆
经經経 结結 绘繪絵 绚絢 统統 继繼継 绪緒 绫綾 续續続 绮綺 绳繩縄 维維 绵綿 绿綠緑 缀綴 缘緣縁
缨纓 网網 罗羅 联聯 聪聰聡 胁脅脇 胜勝 脚腳 腾騰 舆輿 舍舎 船舩 艺藝芸蕓 节節 芦蘆 苍蒼
范範 茑蔦 荐薦 荣榮栄 荫蔭 药藥薬 莲蓮 莳蒔 营營営 萨薩 蓑簑 蓝藍 薮藪籔 薰薫 藏蔵 虾蝦
见見 观觀観 规規 视視 觉覺覚 誉譽 计計 让讓譲 训訓 记記 讲講 许許 设設 访訪 诏詔 诗詩
诘詰 诚誠 诠詮 诧詫 语語 请請 诸諸 诹諏 谅諒 谆諄 谏諫 谕諭 谢謝 谣謠謡 谦謙 贝貝
贞貞 贡貢 财財 贤賢 贯貫 贰貳弐 贵貴 贺賀 资資 赏賞 赖賴頼 赞贊讚讃 赵趙 轨軌 转轉転 轮輪
轰轟 载載 辅輔 辉輝 边邊邉辺 辽遼 达達 运運 进進 远遠 连連 选選 遥遙 邻鄰隣 郎郞 郑鄭
释釋釈 针針 钉釘 钏釧 钓釣 钟鐘鍾 钦欽 钱錢銭 钵缽鉢 铁鐵鉄 铃鈴 铜銅 铠鎧 铭銘 银銀 铺鋪
锅鍋 锐銳鋭 锡錫 锦錦 键鍵 锷鍔 锹鍬 镇鎮 镰鐮鎌 长長 门門 闭閉 闲閑 间間 闻聞 阳陽
阴陰 阵陣 阶階 际際 陆陸 陈陳 难難 霸覇 青靑 静靜 韧韌靱靭 韩韓 顺順 须須 颂頌 领領
额額 风風 飒颯 飞飛 飨饗 饭飯 饲飼 饼餅 馆館舘 驒騨 马馬 驰馳 驱驅駆駈 驹駒 驾駕 驿驛駅
骁驍 骏駿 骑騎 高髙 鱼魚 鲇鮎 鲛鮫 鲤鯉 鳄鱷鰐 鸟鳥 鸡雞鷄鶏 鸣鳴 鸥鷗鴎 鸨鴇 鸭鴨 鸿鴻
鹈鵜 鹤鶴靏 鹫鷲 鹭鷺 鹰鷹 麦麥 黄黃 黑黒 鼠鼡 齐齊斉 齿齒歯 龙龍竜 龟龜亀
`;

const variants = new Map<string, string>();
for (const group of groups.trim().split(/\s+/)) {
  const [key, ...forms] = group;
  for (const form of forms) variants.set(form, key);
}

export function nameSearchKey(value: string): string {
  const text = value.normalize("NFKC").replace(/\s/g, "").toLocaleLowerCase("ja").normalize("NFC");
  let key = "";
  for (const char of text) {
    // Match existing readings across hiragana, katakana and half-width input.
    key += char >= "ぁ" && char <= "ゖ"
      ? String.fromCharCode(char.charCodeAt(0) + 0x60)
      : variants.get(char) ?? char;
  }
  // Japanese 学連 and Chinese 学联 refer to the same federation in these
  // team names. Keep 連 and 聯 distinct in personal names.
  return key.replaceAll("学联选拔", "学连选拔");
}

export function schoolSearchKey(value: string): string {
  return nameSearchKey(value).replace(/大学$/, "大");
}
