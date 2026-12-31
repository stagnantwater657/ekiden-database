"""Replay selected 2020 men's track partitions using frozen catalogue metadata."""
import hashlib
import re

import pypdfium2 as pdf

if __package__:
    from .rescan_track import _FLAG, _norm, _row, _split_rank
    from .rescan_track21 import physical
else:
    from rescan_track import _FLAG, _norm, _row, _split_rank
    from rescan_track21 import physical

TIME = r"\d{2}:[0-5]\d\.\d{2}"
SHOES = re.compile(r"(?<![A-Z])TR ?5(?![0-9])|靴底厚規定外|規格外")
ALLOWED = re.compile(r"(?: (?:PB|SB|NJR|NUR|GR|NR|NGR|日本新|大会新|大会新記録|手動))*")
DATE_CORRECTION = "https://www.waseda.jp/inst/athletic/news/2020/10/15/15427/"


def _finish_fields(fields):
    with_grade = re.fullmatch(r"(.+?) ?\([MDB]?\d{1,2}(?:年)?\) (.+)", fields)
    if with_grade:
        return with_grade.groups()
    native = re.fullmatch(r"([^\d() A-Za-z]+ [^\d() A-Za-z]+) (.+)", fields)
    return native.groups() if native else None


def _accept(row, note, failures, printed):
    note=note.strip()
    if not note or ALLOWED.fullmatch(" "+note):
        return row
    failures.append(dict(row, reason="footwear_note" if SHOES.search(note) else "unreviewed_result_note",
                         original_note=note.strip(), printed=printed))
    return None


def _regular(page, number, e, failures, state):
    whole, cols = physical(page, "Place ORD BIB")
    if "Place ORD BIB" not in whole:
        whole, cols = physical(page, "順位 ORD")
    lines = list(map(_norm, whole.splitlines()))
    heading = lines[0]
    state["continued"]=False
    event, layout = e["event"], e["layout"]
    if layout in ("rescan-track20-shibetsu", "rescan-track20-abashiri"):
        marker = re.fullmatch(r"(?:男子)?" + event + r"([A-E]) Men" + event + r"\1|Men" + event + r"([A-E])", heading)
        if not marker:
            raise ValueError(f"Unexpected Hokuren header {heading}")
        heats = [ord(marker[1] or marker[2])-64]
    else:
        if not re.fullmatch(r"(?:(?:一般|トラックゲームズ)?男子 ?|Men's )"+event,heading, re.I):
            raise ValueError(f"Unexpected fixture header {heading}")
        heats = []
        for line in lines[:15]:
            if re.fullmatch(r"(?:\d+組)(?: \d+組)?|Heat *\d+(?: Heat *\d+)?", line):
                heats.extend(int(x) for x in re.findall(r"\d+", line))
        if layout=="rescan-track20-nssu":
            if "タイムレース上位8位" in " ".join(lines[:8]):
                if number!=6 or not e["meet_name"].startswith("第280回"):
                    raise ValueError("Unreviewed mixed heat/aggregate page")
                # Physical x-boundary between result heat and aggregate on page 6.
                cols=[page.get_textpage().get_text_bounded(right=298)]
                heats=[3]
            elif heats:
                state["heats"]=heats
                state["cut"]=300 if e["meet_name"].startswith("第281回") else 301
            elif not any("順位 ORD" in line for line in lines):
                if "heats" not in state:
                    raise ValueError("Missing preceding heats")
                heats=state["heats"]
                if len(heats)==2:
                    t=page.get_textpage()
                    try:
                        cols=[t.get_text_bounded(right=state["cut"]),t.get_text_bounded(left=state["cut"])]
                    finally:
                        t.close()
                state["continued"]=True
        heats = heats or [None]
    if len(heats) != len(cols):
        raise ValueError(f"Unexpected heat columns {number} {heats} {len(cols)}")
    month,day=map(int,e["date"][5:].split("-"))
    expected={(month, day)}
    if e["meet_name"].startswith("第7回早稲田") and e["date"]=="2020-10-11":
        expected={(10,10)}
    observed={(int(a),int(b)) for a,b in re.findall(r"(\d{1,2})月(\d{1,2})日 \d{1,2}:", " ".join(lines[:7]))}
    if observed != expected:
        raise ValueError(f"Unbound race date {observed}, expected {expected}")
    for c, (col, heat) in enumerate(zip(cols,heats), 1):
        active=state["continued"]
        text=list(map(_norm,col.splitlines()))
        if len(cols)==1:
            _split_rank(page, text)
        for n,line in enumerate(text,1):
            if re.fullmatch(r"Place ORD BIB Name Team Result Remark|順位 ORD (?:ナンバー|No\.) 氏名 所属 記録 コメント",line):
                active=True
                continue
            if line.startswith(("ラップ表","Lap ")):
                break
            if not active or not re.match(r"^\d+ ",line) or not re.search(TIME,line):
                continue
            loc=f"page/{number}/column/{c}/line/{n}"
            # One extracted line spans two ranked rows. The fifth runner
            # represents a company. Keep only the sixth-ranked university row.
            if (e["sha256"] == "42ebc74f4fda78e1fcb62524ed3bf3cd54729549e6454590da894efcfaa7700e"
                    and loc == "page/35/column/1/line/17"):
                prefix = "5 14 2053 イエゴ エバンス サンベルクス 13:33.99 "
                if line != prefix + "6 8 3514 ジェームズ ブヌカ 駿河台大学 13:35.38" or heat != 19:
                    raise ValueError("Unexpected joined NSSU finish")
                line = line[len(prefix):]
            m=re.fullmatch(r"(\d+) \d+ (\d+) (.+) ("+TIME+r")(.*)",line)
            fields = _finish_fields(m[3]) if m else None
            if m and not fields and e["layout"] == "rescan-track20-nssu":
                # Two Shinshu graduate athletes are printed with a bare (M).
                graduate = re.fullmatch(r"(坪井 響己|野部 勇貴)\(M\) (信州大学)", m[3])
                if graduate:
                    fields = graduate.groups()
            if not fields:
                failures.append({"locator":loc,"reason":"unreadable_finish_fields","printed":line})
                continue
            row=_row(*fields,m[4],m[1],heat,loc,bib=m[2])
            if (_FLAG.search(line) and not SHOES.search(line)):
                failures.append(dict(row,reason="non_official_finish",printed=line))
                continue
            row=_accept(row,m[5],failures,line)
            if row:
                yield row


