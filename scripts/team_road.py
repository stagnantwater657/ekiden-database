"""Half-marathon finishes on the reviewed universities' own team pages.

The document catalogue pins the bytes and public metadata. Numbers here
identify physical HTML sections, tables and rows, including skipped entries.
"""
import re
from urllib.parse import urlsplit

from lxml import html

if __package__:
    from .performance_html import _cells, _norm, _rows, _text
else:
    from performance_html import _cells, _norm, _rows, _text


CGU, KANA, RIS, TKU = "中央学院大学", "神奈川大学", "立正大学", "東京経済大学"
HOSTS = {CGU: "www.cgu.ac.jp", KANA: "ekiden.kanagawa-u.ac.jp",
         RIS: "www.ris.ac.jp", TKU: "www.tku.ac.jp", "東洋大学": "sites.google.com"}
TACHIKAWA = "立川シティハーフマラソン"
SHIBETSU = "第39回サフォークランド士別ハーフマラソン"
SECTIONS = {
    "team-6": (CGU, 9, "2026-02-01", "守谷ハーフマラソン"),
    "team-13": (KANA, 8, "2026-02-22", "第45回読売犬山ハーフマラソン"),
    "team-17": (CGU, 6, "2026-03-08", TACHIKAWA),
    "team-18": (KANA, 6, "2026-03-08", TACHIKAWA),
    "team-19": (RIS, 17, "2026-03-08", TACHIKAWA),
    "team-20": (TKU, 3, "2026-03-08", TACHIKAWA),
    "team-21": (CGU, 5, "2026-03-15", "新潟ハーフマラソン"),
    "team-173": (CGU, 18, "2026-07-12", SHIBETSU),
    "team-174": (KANA, 3, "2026-07-12", SHIBETSU),
    "team-toyo-shibetsu": ("東洋大学", 15, "2026-07-12", SHIBETSU),
}
REPORT_TITLES = {
    "team-18": TACHIKAWA + "2026",
    "team-19": TACHIKAWA + "2026",
    "team-173": "士別ハーフマラソン2026場所/北海道士別市",
    "team-174": SHIBETSU + "大会",
}
NAME = r"([一-鿿豈-﫿々ァ-ヶ]+(?: [一-鿿豈-﫿々ァ-ヶ]+)?)"
CGU_TIME = re.compile(r"""([1-9]):([0-5][0-9])'([0-5][0-9])"(?:/PB|\(初\)|※学生[1-9][0-9]*位)?""")
KANA_TIME = re.compile(r"([1-9])°([0-5][0-9])′([0-5][0-9])′′")


def _expect(node, path, expected):
    if [_text(x) for x in node.xpath(path)] != [expected]:
        raise ValueError("Unexpected team report heading: " + expected)


def _ranked(doc, table, number, team, heading, date):
    rows = _rows(table)
    july = date == "2026-07-12"
    _, month, day = map(int, date.split("-"))
    when = f"{month}月{day}日(日)"
    if team == CGU:
        year = "今年度の大会結果" if july else "大会結果(2025年度)"
        _expect(doc, "//title", year + " | " + team)
        gap = " " if july or month == 2 else ""
        _expect(table, "../preceding-sibling::*[1][self::dt]", f"2026年{when}{gap}{heading}")
        _expect(table, "preceding-sibling::*[1]", "ハーフマラソン")
        columns = ["順位", "選手", "記録" if july else "タイム"]
        if not rows or [_text(c) for c in _cells(rows[0])] != columns:
            raise ValueError("Unrecognized team finish columns")
        rank_suffix, grade, clock = "位", r" ?[1-4]", CGU_TIME
    else:
        _expect(doc, "//title", "結果報告|ジンダイエキデンサイト " + team)
        _expect(table, "preceding::h2[1]", "2026年度 結果報告" if july else "2025年度 結果報告")
        _expect(table, "../preceding-sibling::*[3]/h3", heading)
        _expect(table, "../preceding-sibling::*[2]/p", when)
        _expect(table, "../preceding-sibling::*[1]/h3",
                "ハーフマラソン" if july else "ハーフマラソン(21.0975km)")
        rank_suffix, grade, clock = "位" if july else "着", r"\([1-4]年\)", KANA_TIME

    for i, row in enumerate(rows, 1):
        cells = _cells(row)
        # Some CGU cells have a trailing <br>, but never a second line.
        if (len(cells) != 3 or row.xpath(".//img|.//table|.//del|.//s")
                or row.xpath(".//br[following-sibling::* or following-sibling::text()[normalize-space()]]")):
            continue
        if team == KANA and [c.get("class") for c in cells] != ["title", "name", "record"]:
            continue
        place, athlete, result = map(_text, cells)
        rank = re.fullmatch(r"([1-9][0-9]*)" + rank_suffix, place)
        name = re.fullmatch(NAME + grade, athlete)
        mark = clock.fullmatch(result)
        if rank and name and mark:
            yield dict(name=name[1], team=team, rank=int(rank[1]), time=":".join(mark.groups()),
                       locator=f"table/{number}/row/{i}")


