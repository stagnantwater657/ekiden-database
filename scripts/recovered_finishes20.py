"""Four row-scoped recoveries from frozen 2020/2022 official results."""
import hashlib
import re
import unicodedata


# Exact catalogue metadata without machine-specific local paths.
PARTITIONS = {
    "82ce3e10f376d6cc0d251785993471723d33f2ba661e7f3d461c04dbd6b33992": {
        "url": "https://www.jaaf.or.jp/files/upload/202007/08_215520.pdf",
        "date": "2020-07-08",
        "event": "10000m",
        "meet_name": "ホクレン・ディスタンスチャレンジ2020 深川大会",
        "sha256": "82ce3e10f376d6cc0d251785993471723d33f2ba661e7f3d461c04dbd6b33992",
        "meet_id": "meet-2020-3d29224739ed3f31",
        "pages": [
            1
        ],
        "layout": "rescan-track20-hokuren",
        "kind": "track-pdf"
    },
    "e9a35e5132253ff00f2fed087f4f818518f6fcca69870aafd6ee85ba01c644b3": {
        "date": "2022-03-13",
        "meet_id": "meet-2022-dfcabfe2204552c9",
        "meet_name": "第25回日本学生ハーフマラソン選手権大会",
        "event": "half-marathon",
        "layout": "rescan-road-2122-student22",
        "kind": "road-pdf",
        "pages": [
            1,
            2,
            3,
            4,
            5,
            6,
            7,
            8,
            9,
            10,
            11
        ],
        "url": "https://www.iuau.jp/ev2021/25mhalf/25mhalf_result.pdf",
        "sha256": "e9a35e5132253ff00f2fed087f4f818518f6fcca69870aafd6ee85ba01c644b3"
    },
    "b6f7ce57141f3dd3d284af5c0da2d22bdddbabf32ba9427fe63ba468e693707d": {
        "sha256": "b6f7ce57141f3dd3d284af5c0da2d22bdddbabf32ba9427fe63ba468e693707d",
        "url": "https://www.kgrr.org/event/2020/kgrr/97yosen/kojin.pdf",
        "date": "2020-10-17",
        "meet_name": "第97回東京箱根間往復大学駅伝競走予選会",
        "event": "half-marathon",
        "kind": "road-pdf",
        "layout": "rescan-road-2020-hakone",
        "pages": [
            1,
            2,
            3,
            4,
            5,
            6,
            7,
            8,
            9,
            10,
            11,
            12,
            13,
            14,
            15,
            16,
            17,
            18,
            19,
            20,
            21,
            22
        ],
        "meet_id": "meet-2020-bf8ceeecf289eaed"
    },
    "605f0e55bc9ee1f87e515f11a75e66f2232d963a184c6cb3a4fc411de00bffa5": {
        "sha256": "605f0e55bc9ee1f87e515f11a75e66f2232d963a184c6cb3a4fc411de00bffa5",
        "url": "https://dev.kokugakuin.com/shiai.php?page=8",
        "kind": "html",
        "layout": "team-rescan-tokai20-kokugakuin197",
        "pages": [],
        "event": "5000m",
        "date": "2020-10-17",
        "meet_id": "meet-2020-tokai-197",
        "meet_name": "第197回東海大学長距離競技会"
    }
}


def _check(ok):
    if not ok:
        raise ValueError("Recovered finish does not match its reviewed source")


def _norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _lines(text):
    return [_norm(line) for line in text.splitlines()]


def _team_result(data):
    from lxml import html

    doc = html.fromstring(data.decode("cp932"))
    table = doc.xpath("//table")[6]
    box, = table.xpath('ancestor::div[@class="news_box"]')
    _check("第197回東海大学長距離競技会の結果" in _norm(box.text_content()))
    _check("Date:2020 /10 /17" in _norm(box.text_content()))
    rows = table.xpath(".//tr")
    _check(_norm(rows[0].text_content()) == "種目 氏名 学年 タイム")
    _check(_norm(rows[1].xpath("./td")[0].text_content()) == "5000m")
    name, grade, time = [_norm(c.text_content()) for c in rows[7].xpath("./td")]
    _check((name, grade, time) == ("田高 永?", "1年", "14'36\"51"))
    return dict(name=name, team="國學院大學", time="14:36.51", locator="table/7/row/8",
                heat=None, rank=None, rank_scope="unknown", round="unknown")


def _recover(data, entry):
    layout = entry["layout"]
    if layout == "team-rescan-tokai20-kokugakuin197":
        return _team_result(data)
    if __package__:
        from .performance_documents import pdf_text
    else:
        from performance_documents import pdf_text

    if layout == "rescan-track20-hokuren":
        lines = _lines(pdf_text(data, [1])[1])
        _check(lines[0] == "男子 男子Men10000m A 決勝A組 競技結果")
        # The small type above the name is a reading, not a second runner.
        _check(lines[14] == "9[21] 235 LUKA Msembi MUSEMBI Luka (東京国際大学・埼玉KEN)28:38.82")
        return dict(name="MUSEMBI Luka", team="東京国際大学", time="28:38.82",
                    locator="page/1/line/15", rank=9, variant="regular", heat=1,
                    rank_scope="group", round="timed-final", bib="235")
    if layout == "rescan-road-2020-hakone":
        lines = _lines(pdf_text(data, [11])[11])
        _check(lines[1].startswith(entry["meet_name"]) and "2020-10-17" in lines[9])
        _check(lines[7] == "* 男子 ハーフマラソン *" and lines[53].startswith("MATSUNO Yuki "))
        _check(re.fullmatch(r"270 333 \ue01f野 優輝 明治学院大学 .+ 1:05:20", lines[52]))
        return dict(name="\ue01f野 優輝", team="明治学院大学", time="1:05:20",
                    locator="page/11/line/53", rank=270, rank_scope="overall",
                    round="final", bib="333")

    _check(layout == "rescan-road-2122-student22")
    if __package__:
        from .rescan_road2122 import supporting_roster
    else:
        from rescan_road2122 import supporting_roster

    pages = pdf_text(data, [1, 5])
    _check(_lines(pages[1])[0] == entry["meet_name"])
    _check(_lines(pages[5])[25].startswith("212 269 ?野 優輝 1:06:01 "))
    # Only the school is supplied by the independently pinned bib roster.
    roster = supporting_roster(entry)
    _check([(k, v) for k, v in roster.items() if k[0] == "269"] ==
           [(("269", "柗野優輝"), "明治学院大学")])
    return dict(name="?野 優輝", team="明治学院大学", time="1:06:01",
                locator="page/5/line/26", rank=212, rank_scope="overall",
                round="final", bib="269")


def supplement(data, entry, parsed):
    """Append one reviewed physical finish without changing any other partition."""
    meta = PARTITIONS.get(entry["sha256"])
    if not meta or {k: v for k, v in entry.items() if k != "path"} != meta:
        yield from parsed
        return
    _check(hashlib.sha256(data).hexdigest() == entry["sha256"])
    extra = _recover(data, entry)
    seen = False
    for row in parsed:
        if row["locator"] == extra["locator"]:
            _check(row == extra and not seen)
            seen = True
        else:
            _check(any(row.get(k) != extra.get(k) for k in ("team", "name", "time", "heat")))
        yield row
    if not seen:
        yield extra
