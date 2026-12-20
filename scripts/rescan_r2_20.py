"""Read pinned 2020 Juntendo finish cells and JAIC men's result tables."""

import re
from lxml import html
import pypdfium2 as pdf

if __package__:
    from .performance_html import _cells, _decode, _lines, _rows, _text
    from .rescan_track import _norm, _row, _FLAG
    from .rescan_track20 import _accept, _finish_fields, SHOES, TIME
    from .rescan_track21 import physical
else:
    from performance_html import _cells, _decode, _lines, _rows, _text
    from rescan_track import _norm, _row, _FLAG
    from rescan_track20 import _accept, _finish_fields, SHOES, TIME
    from rescan_track21 import physical

def jaic(data, entry, held):
    doc = html.fromstring(_decode(data))
    headings = [_text(x) for x in doc.xpath("//h1|//title")]
    event = entry["event"]
    expected = r"男子(?P<division>[12]部|一般・大学・高校)? "+event+r" (?:(?:タイムレース)?(?P<heat>[1-9][0-9]*)組|決勝)"
    bound = re.fullmatch(expected, headings[0]) if len(headings) == 2 and headings[0] == headings[1] else None
    if not bound:
        raise ValueError("Unbound JAIC division, event or heat")
    dates = {(int(a), int(b), int(c)) for a,b,c in re.findall(r"(2020)年 ?(\d{1,2})月 ?(\d{1,2})日", _text(doc))}
    day = tuple(map(int,entry["date"].split("-")))
    qualifier = (entry["date"] == "2020-09-17" and entry["url"] ==
                 "https://gold.jaic.org/jaic/icaak/record/2020/ISE/rel001.html" and
                 "2020/09/17" in _text(doc) and "第52回全日本大学駅伝" in _text(doc))
    if day not in dates and not qualifier:
        raise ValueError(f"Unbound JAIC result date {dates}")
    table = doc.xpath("//table")[1]
    if [_text(c) for c in table.xpath("./th")] != ["順位","ORD.","No.","氏名","所属","記録","コメント"]:
        raise ValueError("Unexpected 2020 JAIC ranked table")
    heat = int(bound["heat"]) if bound["heat"] else None
    for idx,tr in enumerate(_rows(table),1):
        cells = _cells(tr)
        if len(cells) != 8:
            raise ValueError("Unexpected JAIC row width")
        rank,_,bib,name,_,team,mark,note = map(_text,cells)
        if not rank.isdecimal() or not re.fullmatch(TIME,mark):
            continue
        loc=f"table/2/row/{idx}"
        parts=[x for x in _lines(cells[5]) if x]
        if not parts or tr.xpath(".//img"):
            held.append(dict(locator=loc,name=name,team=team,time=mark,printed=team,reason="unreadable_finish_fields"))
            continue
        name=re.sub(r"\s*\((?:[MBD]?\d{1,2})\)$","",name)
        team=parts[0]
        row = _row(name,team,mark,rank,heat,loc,bib=bib)
        if bound["division"] and not heat:
            row["rank_scope"]="group"
        if _FLAG.search(note) and not SHOES.search(note):
            continue
        row = _accept(row,note,held," ".join(map(_text,cells)))
        if row:
            yield row

def juntendo(data, entry, held):
    doc=pdf.PdfDocument(data)
    when=tuple(map(int,entry["date"].split("-")[1:]))
    try:
        for pn in entry["pages"]:
            page=doc[pn-1]
            try:
                whole,columns=physical(page,"順位 ORD")
                lines=list(map(_norm,whole.splitlines()))
                dates={(int(a),int(b)) for a,b in re.findall(r"(\d{1,2})月(\d{1,2})日", " ".join(lines[:5]))}
                if lines[0]!="M-"+entry["event"] or when not in dates:
                    raise ValueError("Juntendo page/event/date mismatch")
                m=next((m for line in lines[:8] if (m:=re.match(r"^([1-9]\d*)組(?: ([1-9]\d*)組| タイムレース上位8位)$",line))),None)
                if not m:
                    raise ValueError("Juntendo requires a printed heat caption")
                heats=[int(m[1]),int(m[2])] if m[2] else [int(m[1])]
                if not m[2]:
                    t=page.get_textpage()
                    try:
                        pos=t.search("タイムレース上位8位").get_next()
                        if not pos or t.get_charbox(pos[0])[0]<page.get_width()*0.45:
                            raise ValueError("Cannot isolate Juntendo official heat from top eight")
                        columns=[t.get_text_bounded(right=t.get_charbox(pos[0])[0]-2)]
                    finally:
                        t.close()
                if len(heats)!=len(columns):
                    raise ValueError("Unexpected Juntendo columns")
                for c,(heat,column) in enumerate(zip(heats,columns),1):
                    for idx,line in enumerate(map(_norm,column.splitlines()),1):
                        if not re.match(r"^[1-9]\d*\s",line) or not re.search(TIME,line):
                            continue
                        loc=f"page/{pn}/column/{c}/line/{idx}"
                        match=re.fullmatch(r"([1-9]\d*) +\d+ +(\d+) +(.+?) +("+TIME+r")(.*)",line)
                        fields=_finish_fields(match[3]) if match else None
                        if not fields:
                            held.append(dict(locator=loc,reason="unreadable_finish_fields",printed=line))
                            continue
                        if _FLAG.search(match[5]) and not SHOES.search(match[5]):
                            continue
                        row=_row(*fields,match[4],match[1],heat,loc,bib=match[2])
                        row=_accept(row,match[5],held,line)
                        if row:
                            yield row
            finally:
                page.close()
    finally:
        doc.close()

def parse(data, entry, held=None):
    problems=[] if held is None else held
    if entry["layout"]=="rescan-2020-r2-jaic":
        yield from jaic(data,entry,problems)
    elif entry["layout"]=="rescan-2020-r2-juntendo":
        yield from juntendo(data,entry,problems)
    else:
        raise ValueError("Unapproved 2020 result layout")