def _labels(labels):
    native=re.fullmatch(r"(.+?[^\x00-\x7f]) +[A-Za-z][A-Za-z .,'-]*",labels)
    if native:
        return native[1]
    terms=labels.split()
    n=len(terms)//2
    if n and len(terms)==n*2 and [s.casefold() for s in terms[:n]]==[s.casefold() for s in terms[n:]]:
        return " ".join(terms[:n])
    return None


def _july_results(page, number, entry, problems):
    lines=list(map(_norm,page.get_textpage().get_text_bounded().splitlines()))
    e=entry["event"]
    date=entry["date"]
    gate=None
    if date=="2020-07-08":
        gate=re.match(r"男子(?: 男子)?Men ?"+e+r" ?([A-E])(?: |$)",lines[0])
    if date=="2020-07-18":
        gate=next((m for line in lines if (m:=re.fullmatch(r"男子/M "+e+r"([A-E])? リザルト",line))),None)
        if "開催日. 2020年7月18日" not in lines:
            raise ValueError("Chitose date missing")
    if not gate:
        raise ValueError("Hokuren event/heat mismatch")
    heat=ord(gate[1])-64 if gate[1] else None
    if date=="2020-07-08" and "Amended" not in lines[0]:
        blocks=[]
        for n,line in enumerate(lines[1:],2):
            if re.match(r"^\d+\[",line):
                blocks.append([n,line])
            elif blocks:
                blocks[-1][1]+=" "+line
    else:
        blocks=list(enumerate(lines[1:],2))
    for line_no,line in blocks:
        if not re.search(r"\d{2}[:.][0-5]\d\.\d{2}",line) or not re.match(r"^\d+",line):
            continue
        loc=f"page/{number}/line/{line_no}"
        name=None
        if date=="2020-07-18":
            m=re.fullmatch(r"\d+ (\d+) (.+?) \d{4}/\d{1,2}/\d{1,2} *\( (.+?) \S+ [A-Z]{3} \) (\d+) \) (\d{2})\.([0-5]\d\.\d{2})\*?(.*)",line)
            if m:
                name=_labels(m[2]); bib,team,rank,time,note=m[1],m[3],m[4],f"{m[5]}:{m[6]}",m[7]
        elif "Amended" in lines[0]:
            m=re.fullmatch(r"(\d+) (\d+) \d+ ("+TIME+r") (.+) ([A-Z][A-Za-z]+ [A-Za-z][A-Za-z]+) (\S+) \S+(?:JPN|KEN|ETH)",line)
            if m:
                labels=m[4]+" "+m[5]
                name=_labels(labels); bib,team,rank,time,note=m[2],m[6],m[1],m[3],""
        else:
            m=re.fullmatch(r"(\d+)\[ *\d+\] *(\d+) (.+?) *\(([^()]+?)・[^()]*[A-Z]{3}\) *("+TIME+r")(.*)",line)
            if m:
                label=re.fullmatch(r"[A-Za-z][A-Za-z .,'-]* +([^\x00-\x7f].*?)(?:\d{2})?",m[3])
                # Foreign athlete names do not have an unambiguous separator
                # in these signed sheets. Preserve the original line for review.
                name=label[1].strip() if label else None
                bib,team,rank,time,note=m[2],m[4],m[1],m[5],m[6]
        if not name or (_FLAG.search(line) and not SHOES.search(line)):
            problems.append({"locator":loc,"reason":"unreadable_finish_fields","printed":line})
            continue
        row=_accept(_row(name,team,time,rank,heat,loc,bib=bib),note,problems,line)
        if row:
            yield row



