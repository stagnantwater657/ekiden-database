"""Reviewed 2021 track result layouts. No network reads on replay."""
import hashlib
import re
import pypdfium2 as pdf

if __package__:
    from .rescan_track import _row, _norm as norm, _FLAG, _setagaya_2023
else:
    from rescan_track import _row, _norm as norm, _FLAG, _setagaya_2023


TIME = r"\d{2}:[0-5]\d\.\d{2}"
FINISH = r"(?: PB| SB| GR| NGR| NJR| NCR| 大会新| 大会新記録| PB/NGR| NR| NUR| 速報| 手動)*"
COL_HEADER = (r"(?:順位 ORD (?:ナンバー|No\.) 氏名 所属 記録(?: コメント)?"
              r"|Place ORD BIB Name Team Result Remark)")


def physical(page, headers):
    text = page.get_textpage()
    try:
        whole = text.get_text_bounded()
        search = text.search(headers)
        points = []
        while hit := search.get_next():
            points.append(text.get_charbox(hit[0])[0])
        if len(points) == 2 and abs(points[1] - points[0]) > page.get_width() * .15:
            cut = max(points) - 2
            return whole, [text.get_text_bounded(right=cut), text.get_text_bounded(left=cut)]
        return whole, [whole]
    finally:
        text.close()


def regular(page, number, event, date, kind):
    full, cols = physical(page, "Place ORD BIB")
    if "Place ORD BIB" not in full:
        full, cols = physical(page, "順位 ORD")
    lines = [norm(v) for v in full.splitlines()]
    heading = next((s for s in lines[:3] if s), "")
    name = re.escape(event)
    if kind in ("nssu", "jpn10k"):
        if not re.fullmatch(r"(?:NCG)?男子 ?" + name, heading):
            return
        if kind == "jpn10k" and ("上位8位" in " ".join(lines[:14]) or "総合" in " ".join(lines[:14])):
            return
    elif not re.fullmatch(r"(?:NCH |U20 )?(?:(?:M-|Men'?s? ?)" + name + r"|"
                          + name.removesuffix("m") + r"Metres Men)(?: .*)?", heading, re.I):
        return
    year,month,day=map(int,date.split("-"))
    header_days = set(re.findall(r"(?<!\d)(\d{1,2})月(\d{1,2})日 +\d{1,2}:", " ".join(lines[:14])))
    if header_days and header_days != {(str(month),str(day))}:
        raise ValueError(f"Date mismatch {date} {number} {header_days}")
    heats = []
    for s in lines[:16]:
        if re.fullmatch(r"\d+組(?: \d+組)?|Heat ?\d+(?: Heat ?\d+)?",s):
            heats.extend(map(int,re.findall(r"\d+",s)))
    heats = list(dict.fromkeys(heats))
    if len(cols) > 1 and len(heats) != len(cols):
        raise ValueError(f"Unbound columns {number} {heats}")
    if len(heats) > len(cols):
        raise ValueError(f"Missing physical split {number} {heats}")
    variant="NCG" if heading.startswith("NCG") else "regular"
    for col, contents in enumerate(cols,1):
        active=False
        for n,line0 in enumerate(contents.splitlines(),1):
            s=norm(line0)
            header=s.replace(" 氏 名 "," 氏名 ").replace(" 所 属 "," 所属 ")
            if re.fullmatch(COL_HEADER.replace("(?:ナンバー|No\\.) ", "(?:(?:ナンバー|No\\.) )?"),header):
                bib_column="ナンバー" in header or "BIB" in header or "No." in header
                active=True
                continue
            if not active or _FLAG.search(s):
                continue
            pattern=r"(\d+) \d+ (\d+) (.+) (" if bib_column else r"(\d+) \d+ ()(.+) ("
            finish = re.fullmatch(pattern + TIME + ")" + FINISH,s)
            if finish is None:
                continue
            rank,bib,fields,mark=finish.groups()
            # A parenthesized age/grade printed immediately after the name
            # anchors multiword English university names.
            match=re.fullmatch(r"(.+?) ?\([MDB]?\d{1,2}(?:年)?\) (.+)",fields)
            if match:
                athlete,team=match.groups()
            else:
                m=re.fullmatch(r"([\u3000-\u9fff々]+ +[\u3000-\u9fff々]+) (.+)",fields)
                if not m:
                    continue
                athlete,team=m.groups()
            if kind=="jpn10k":
                # Prefecture is printed above with the phonetic reading.
                team=team.removeprefix("・")
            if len(athlete)>64 or len(team)>100 or not re.search(r"[一-龯ぁ-んァ-ヶーA-Za-z]",athlete):
                continue
            yield _row(athlete,team,mark,rank,heats[col-1] if heats else None,
                       f"page/{number}/column/{col}/line/{n}",bib=bib,variant=variant)


