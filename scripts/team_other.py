"""Re-extract the men's results from pinned university team reports.

The catalogue binds each team, competition, date, event and archive hash.
Positions count all source tables, rows, dt elements and lines from one.
"""
import re

from lxml import html

if __package__:
    from .performance_html import _cells, _norm, _rows, _text
else:
    from performance_html import _cells, _norm, _rows, _text


TOKAI = "第252回東海大学長距離競技会"
VENUE = "秦野市カルチャーパーク陸上競技場"
WORD = r"[\u4e00-\u9fff々ぁ-ゖァ-ヺー]+"
NAME = rf"{WORD} {WORD}"
PLACE = r"([1-9][0-9]*)"
INVALID = re.compile("非公認|参考|失格|棄権|欠場|途中|通過")


def _result(locator, team, name, mark, rank, heat=None, scope="unknown"):
    minutes, seconds, fraction = mark
    return dict(locator=locator, team=team, name=name, time=f"{minutes}:{seconds}.{fraction}",
                rank=int(rank), heat=heat, rank_scope=scope)


def _table_rows(ti, table, columns):
    rows = _rows(table)
    if (not rows or [c.tag for c in _cells(rows[0])] != ["th"] * len(columns)
            or [_text(c) for c in _cells(rows[0])] != columns):
        raise ValueError("Unexpected team result columns")
    for ri, tr in enumerate(rows[1:], 2):
        cells = _cells(tr)
        if (len(cells) != len(columns) or
                tr.xpath(".//table|.//br|.//img|./th|./td[@rowspan or @colspan]")):
            continue
        values = [_text(c) for c in cells]
        if not INVALID.search(" ".join(values)):
            yield f"table/{ti}/row/{ri}", values


def _soka(doc, event):
    columns = ["順位", "選手名", "大学名", "学年", "記録", "自己新", "持ちタイム"]
    if event == "10000m":
        columns.append("自己新更新数")
    heat = {"5000m": 9, "10000m": 5}[event]
    for ti, table in enumerate(doc.xpath("//table"), 1):
        if table.getparent().get("class") != "entry-content":
            continue
        headings = [_text(p) for p in table.xpath("preceding-sibling::p")]
        if (headings[:3] != [TOKAI, "日時:2026年10月24日(土)", "場所:" + VENUE]
                or headings[-2] != f"【{event}】"
                or not re.fullmatch(rf"◼︎{heat}組 [0-9]{{2}}:[0-5][0-9]st\.", headings[-1])):
            continue
        for loc, values in _table_rows(ti, table, columns):
            place, name, team, grade, result, note, previous = values[:7]
            rank = re.fullmatch(PLACE + "着", place)
            mark = re.fullmatch(r"([0-9]{2})分([0-5][0-9])秒([0-9]{2})", result)
            if (team == "創価大学" and rank and mark and re.fullmatch(NAME, name)
                    and re.fullmatch("[1-4]年", grade) and note in ("", "自己新")
                    and not any(values[7:]) and
                    re.fullmatch(r"(?:[0-9]{2}分[0-5][0-9]秒[0-9]{2})?", previous)):
                yield _result(loc, team, name, mark.groups(), rank[1], heat, "group")


def _senshu(doc, event):
    # The team table gives per-row ranks but neither heat nor rank scope.
    for ti, table in enumerate(doc.xpath("//table"), 1):
        title = table.xpath("../preceding-sibling::*[1]//h3")
        if len(title) != 1 or _text(title[0]) != TOKAI or table.get("class") != "tbl-records":
            continue
        columns = ["種目", "氏名", "学年", "順位", "記録"]
        for loc, (distance, name, grade, place, result) in _table_rows(ti, table, columns):
            rank = re.fullmatch(PLACE + "位", place)
            mark = re.fullmatch(r"([0-9]{2})’([0-5][0-9])”([0-9]{2})(?: 自己新)?", result)
            if (distance == event and rank and mark and re.fullmatch(NAME, name)
                    and re.fullmatch("[1-4]年", grade)):
                yield _result(loc, "専修大学", name, mark.groups(), rank[1])