def _osaka(data, entry, problems):
    from lxml import html
    h=html.fromstring(data.decode("cp932"))
    plain=lambda n:_norm(n.text_content())
    headlines=h.xpath("//h1")
    if len(headlines)!=1 or plain(headlines[0])!="男子 5000m タイムレース総合結果" or entry["event"]!="5000m":
        raise ValueError("Osaka event heading mismatch")
    if entry["date"]!="2020-12-12" or "2020年12月12日" not in plain(h):
        raise ValueError("Osaka date mismatch")
    tables=h.xpath("//table")
    if len(tables)!=2:
        raise ValueError("Unreviewed Osaka tables")
    for n,tr in enumerate(tables[1].xpath(".//tr"),1):
        cells=tr.xpath("./td")
        if len(cells)!=10:
            if tr.xpath("./th"):
                continue
            raise ValueError(f"Unexpected Osaka table row {n}")
        rank,order,bib,name,reading,aff,mark,note,heat,place=map(plain,cells)
        if not re.fullmatch(TIME,mark):
            continue
        locator=f"table/2/row/{n}"
        team=_norm(cells[5].xpath("string(./br/following-sibling::text()[1])"))
        heat_match=re.fullmatch(r"([1-9]\d*)組",heat)
        rank_match=re.fullmatch(r"([1-9]\d*)着",place)
        if not (team and heat_match and rank_match):
            problems.append(dict(locator=locator,reason="unreadable_finish_fields",printed=" | ".join(map(plain,cells))))
            continue
        row=_accept(_row(name,team,mark,rank_match[1],int(heat_match[1]),locator,bib=bib),
                    " "+note if note else "",problems," | ".join(map(plain,cells)))
        if row:
            yield row



# Pinned line ranges for compact regional federation result grids, after the
# page's date/race label. Each range fixes the heat and first printed position.
MIYAZAKI = {
    ("ed9be9fbc02306bad451071a2272c1a14130e4300eaa1d3d83b74ffefbc6ebde",2): [(4,4,1,1)],
    ("08b7eddd40b6e93336f9b287ab7eb5b35dcc9fd98ef0c190aeabef3955d93b37",3): [(19,21,1,1),(22,24,2,1)],
    ("08b7eddd40b6e93336f9b287ab7eb5b35dcc9fd98ef0c190aeabef3955d93b37",4): [(10,10,2,21),(11,13,3,1)],
    ("d16bb59032b4791e577f9a1602731e0e0cc658d2eea4fcaa01450d931ab9810a",2): [(20,22,1,1),(23,25,2,1),(26,28,3,1)],
    ("d16bb59032b4791e577f9a1602731e0e0cc658d2eea4fcaa01450d931ab9810a",3): [(4,4,3,21)],
    ("1931f7cb9d5777a476601ed24df5051dca7affbeefb0c9d4642e99d4feafcee1",1): [(10,12,1,1),(13,15,2,1),(16,18,3,1),(19,21,4,1)],
}


