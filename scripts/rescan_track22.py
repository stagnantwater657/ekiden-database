"""Reviewed 2022 men's track PDF result layouts."""
import hashlib
import re
import pypdfium2 as pdf
if __package__:
    from .rescan_track import _FLAG, _TIME, _norm, _row, _text, _bracket, _national
else:
    from rescan_track import _FLAG, _TIME, _norm, _row, _text, _bracket, _national


# Explicit men's heat numbers from HIU’s published timetables, mapped to the archived result SHA.
HIU_HEATS = {
    ('f0e88ad943c68e80afa3b903669e6f09b21ba6825584e82c15180fe5b3934bbb', '5000m'): (1, 3, 4, 6, 7, 8),
    ('f0e88ad943c68e80afa3b903669e6f09b21ba6825584e82c15180fe5b3934bbb', '10000m'): (1, 2, 3),
    ('a9d023e3175ce247f6f5c090d07cc7272a310966930c5630906b66a0219695d4', '5000m'): (2, 3, 4, 5, 6, 7),
    ('a9d023e3175ce247f6f5c090d07cc7272a310966930c5630906b66a0219695d4', '10000m'): (1, 2),
    ('8c0cda23d67d7daa98c53e00f20bb239b3a1c68246845307304419010ba1684f', '5000m'): (2, 3, 4, 5, 6, 7),
    ('8c0cda23d67d7daa98c53e00f20bb239b3a1c68246845307304419010ba1684f', '10000m'): (1,),
    ('6a21e27483dec08de1d91f196cc7f2098c0f5dfec7a6af6dd6483ff70fb3a971', '5000m'): (2, 3, 4, 5, 6, 7, 8, 9, 10),
    ('6a21e27483dec08de1d91f196cc7f2098c0f5dfec7a6af6dd6483ff70fb3a971', '10000m'): (1,),
    ('dd8214d35b60c8db405f12d5f019223a69f8e796ecfc4069f849a18745405583', '5000m'): (1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13),
    ('73d2e1990d059a7efc01221cb255dce1b1e0e0a3cb92928fa53948def81c5d11', '5000m'): (1, 2, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14),
    ('73d2e1990d059a7efc01221cb255dce1b1e0e0a3cb92928fa53948def81c5d11', '10000m'): (1, 2, 3, 5, 6),
    ('93077dc430cc7c029cf580f3bf38d741e9926147dd71965ad442136246ebd39b', '5000m'): (1, 2, 3, 5, 6, 7, 8, 9),
    ('93077dc430cc7c029cf580f3bf38d741e9926147dd71965ad442136246ebd39b', '10000m'): (1, 2),
    ('061baa4a9724fce0392981d174db0186c331e0790f8e456d02a8c7b985667205', '10000m'): (1, 2, 3, 4, 5, 6, 11, 10, 9, 8, 7),
    ('061baa4a9724fce0392981d174db0186c331e0790f8e456d02a8c7b985667205', '5000m'): (1, 2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 26, 25, 24, 23, 22),
}

def table_columns(page, full):
    tp=page.get_textpage()
    try:
        search=tp.search("順位" if "順位 ORD ナンバー" in _norm(full) else "Place")
        positions=[]
        while hit:=search.get_next():
            start=hit[0]
            if re.match(r"(?:Place\s+(?:ORD|Ord|Name)|順位\s*ORD\s*ナンバー)",_norm(tp.get_text_range(start,30))):
                positions.append(tp.get_charbox(start)[0])
        cuts=sorted(set(round(x,1) for x in positions))
        if len(cuts)==2 and cuts[1]-cuts[0]>100:
            cut=cuts[1]-4
            return [tp.get_text_bounded(right=cut),tp.get_text_bounded(left=cut)]
        if len(cuts)==1:
            return [full]
        return []
    finally:
        tp.close()

def positions(raw):
    return [(i,_norm(s)) for i,s in enumerate(raw.splitlines(),1) if _norm(s)]