def _meiji(doc, event):
    title = "TOKAI DISTANCE CHALLENGE produced by Nike(第252回 東海大学長距離競技会)"
    for di, dt in enumerate(doc.xpath("//dt"), 1):
        if _text(dt) != title:
            continue
        groups = dt.xpath("../dd/div[@class='accMain']/dl")
        if ([_text(k) for grp in groups for k in grp.xpath("./dt")] != ["期日", "場所", "選手"]
                or len(groups) != 3 or any(len(g.xpath("./dd")) != 1 for g in groups)
                or _text(groups[0].xpath("./dd")[0]) != "2026年10月24日(土)"
                or _text(groups[1].xpath("./dd")[0]) != VENUE):
            continue
        for pi, p in enumerate(groups[2].xpath("./dd/p"), 1):
            if (_norm(p.text) != "◆男子" + event or len(p) < 2
                    or any(br.tag != "br" for br in p)):
                continue
            heat = re.fullmatch("【" + PLACE + "組】", _norm(p[0].tail))
            if not heat:
                continue
            # NFKC expands the double prime to two primes. The team also
            # prints a single right quote as the hundredths separator.
            for li, br in enumerate(p[1:], 3):
                line = _norm(br.tail)
                if not line.startswith("・"):
                    break
                m = re.fullmatch(rf"・({NAME}) ([0-9]{{2}})’([0-5][0-9])(?:′′|’)"
                                 rf"([0-9]{{2}}) {PLACE}着(?: PB)?", line)
                if m and not INVALID.search(line):
                    yield _result(f"dt/{di}/p/{pi}/line/{li}", "明治大学", m[1],
                                  m.group(2, 3, 4), m[5], int(heat[1]), "group")


def _hosei(lines):
    if (lines[:2] != ["日時:2026年10月24日", "種目 着順 名前 学年 記録 備考"]
            or lines[-1:] != [TOKAI]):
        raise ValueError("Unexpected Hosei report")
    for li, line in enumerate(lines[2:-1], 3):
        m = re.fullmatch(rf"5000m {PLACE}組{PLACE}着 ({NAME}) [1-4] "
                         r"([0-9]{2}):([0-5][0-9])[:.]([0-9]{2})", line)
        if m and not INVALID.search(line):
            yield _result(f"page/1/line/{li}", "法政大学", m[3], m.group(4, 5, 6),
                          m[2], int(m[1]), "group")


def _east_med(lines):
    if lines[:2] != ["第9回 東日本医療系学生対抗陸上競技大会",
                    "2026.07.19 キューアンドエースタジアムみやぎ"]:
        raise ValueError("Unexpected medical students' meet")
    for li, line in enumerate(lines, 1):
        if line != "5000m" or "【男子】" not in lines[:li-1]:
            continue
        start = lines.index("【男子】")
        if (lines[start+1:start+2] != ["種目 選手 記録 順位 備考"]
                or any(text.startswith("【") for text in lines[start+1:li])):
            continue
        # The 5000m block ends with an OP entry. Require the explicit
        # final label and a numbered place, including on the first row.
        for ri, row in enumerate(lines[li:], li + 1):
            m = re.fullmatch(rf"({WORD}) 決勝 ([0-9]{{2}})’([0-5][0-9])”([0-9]{{2}}) {PLACE}位", row)
            if not m or INVALID.search(row):
                break
            yield _result(f"page/1/line/{ri}", "筑波大学医学陸上競技部", m[1],
                          m.group(2, 3, 4), m[5], scope="overall")


def parse(data: bytes, entry: dict):
    layout, event = entry["layout"], entry["event"]
    pages = {"team-hosei": _hosei, "team-188": _east_med}
    tables = {"team-soka252": _soka, "team-senshu": _senshu, "team-meiji": _meiji}
    expected_date = "2026-07-19" if layout == "team-188" else "2026-10-24"
    if event not in ("5000m", "10000m") or entry["date"] != expected_date:
        raise ValueError("Unexpected team event or date")
    if layout in pages:
        if event != "5000m" or entry["kind"] != "track-pdf" or entry["pages"] != [1]:
            raise ValueError("Unexpected team PDF partition")
        if __package__:
            from .performance_documents import pdf_text
        else:
            from performance_documents import pdf_text
        lines = pdf_text(data, [1])[1].splitlines()
        results = list(pages[layout]([_norm(line) for line in lines]))
    elif layout in tables and entry["kind"] == "html" and entry["pages"] == []:
        doc = html.fromstring(data.decode("utf-8-sig"))
        results = list(tables[layout](doc, event))
    else:
        raise ValueError("Unexpected team report layout or format")
    if not results:
        raise ValueError("No supported team finishes")
    return results