def kyushu(page, number, event):
    _,cols=physical(page, "順位 ORD")
    for col, contents in enumerate(cols,1):
        lines=[norm(s).replace("氏 名","氏名").replace("所 属","所属") for s in contents.splitlines() if norm(s)]
        if not lines or col==1 and not re.fullmatch(r"男子 ?"+re.escape(event)+r"(?: .*)?",lines[0]):
            continue
        heat=None
        active=False
        for i,s in enumerate(lines,1):
            if "タイムレース総合" in s:
                break
            if m:=re.fullmatch(r"(\d+)組",s):
                heat=int(m[1]);active=False;continue
            if re.fullmatch(COL_HEADER,s):
                active=True
                continue
            if not active or i>=len(lines):
                continue
            athlete=re.fullmatch(r"(\d+) (?:\d+ )?(\d+) (.+?) ?\([MDB]?\d{1,2}\)",s)
            if not athlete:
                continue
            m=re.fullmatch(r"[A-Za-z. ,'\-]+(?: \([MDB]?\d{1,2}\))? (.+?) *・[^:\d]+ ("+TIME+r")"+FINISH,lines[i])
            if m and not _FLAG.search(lines[i]):
                yield _row(athlete[3],m[1],m[2],athlete[1],heat,f"page/{number}/column/{col}/row/{i}",bib=athlete[2])