def japanese_results(pairs,number,column,event,*,kind):
    heat=None
    enabled=False
    pending=None
    for n,s in pairs:
        if re.match(r"^Heat\s*(\d+)\b",s):
            x=re.match(r"^Heat\s*(\d+)\b",s)
            heat=int(x[1])
        if heading:=re.fullmatch(r"(\d+) *組",s):
            heat=int(heading[1])
        if re.search(r"総合|Summary",s) and not re.search(_TIME,s):
            break
        if re.match(r"(?:Place (?:ORD BIB |Name |ORD BIB Name )|順位 ORD ナンバー)",s):
            enabled=True
            header=s.replace("ナンバー","BIB")
        if not enabled or _FLAG.search(s):
            continue
        if kind=="waseda" and "BIB" in header and re.fullmatch(r"\d+ \d+ \d+",s):
            pending=s
            continue
        if pending and re.match(r".+? *\( *[DM]?\d+ *\) .*"+_TIME,s):
            s=pending+" "+s
            pending=None
        stem=r"(\d+) "
        tail=r"("+_TIME+r")(?: (?:PB|SB|GR|NGR|NUR|NCR|=GR|Q|q|大会新記録))?"
        prefix=r"(\d+) \d+ (\d+) " if "BIB" in header else stem
        if kind in ("waseda","jaaf"):
            body=r"([^()]+?)(?:\((?: *[DM高]?[0-9]{1,2} *)\))? (.+?) "
            body_with_grade=r"([^()]+?)\((?: *[DM高]?[0-9]{1,2} *)\) (.+?) "
        else:
            body=r"(.+?) ([^:() ]+) "
            body_with_grade=r"(.+?)\([DM高]?[0-9]{1,2}\) (.+?) "
        m=re.fullmatch(prefix+body_with_grade+tail,s) or re.fullmatch(prefix+body+tail,s)
        if m:
            rank,*fields=m.groups()
            bib=fields.pop(0) if "BIB" in header else None
            name,team,mark=fields
            if re.search(r"[\d:()]",name) or not team:continue
            yield _row(name,team,mark,rank,heat,f"page/{number}/column/{column}/line/{n}",bib=bib)

def bracket_series(pages,entry,k):
    target=entry["event"]
    active=False
    heat=None
    for pg,full in pages:
        for i,s in positions(full):
            if re.match(r"^(?:男子|女子|男女|第\d+回)\s+\d+m",s):
                active=bool(re.match(r"^(?:男子|第\d+回)\s+"+target+r"(?: |$)",s)) and "非公認" not in s and "参考" not in s
                heat=None
                if k=="hiu" and active and s.endswith(" 決勝") and HIU_HEATS.get((entry["sha256"],target))==(1,):heat=1
            if not active:continue
            h=re.match(r"^【 *(\d+) *組】 *(.*)",s)
            if h:
                heat=int(h[1])
                s=h[2]
            if k=="hiu" and heat not in HIU_HEATS.get((entry["sha256"],target),()):continue
            if not s or _FLAG.search(s):
                continue
            m=re.fullmatch(r"(\d+) *\[ *(\d+)\] *([^()]+?) *\(([^()]+)\) *("+_TIME+r")(?: *(?:PB|SB|GR|NGR|NUR|NCR))?",s)
            if not m:continue
            name=m[3]
            bib=m[2]
            if k in ("hiu","kizuna"):
                id_match=re.match(r"^(\d+) *([^\d].*)$",name)
                if id_match:
                    bib=id_match[1]
                    name=id_match[2]
                elif k=="hiu":
                    continue
            name=re.sub(r" *(?:[MBD]|高)?\d+$","",name).strip()
            team=m[4].rsplit("・",1)[0].strip()
            if name and team and not re.match(r"^\d",name):
                yield _row(name,team,m[5],m[1],heat,f"page/{pg}/line/{i}",bib=bib)

def pair_rows(pairs,page,event,layout):
    heat=None
    for j,(i,s) in enumerate(pairs[:-1]):
        if "タイムレース総合" in s or "Summary" in s:break
        h=re.match(r"^(?:Heat\s+([1-9]\d*)|([1-9]\d*)組)(?:\b|ORD)",s)
        if h:heat=int(h[1] or h[2])
        a=re.fullmatch(r"(\d+) \d+ (\d+) (.+?)(?: *\([MDB]?\d+\))?",s)
        idx,next_line=pairs[j+1]
        if not a or _FLAG.search(s+" "+next_line):
            continue
        b=re.fullmatch(r"[A-Za-zÀ-ž.'’ \-]+\s*\(\d\d\) *(.*?) *・(?:[A-Za-z]+|[^\d:]+) *("+_TIME+r")(?: *(?:PB|SB|GR|NGR|NR|NCR|UR|NUR))?",next_line)
        if b and a[3] and b[1]:
            yield _row(a[3],b[1],b[2],a[1],heat,f"page/{page}/line/{i}",bib=a[2])