def _miyazaki(page, number, entry, problems):
    lines=list(map(_norm,page.get_textpage().get_text_bounded().splitlines()))
    required_day=f"{int(entry['date'][5:7])}/{entry['date'][8:]}"
    if "男子・決勝" not in lines[1]:
        raise ValueError("Miyazaki men's results heading mismatch")
    for a,b,heat,position in MIYAZAKI[(entry["sha256"],number)]:
        for n in range(a,b+1):
            line=lines[n-1]
            if n==a:
                if re.match(r"^\d{1,2}/",line):
                    m=re.match(r"^"+required_day+r" (?:\S*男子 ?)?"+entry["event"]+r" "+str(heat)+r" ",line)
                    if not m:
                        raise ValueError(f"Unexpected Miyazaki race entry {number}:{n}")
                    line=line[m.end():]
                else:
                    if not line.startswith(str(heat)+" 1 "):
                        raise ValueError(f"Missing Miyazaki heat start {number}:{n}")
                    line=line[len(str(heat))+1:]
            start=0
            slot=0
            for finish in re.finditer(r"(\d\d)'([0-5]\d)\"(\d\d)(?: ?(規格外))?",line):
                slot+=1
                before=line[start:finish.start()].strip()
                m=re.fullmatch(r"(\d+) (.+)",before)
                loc=f"page/{number}/line/{n}/slot/{slot}"
                if not m or int(m[1])!=position:
                    raise ValueError(f"Miyazaki rank disagreement {loc} expected {position}")
                position+=1
                fields=m[2]
                combined_team="ユニバーサル フィールド"
                if fields.endswith(" "+combined_team):
                    f=(fields.removesuffix(" "+combined_team),combined_team)
                else:
                    f=_finish_fields(fields) or (tuple(fields.rsplit(" ",1)) if " " in fields else None)
                if not f:
                    problems.append(dict(locator=loc,reason="unreadable_finish_fields",printed=before+" "+finish[0]))
                else:
                    note=" "+finish[4] if finish[4] else ""
                    row=_accept(_row(*f,f"{finish[1]}:{finish[2]}.{finish[3]}",m[1], None if entry["event"]=="10000m" else heat,loc),
                                note,problems,before+" "+finish[0])
                    if row:
                        yield row
                start=finish.end()
            if not slot:
                raise ValueError(f"Missing Miyazaki finish grid {number}:{n}")


def _iwate(page, number, entry, problems):
    lines=list(map(_norm,page.get_textpage().get_text_bounded().splitlines()))
    h=re.fullmatch(r"男子\d[A-E][12]? "+entry["event"]+r" 決勝",lines[0])
    heat={5:1,6:2,7:3,8:4,9:5,10:6,11:1}.get(number)
    if not h or not heat:
        raise ValueError("Iwate men's result header mismatch")
    sections=[]
    for n,s in enumerate(lines[1:],2):
        if re.match(r"^\d+ *\[ *\d+\] *\d+",s):
            sections.append([n,s])
        elif sections:
            sections[-1][1]+=" "+s
    for n, s in sections:
        if not re.search(TIME,s):
            continue
        loc=f"page/{number}/line/{n}"
        m=re.fullmatch(r"(\d+) *\[ *\d+\] *(\d+) *(.*?) *\(([^()]*)\) *("+TIME+r")(.*)",s)
        if m:
            # Birth/grade and reading precede the official written name.
            label=re.sub(r" +(?:[MDB]?\d{1,2})$", "", m[3]).strip()
            words=label.split()
            while words and re.fullmatch(r"[ァ-ヿ・ー]+",words[0]):
                words.pop(0)
            team=m[4].split("・")[0].strip()
            if not words:
                # The printed name repeats the katakana reading for some
                # foreign names. Two identical halves prove the boundary.
                parts=label.split()
                half=len(parts)//2
                if half and len(parts)==half*2 and parts[:half]==parts[half:]:
                    words=parts[half:]
            if words and team and len(words)<=3:
                # Unranked DNS rows start with bracketed bib order.
                note=m[6].split("[",1)[0]
                row=_accept(_row(" ".join(words),team,m[5],m[1],heat,loc,bib=m[2]),note,problems,s)
                if row:
                    yield row
                continue
        problems.append(dict(locator=loc,reason="unreadable_finish_fields",printed=s))


def rows(data, entry, failures):
    if hashlib.sha256(data).hexdigest()!=entry["sha256"]:
        raise ValueError("Frozen 2020 source hash mismatch")
    if entry["layout"]=="rescan-track20-osaka":
        yield from _osaka(data,entry,failures)
        return
    doc=pdf.PdfDocument(data)
    try:
        state={}
        for number in entry["pages"]:
            page=doc[number-1]
            try:
                if entry["layout"]=="rescan-track20-miyazaki":
                    yield from _miyazaki(page,number,entry,failures)
                elif entry["layout"]=="rescan-track20-iwate":
                    yield from _iwate(page,number,entry,failures)
                elif entry["layout"]=="rescan-track20-hokuren":
                    yield from _july_results(page,number,entry,failures)
                elif entry["layout"] in {"rescan-track20-waseda","rescan-track20-shibetsu","rescan-track20-abashiri",
                                         "rescan-track20-nssu"}:
                    yield from _regular(page,number,entry,failures,state)
                else:
                    raise ValueError("Unreviewed 2020 track layout")
            finally:
                page.close()
    finally:
        doc.close()


def parse(data, entry):
    yield from rows(data,entry,[])
