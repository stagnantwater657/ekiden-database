"""Dedicated read-only decoder for nine pinned 2025 JAIC and AthleteRanking result pages."""
import hashlib
import re
from lxml import html
if __package__:
    from .performance_html import _cells, _decode, _lines, _rows, _text
else:
    from performance_html import _cells, _decode, _lines, _rows, _text

FROZEN = {'19fb1cb10cb4e21b01acacea782c0d733c659367358e2487a69b0b39946e678d': {'date': '2025-10-26',
                                                                      'event': '10000m',
                                                                      'kind': 'html',
                                                                      'layout': 'html-2025-review',
                                                                      'meet_id': 'E25-a93d6bc8f19b724163',
                                                                      'meet_name': '第56回北信越学生陸上競技秋季選手権大会',
                                                                      'pages': [],
                                                                      'sha256': '19fb1cb10cb4e21b01acacea782c0d733c659367358e2487a69b0b39946e678d',
                                                                      'url': 'https://games.athleteranking.com/gamedata.php?gid=at412025004'},
 '1b15a5617611279dba53dc2dd80e7399bb7ff55a8f0202f43fe64ccf1b2d2d2c': {'date': '2025-09-14',
                                                                      'event': '5000m',
                                                                      'kind': 'html',
                                                                      'layout': 'html-2025-review',
                                                                      'meet_id': 'E25-c141c5f1eeb14a0fc8',
                                                                      'meet_name': '第90回 札幌陸上競技選手権大会',
                                                                      'pages': [],
                                                                      'sha256': '1b15a5617611279dba53dc2dd80e7399bb7ff55a8f0202f43fe64ccf1b2d2d2c',
                                                                      'url': 'https://games.athleteranking.com/gamedata.php?gid=aa512025026'},
 '337c2d1ac8d46a18f468777c5421357659f402676578538cb99754f36592c458': {'date': '2025-04-12',
                                                                      'event': '5000m',
                                                                      'kind': 'html',
                                                                      'layout': 'html-2025-review',
                                                                      'meet_id': 'E25-e8f7fc5dde25559992',
                                                                      'meet_name': '第1回群馬県記録会',
                                                                      'pages': [],
                                                                      'sha256': '337c2d1ac8d46a18f468777c5421357659f402676578538cb99754f36592c458',
                                                                      'url': 'https://gold.jaic.org/jaic/member/gunma/menu/results/r_25/r250412/ise/rel089.html'},
 '37eae9d49d98e809d457c045eafa2eb51e49e736b6f47181097dfc2fe1d92e4c': {'date': '2025-04-06',
                                                                      'event': '10000m',
                                                                      'kind': 'html',
                                                                      'layout': 'html-2025-review',
                                                                      'meet_id': 'E25-190899e8e61954af44',
                                                                      'meet_name': '第89回京都学生陸上競技対校選手権大会',
                                                                      'pages': [],
                                                                      'sha256': '37eae9d49d98e809d457c045eafa2eb51e49e736b6f47181097dfc2fe1d92e4c',
                                                                      'url': 'https://gold.jaic.org/jaic/icaak/record/2025/3_KYIC/rel021.html'},
 '6fcf276374cdcab5e4bfb5580e53bac754ac1ce8568aaed92cd7cd7c05bec7b5': {'date': '2025-10-04',
                                                                      'event': '10000m',
                                                                      'kind': 'html',
                                                                      'layout': 'html-2025-review',
                                                                      'meet_id': 'E25-d2356080c1c555a2d8',
                                                                      'meet_name': '北海道学連競技会第3戦',
                                                                      'pages': [],
                                                                      'sha256': '6fcf276374cdcab5e4bfb5580e53bac754ac1ce8568aaed92cd7cd7c05bec7b5',
                                                                      'url': 'https://games.athleteranking.com/gamedata.php?gid=aa512025034'},
 '9b373f1416feafb773f808ea4896c5a369faced6eb24e9318d6b27a136e87c09': {'date': '2025-10-25',
                                                                      'event': '5000m',
                                                                      'kind': 'html',
                                                                      'layout': 'html-2025-review',
                                                                      'meet_id': 'E25-a93d6bc8f19b724163',
                                                                      'meet_name': '第56回北信越学生陸上競技秋季選手権大会',
                                                                      'pages': [],
                                                                      'sha256': '9b373f1416feafb773f808ea4896c5a369faced6eb24e9318d6b27a136e87c09',
                                                                      'url': 'https://games.athleteranking.com/gamedata.php?gid=at412025004'},
 'bc785a496bad520504eaaf4d984c109675a8cdfeb4900994b38d0260c90c3cdf': {'date': '2025-07-05',
                                                                      'event': '5000m',
                                                                      'kind': 'html',
                                                                      'layout': 'html-2025-review',
                                                                      'meet_id': 'E25-03498f462e6b427464',
                                                                      'meet_name': '2025年北海道学連トラック競技会',
                                                                      'pages': [],
                                                                      'sha256': 'bc785a496bad520504eaaf4d984c109675a8cdfeb4900994b38d0260c90c3cdf',
                                                                      'url': 'https://games.athleteranking.com/gamedata.php?gid=aa512025018'},
 'c916c1449bee3a3fcf2661378c2b1c8d89ddbac0f58de63835818a90ca9d5986': {'date': '2025-05-06',
                                                                      'event': '5000m',
                                                                      'kind': 'html',
                                                                      'layout': 'html-2025-review',
                                                                      'meet_id': 'E25-886113f24462e37951',
                                                                      'meet_name': '2025年第2回北海道学連競技会',
                                                                      'pages': [],
                                                                      'sha256': 'c916c1449bee3a3fcf2661378c2b1c8d89ddbac0f58de63835818a90ca9d5986',
                                                                      'url': 'https://games.athleteranking.com/gamedata.php?gid=aa512025010'},
 'ebd515edea5374a6a617db1b161af31cc53c01a5618f47a8f76e679f0d9383a2': {'date': '2025-04-12',
                                                                      'event': '5000m',
                                                                      'kind': 'html',
                                                                      'layout': 'html-2025-review',
                                                                      'meet_id': 'E25-e8f7fc5dde25559992',
                                                                      'meet_name': '第1回群馬県記録会',
                                                                      'pages': [],
                                                                      'sha256': 'ebd515edea5374a6a617db1b161af31cc53c01a5618f47a8f76e679f0d9383a2',
                                                                      'url': 'https://gold.jaic.org/jaic/member/gunma/menu/results/r_25/r250412/ise/rel090.html'}}