def _rissho(doc, section, number, heading):
    _expect(doc, "//title", "2026 | RESULTS | 立正×駅伝 立正大学陸上競技部駅伝部門公式サイト")
    title = './div[@class="ctsTtlWrap"]/div[@class="ctsTtlLine"]'
    _expect(section, title + '/p[@class="ttl"]', heading)
    _expect(section, title + '/p[@class="date"]', "03.08 Sun.")
    items, = section.xpath('./ul[@class="itemWrap"]')
    for i, item in enumerate(items.xpath("./li"), 1):
        if item.get("class") != "item" or item.xpath(".//br|.//img|.//del|.//s"):
            continue
        if [d.get("class") for d in item] != ["name", "dataWrap"]:
            continue
        data = item[1]
        if [d.get("class") for d in data] != ["data", "data", "pbSb"]:
            continue
        distance, result, note = map(_text, data)
        if distance != "ハーフマラソン" or note not in ("", "PB", "SB"):
            continue
        name = re.fullmatch(NAME + r"/DS学部・[1-4]年", _text(item[0]))
        mark = re.fullmatch(r"([1-9])時間([0-5][0-9])分([0-5][0-9])秒", result)
        if name and mark:
            yield dict(name=name[1], team=RIS, time=":".join(mark.groups()), rank=None,
                       locator=f"section/{number}/item/{i}")


def _tokyo_keizai(doc, table, number, heading, url):
    _expect(doc, "//title", "3月各部試合結果 | 東京経済大学")
    if doc.xpath('//link[@rel="canonical"]/@href') != [url]:
        raise ValueError("Wrong monthly report")
    _expect(table, "ancestor::dd[1]/preceding-sibling::*[1][self::dt]", "陸上競技部")
    rows = _rows(table)
    if len(rows) < 2 or [_text(c) for c in _cells(rows[0])] != ["大会名", "日付", "会場", "結果"]:
        raise ValueError("Missing athletics results")
    cells = _cells(rows[1])
    if len(cells) != 4 or [_text(c) for c in cells[:3]] != [heading, "3/8", "立川"]:
        raise ValueError("Wrong Tachikawa report")
    results = cells[3]
    if any(child.tag != "br" for child in results):
        raise ValueError("Ambiguous finish lines")
    # Each physical line is one result. The dot separates minutes and seconds.
    for i, line in enumerate([results.text, *(br.tail for br in results)], 1):
        mark = re.fullmatch(NAME + r"\([1-4]\) ([1-9][0-9])\.([0-5][0-9])(?: 自己新| 初)?", _norm(line))
        if mark:
            hours, minutes = divmod(int(mark[2]), 60)
            yield dict(name=mark[1], team=TKU, rank=None, time=f"{hours}:{minutes:02}:{mark[3]}",
                       locator=f"table/{number}/row/2/line/{i}")


def _toyo(doc, section, number):
    _expect(doc, "//title", "東洋大学 陸上競技部長距離部門 - 2026年度")
    # The annual team page spells the sponsor differently from the race title.
    _expect(section, ".//h2", "【第39回サンフォード士別ハーフマラソン大会】")
    lines = [_text(p) for p in section.xpath(".//p")]
    if lines[:2] != ["7月12日(日)", "〈男子ハーフマラソン〉"]:
        raise ValueError("Unexpected race day or division")
    for n, line in enumerate(lines[2:], 3):
        m = re.fullmatch(r"([1-9]\d*)位 " + NAME + r" ([1-9])時間([0-5]\d)分([0-5]\d)秒(?: PB)?", line)
        if m:
            yield dict(team="東洋大学", name=m[2], rank=int(m[1]), time=f"{m[3]}:{m[4]}:{m[5]}",
                       round="final", locator=f"section/{number}/p/{n}")


def parse(data: bytes, entry: dict):
    """Read the single approved section. An omitted place is never inferred."""
    if (entry["layout"] not in SECTIONS or entry["kind"] != "html"
            or entry["event"] != "half-marathon" or entry["pages"] != []):
        raise ValueError("Unsupported team road report")
    team, number, date, meet = SECTIONS[entry["layout"]]
    if (entry["date"] != date or entry["meet_name"] != meet
            or urlsplit(entry["url"]).hostname != HOSTS[team]):
        raise ValueError("Team, meet or date mismatch")
    heading = REPORT_TITLES.get(entry["layout"], meet)
    if not isinstance(data, bytes) or not data or b"\x00" in data:
        raise ValueError("Expected HTML bytes")
    doc = html.fromstring(data.decode("utf-8-sig"))
    sections = doc.xpath({RIS: '//div[@class="dtlCts"]', "東洋大学": "//section"}.get(team, "//table"))
    if len(sections) < number:
        raise ValueError("Missing team report section")
    section = sections[number - 1]
    if team == "東洋大学":
        records = _toyo(doc, section, number)
    elif team == RIS:
        records = _rissho(doc, section, number, heading)
    elif team == TKU:
        records = _tokyo_keizai(doc, section, number, heading, entry["url"])
    else:
        records = _ranked(doc, section, number, team, heading, date)
    results = [r for r in records if not re.search("失格|参考|非公認|棄権|欠場|途中|大学", r["name"])]
    if not results:
        raise ValueError("No supported finishes in team report")
    return results