def hokuren(page, number, event):
    text=page.get_textpage()
    try:
        raw=text.get_text_bounded()
        lines=[norm(x) for x in raw.splitlines()]
        pattern=r"(?:男子 ?(?:Men )?|Men )"+re.escape(event)+r" ?([A-Z])?(?: Result| 競技結果(?: -[0-9:.]+)?| \[[^\]]+\])?"
        header=next((m for s in lines[:5] if (m:=re.fullmatch(pattern,s))),None)
        if not header:
            return
        heat=ord(header[1])-64 if header[1] else None
        for n,s in enumerate(lines,1):
            if _FLAG.search(s):
                continue
            if m:=re.fullmatch(r"\d+ (\d+) (.*?) ?(\d{8}) \( (.*?) [A-Z]{3} \) (\d+) (\d{2})\.([0-5]\d\.\d{2})"+FINISH,s):
                # The duplicate reading is romanized and appears after the
                # Japanese name, or exactly repeats the printed foreign name.
                labels=m[2].strip()
                mixed=re.match(r"(.+?[\u3000-\u9fff]) +[A-Za-z]",labels)
                if mixed:
                    athlete=mixed[1]
                else:
                    words=labels.split()
                    if len(words)%2 or [a.casefold()for a in words[:len(words)//2]]!=[a.casefold()for a in words[len(words)//2:]]:
                        continue
                    athlete=" ".join(words[:len(words)//2])
                yield _row(athlete,m[4],m[6]+":"+m[7],m[5],heat,f"page/{number}/line/{n}",bib=m[1])
                continue
            if ch:=re.fullmatch(r"(\d+) \d+ (\d+) (.*?) ?\d{8} \( (.*?) (?:北海道|東京都|\S+府|\S+県) [A-Z]{3} \) (\d{2})[:.]([0-5]\d\.\d{2})\* "+r"\d{2}[:.][0-5]\d\.\d{2}(?: 強化推薦枠)?",s):
                label=ch[3].strip()
                mixed=re.match(r"(.+?[\u3000-\u9fff]) +[A-Za-z]",label)
                words=label.split()
                if mixed:
                    athlete=mixed[1]
                elif not len(words)%2 and [a.casefold() for a in words[:len(words)//2]]==[a.casefold() for a in words[len(words)//2:]]:
                    athlete=" ".join(words[:len(words)//2])
                else:
                    continue
                yield _row(athlete,ch[4],ch[5]+":"+ch[6],ch[1],heat,f"page/{number}/line/{n}",bib=ch[2])
                continue
            m=re.fullmatch(r"(\d+) \d+ (\d+) (.+?) ?\(\d{2}\) (.+?) (?:[A-Z]{3} )?((?:北海道|東京都|\S+府|\S+県|学連))(?:\([A-Z]{3}\))? (.+) ("+TIME+r")"+FINISH,s)
            if m:
                yield _row(m[3],m[6],m[7],m[1],heat,f"page/{number}/line/{n}",bib=m[2])
    finally:
        text.close()


# These are the result SHA and men's groups recorded in each linked
# organizer timetable, including edition 86's cancelled first heat.
_HIU_EDITIONS = {'f5a3d8b83d86e597c5c7aff948d97c83928e2b380b62b191c42876cb7c90e37b': 0, '8579d53969fa0d3713498f8bfdf8ea0d1d5515889bb095ae46588fe3195b5c05': 86, 'ac1ef317bdf33f531fee556e6366e5f0c6d0c06c815c130cd99972b73ed08690': 87, 'f6e173b8d7b1145db2fbc538cbfe13020bfeb0defa33aceb862e549b0ea8a5eb': 88, '0bc60cd47bbfe10f1d17ecbdef22d1599e67c4bab69f5f2128db528b6706e7cd': 89, '224112aafe24c0b3af68a8a253f98a3d7025dceb1ce8549ad3e4cf132aada45d': 90, 'bdec273ea99a8f37662397ee18b931a1fa9c7be75ba60e306ed0e5b9e0840325': 91, 'bb07e2500d062fb1026b9e393fb65e1f6cd174d4c41f595547106c334af560fd': 92}
_HIU_5000 = {
    86: {2,3,5,6,7,8,9,10}, 87: {1,3,4,5,6,7,8,9},
    88: {1,2,3,5,6,7,8,9}, 89: {1,2,3,4,5,7,8,9,10,11},
    90: set(range(1,16))-{8}, 91: set(range(1,15))-{10}, 92: set(range(1,35))-{10},
}
_HIU_10000 = {0:3,86:3,87:4,88:3,89:4,90:2,91:4,92:13}


def bracket(doc, entry, kind):
    event=entry["event"]
    heat=None
    active=False
    if kind=="hiu":
        edition=_HIU_EDITIONS.get(entry["sha256"])
        if edition is None:
            raise ValueError("HIU result is not bound to an official schedule")
        allowed=_HIU_5000.get(edition,set()) if event=="5000m" else set(range(1,_HIU_10000[edition]+1))
    else:
        allowed=None
    for number in entry["pages"]:
        p=doc[number-1]
        t=p.get_textpage()
        try:lines=[norm(l)for l in t.get_text_bounded().splitlines()]
        finally:t.close();p.close()
        for n,s in enumerate(lines,1):
            if re.match(r"^(?:(?:男|女)子 |第\d+回(?:六大学対校)? |冬季 )\d{2,5}m",s,re.I) and not re.search(TIME,s):
                m=re.search(r"(?:第\d+回六大学対校 |冬季 |男子 ?)?"+re.escape(event)+r"(前半|中盤|後半)?(?: |決|$)",s,re.I)
                active=bool(m and not re.search("女子|男女",s))
                if active:
                    heat=None
            if s=="総合":
                active=False
                continue
            combined=lines[n-2]+s if n>1 and lines[n-2]=="【" else s
            if g:=re.fullmatch(r"【(\d+) *組(?::(.*?))?】",combined):
                if "女子" in (g[2] or "") or kind=="six" and g[2]=="対校":
                    heat=None
                else:
                    heat=int(g[1])
                    if (kind=="tokai" and entry["sha256"]=="e9026d29a3400f0a846a7f58c49c3cc0f9dd75fd1ff8300fb0a22c85ace4e57f"
                            and number==12 and heat==2):
                        # Printed group label collides with group 2; hold this
                        # section instead of relabelling it group 12 by inference.
                        heat=None
                continue
            if not active or heat is None or (allowed is not None and heat not in allowed) or _FLAG.search(s):
                continue
            duplicate_bib=r"\2\s*" if kind in {"hiu","six"} else ""
            m=re.fullmatch(r"(\d+)\s*\[\s*(\d+)\s*\]\s*"+duplicate_bib+r"(.+?)\s*\(([^()]+)\)\s*("+TIME+r")"+FINISH,s)
            if m:
                label=re.sub(r" *[DMB]?\d{1,2}$","",m[3]).strip()
                if not label or re.search(r"[\d():\[\]]",label):
                    continue
                team=m[4].split("・")[0].strip()
                if not team or re.search(r"[():\[\]]",team):
                    continue
                yield _row(label,team,m[5],m[1],heat,f"page/{number}/line/{n}",bib=m[2])


def parse(data, entry):
    if hashlib.sha256(data).hexdigest()!=entry["sha256"]:
        raise ValueError("Track 2021 snapshot hash mismatch")
    kind=entry["layout"].removeprefix("rescan-track21-")
    if kind=="hachioji":
        # The official scan has no text layer. Keep the four university finishes
        # bound to exact bytes, printed heat, column, rank, and bib.
        if (entry["sha256"] != "ed1e037b641cb9a47c5a52ff8917802a94dd580b017401c7fb799a264b138d53"
                or entry["date"] != "2021-11-27" or entry["event"] != "10000m"
                or entry["pages"] != [3]):
            raise ValueError("Unreviewed Hachioji 2021 transcription")
        for rank, bib, name, team, mark in (
            (7, 38, "フィリップ ムルワ", "創価大学", "27:35.29"),
            (26, 40, "ノア キプリモ", "日本薬科大学", "28:21.07"),
            (28, 37, "ジェームズ ブヌカ", "駿河台大学", "28:35.41"),
            (32, 36, "吉居 大和", "中央大学", "29:23.76"),
        ):
            yield dict(name=name, team=team, time=mark,
                       locator=f"page/3/column/2/row/{rank}",
                       rank=rank, heat=6, rank_scope="group", round="timed-final",
                       bib=str(bib), variant="regular")
        return
    if kind=="jaic-html":
        yield from jaic_html(data,entry)
        return
    with pdf.PdfDocument(data) as doc:
        if kind in {"tokai","hiu","six"}:
            records=bracket(doc,entry,kind)
            yield from records
            return
        for n in entry["pages"]:
            page=doc[n-1]
            try:
                if kind in {"nssu","waseda","jpn","jpn10k"}:
                    yield from regular(page,n,entry["event"],entry["date"],kind)
                elif kind=="hokuren":
                    yield from hokuren(page,n,entry["event"])
                elif kind=="setagaya":
                    text=page.get_textpage()
                    try:yield from _setagaya_2023(text.get_text_bounded(),n,entry["event"])
                    finally:text.close()
                elif kind=="sixmain":
                    yield from six_main(page,n)
                elif kind=="kyushu":
                    yield from kyushu(page,n,entry["event"])
                else:
                    raise ValueError("Unreviewed 2021 track PDF layout")
            finally:page.close()

def jaic_html(data,entry):
    from urllib.parse import urlsplit
    from lxml import html
    if __package__:
        from .performance_html import _decode,_cells,_lines,_text
        from .rescan_html import finish
    else:
        from performance_html import _decode,_cells,_lines,_text
        from rescan_html import finish
    if urlsplit(entry["url"]).hostname not in {"www.kgrr.org","www.oaaa.jp","www.iuau.jp","gold.jaic.org"}:
        raise ValueError("Unreviewed historical JAIC host")
    doc=html.fromstring(_decode(data))
    heads=[_text(a) for a in doc.xpath("//title|//h1")]
    if len(heads)!=2 or heads[0]!=heads[1]:
        raise ValueError("Ambiguous historical JAIC heading")
    m=re.fullmatch(r"男子(?:([1-9]部))? "+entry["event"]+r" (決勝|タイムレース(\d+)組)",heads[0])
    if not m:
        raise ValueError("Historical JAIC distance mismatch")
    heat=int(m[3]) if m[3] else None
    labels=["順位","ORD.","No.","氏名","所属","記録","コメント"]
    tables=[]
    for ti, table in enumerate(doc.xpath("//table"),1):
        for header in (table.xpath("./th"),table.xpath("./tr[1]/th")):
            if [_text(cell)for cell in header]==labels and header[3].get("colspan")=="2":
                tables.append((ti,table));break
    if len(tables)!=1:
        raise ValueError("Historical JAIC result header not unique")
    ti,table=tables[0]
    for ri,tr in enumerate(table.xpath("./tr"),1):
        cc=_cells(tr)
        if len(cc)!=8 or tr.xpath(".//th|.//img|.//table"):
            continue
        rank,bib,n,team,time,comment=(_text(cc[k]) for k in (0,2,3,5,6,7))
        if not rank.isdecimal() or not bib.isdecimal() or any(v not in {"PB","SB","GR","NGR","NR","NUR","NJR","NCR","Q","q"} for v in comment.split()):
            continue
        for result in finish(entry["event"],ti,ri,n,_lines(cc[5])[0],time,rank,heat=heat,scope="group" if (heat or m[1]) else "overall",phase="timed-final" if heat else "final"):
            yield dict(result,bib=bib)



def six_main(page,number):
    text=page.get_textpage()
    try:
        lines=[norm(x)for x in text.get_text_bounded().splitlines()]
    finally:
        text.close()
    header="レーン ナンバー 氏 名 フリガナ 所 属 学年 登録 PB 順位 ナンバー 氏 名 所 属 記 録 得点"
    if header not in lines or not {"決 勝 15:00","5000m"}.issubset(lines):
        raise ValueError("Six-university track event not bound")
    for n,s in enumerate(lines[lines.index(header)+1:],lines.index(header)+2):
        m=re.fullmatch(r".+?(?:\d{2}分[0-5]\d秒\d{2}|--|-) (\d+) (\d+) (.+?) (\S+) (\d{2})分([0-5]\d)秒(\d{2})(?: (?:NGR|\d+))*",s)
        if m and not _FLAG.search(m[0]):
            yield _row(m[3],m[4],f"{m[5]}:{m[6]}.{m[7]}",m[1],None,f"page/{number}/line/{n}",bib=m[2])