def _require(ok, msg):
    if not ok:
        raise ValueError(msg)


def _row(ti, ri, name, team, time, bib, rank, heat, phase):
    name = re.sub(r"\s*\((?:[DM]?\d{1,2}|-)\)$", "", name)
    _require(name and team and not re.search(r"[\ufffd\x00-\x1f()\ue000-\uf8ff?]", name+team), "Damaged source text")
    _require(not bib or re.fullmatch(r"[a-zA-Z]?\d+", bib), "Malformed bib")
    result = dict(locator=f"table/{ti}/row/{ri}", name=name, team=team,
                  time=time, rank=int(rank), heat=heat, round=phase,
                  rank_scope="group" if heat is not None else "overall")
    if bib:
        result["bib"] = bib
    return result


def parse(data: bytes, entry: dict):
    digest = hashlib.sha256(data).hexdigest()
    _require(digest in FROZEN and {k:v for k,v in entry.items() if k != "path"} == FROZEN[digest], "Unapproved HTML partition")
    doc = html.fromstring(_decode(data))
    for node in doc.xpath("//script|//style"):
        node.drop_tree()
    tables = doc.xpath("//table")
    event = entry["event"]
    out = []
    if "gold.jaic.org" in entry["url"]:
        title, = doc.xpath("//title")
        head, = doc.xpath("//h1")
        match = re.fullmatch(r"男子 "+event+r" (?:決勝|記録会([12])組)", _text(head))
        _require(_text(title) == _text(head) and match, "Invalid JAIC heading")
        heat = int(match[1]) if match[1] else None
        rows = _rows(tables[1])
        labels = [_text(c) for c in _cells(rows[0])]
        _require(labels == ["順位","ORD.","No.","氏名","所属","記録","コメント"], "Invalid JAIC table")
        for ri, tr in enumerate(rows[1:], 2):
            cells = _cells(tr)
            _require(len(cells) == (8 if event == "10000m" else 7), "Unexpected column count")
            rank, time = _text(cells[0]), _text(cells[-2])
            if not re.fullmatch(r"[1-9]\d*", rank):
                continue
            _require(not _text(cells[-1]) and re.fullmatch(r"\d\d:[0-5]\d\.\d{1,2}", time), "Invalid JAIC finish")
            out.append(_row(2,ri,_text(cells[3]),_lines(cells[-3])[0],time,_text(cells[2]),rank,heat,"final"))
    else:
        headers = _rows(tables[0])
        _require(re.fullmatch(r"男子 (?:(?:共通|一般) )?"+event, _text(headers[0])), "Unexpected ranking event")
        title = re.fullmatch(r"(タイムレース)?決勝(?:1~([23])組 \(総合結果\))?", _text(headers[1]))
        _require(title and entry["date"][5:].replace("-", "/") in _text(headers[2]), "Unexpected round or date")
        expected = int(title[2] or "1")
        seen = []
        for ti, table in enumerate(tables, 1):
            if table.get("class") != "r_res_table":
                continue
            heat = None
            active = False
            for ri, tr in enumerate(_rows(table), 1):
                cells = _cells(tr)
                fields = [_text(c) for c in cells]
                if len(cells) == 1:
                    group = re.fullmatch(r"(\d+)組", fields[0])
                    heat = int(group[1]) if group else None
                    active = False
                elif tr.xpath("./th"):
                    active = heat is not None and fields == ["順位","Ord.","氏名","所属","記録","備考"]
                    if active:
                        seen.append(heat)
                elif active and len(fields)==6 and re.fullmatch(r"[1-9]\d*", fields[0]):
                    rank, _, athlete, team, time, note = fields
                    _require(not note and re.fullmatch(r"\d\d:[0-5]\d\.\d\d", time), "Invalid ranked finish")
                    name, _, bib = athlete.partition(":")
                    # 学連 is a regional registration prefix, not the school name.
                    if team.startswith("学連・"):
                        team = team.split("・",1)[1]
                    out.append(_row(ti,ri,name,team,time,bib,rank,heat,"timed-final" if title[1] else "final"))
        _require(seen == list(range(1,expected+1)), "Unrecognized heats")
        _require(all(sum(r["heat"]==h and r["rank"]==1 for r in out)==1 for h in seen), "Ambiguous rank scope")
    _require(out, "No finishes")
    return out