def parse(data,entry):
    if hashlib.sha256(data).hexdigest()!=entry["sha256"]:raise ValueError("Wrong bytes")
    kind=entry["layout"].removeprefix("rescan-track-2022-")
    event=entry["event"]
    with pdf.PdfDocument(data) as doc:
        if kind in ("tokai","kizuna","hiu"):
            pages=[]
            for number in entry["pages"]:
                page=doc[number-1]
                pages.append((number,_text(page)[0]))
                page.close()
            yield from bracket_series(pages,entry,kind)
            return
        for number in entry["pages"]:
            page=doc[number-1]
            try:
                full=_text(page)[0]
                pairs=positions(full)
                if not pairs:continue
                title=pairs[0][1]
                if kind in ("nssu","waseda","jaaf"):
                    title_ok=(bool(re.fullmatch(r"(?:NCG)?男子 *"+event,title)) if kind=="nssu"
                              else bool(re.fullmatch(r"(?:M-|一般男子) *"+event,title)) if kind=="waseda"
                              else bool(re.fullmatch(r"(?:NCH|U20) (?:Men's "+event[:-1]+r"Metres|"+event[:-1]+"Metres Men)",title)))
                    if not title_ok:continue
                    if "Summary" in " ".join(s for i,s in pairs[:14]):continue
                    for j,col in enumerate(table_columns(page,full),1):
                        for row in japanese_results(positions(col),number,j,event,kind=kind):
                            if title.startswith("NCG"):row["variant"]="NCG"
                            if title.startswith("U20"):row["locator"]+="/group/U20"; row["rank_scope"]="group"; row["round"]="timed-final"
                            yield row
                elif kind=="setagaya":
                    g=[s for i,s in pairs[-6:] if re.search(r"男子 *"+event+r" +(\d+)組",s)]
                    if len(g)!=1 or pairs[0][1]!="順位 ナンバー 氏名 所属 登録陸協 時間":continue
                    group=int(re.search(r"(\d+)組",g[0])[1])
                    for i,s in pairs:
                        if _FLAG.search(s):continue
                        m=re.fullmatch(r"(\d+) (\d+) (\S+ \S+) (\S+) (?:北海道|東京都|\S+府|\S+県|学連) ("+_TIME+r")",s)
                        if m:yield _row(m[3],m[4],m[5],m[1],group,f"page/{number}/line/{i}",bib=m[2])
                elif kind=="march":
                    g=re.fullmatch(r"(\d+)組競技結果",title)
                    if not g or len(pairs)<2 or pairs[1][1]!="順位 ゼッケン 氏名 学年 所属 陸協 記録 備考":continue
                    for i,s in pairs[2:]:
                        if _FLAG.search(s):continue
                        m=re.fullmatch(r"(\d+) ([A-Z]\d+) (.+?) [1-4] (\S+大学) \S+ ("+_TIME+r")(?: *(?:PB|SB|GR|28分30秒切(?: \S+大新)?))?",s)
                        if m:yield _row(m[3],m[4],m[5],m[1],int(g[1]),f"page/{number}/line/{i}",bib=m[2])
                elif kind=="hokuren":
                    headings=[re.fullmatch(r"(?:くるるの杜 )?男子 "+event+r"([A-F])? リザルト",row)
                              for i,row in pairs]
                    headings=[heading for heading in headings if heading]
                    if len(headings)!=1:continue
                    group=headings[0][1]
                    for i,line in pairs:
                        if _FLAG.search(line):continue
                        result=re.fullmatch(r"\d+ (\d+) (.*?) *\( *([^()]+?) *\) .*?(\d+) (?:\) )?("+_TIME+r")(?: (?:PB|SB|GR|NGR|NR|NCR|UR|NUR))?",line)
                        if not result:continue
                        name,affiliate=result[2],result[3]
                        if " " not in affiliate:continue
                        team,region=affiliate.rsplit(" ",1)
                        if not team or not region or re.search(r"\d",region):continue
                        loc=f"page/{number}/line/{i}"
                        if group:loc+="/group/"+group
                        digit=ord(group)-ord("A")+1 if group else None
                        yield _row(name,team,result[5],result[4],digit,loc,bib=result[1])
                elif kind in ("hachioji","kyushu"):
                    if not re.match(r"^(?:男子|MEN) "+event+r"(?: |$)",title):continue
                    yield from pair_rows(pairs,number,event,kind)
            finally:
                page.close()
