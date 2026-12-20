"""Page-local decoding of reviewed 2023 road formats."""
import re
import unicodedata
if __package__:
    from .performance_documents import pdf_text, require
else:
    from performance_documents import pdf_text, require

CLOCK = r"[0-9]{1,2}:[0-5][0-9](?::[0-5][0-9])?"
JAPANESE_CLOCK = r"([0-9]{1,2})\s*時間\s*([0-5]?[0-9])\s*分\s*([0-5]?[0-9])\s*秒"
REJECT = re.compile(r"\b(?:DNF|DNS|DSQ|DQ|DNQ|PM|OPN?|OTL)\b|棄権|失格|欠場|未出走|途中退場|参考|非公認", re.I)
HEADINGS = {
    "student": ("順位ナンバーカード氏名所属",),
    "setagaya": ("世田谷246ハーフマラソン", "種目別順位【陸連登録男子】", "グロスタイムネットタイム"),
    "ageo": ("ハーフ大学生男子の部", "グロスタイム", "FINISH"),
    "marugame": ("第75回香川丸亀国際ハーフマラソン大会", "男子ハーフマラソン決勝", "所属団体名備考"),
    "osaka-half": ("大阪ハーフマラソン", "日本陸連登録の部男子", "陸協・所属団体名"),

    "osaka-full": ("大阪マラソン2023", "男子登録マラソン", "40kmRECORD"),
    "tokyo": ("TOKYOMARATHON2023", "MENEliteマラソン", "40kmRECORD"),
    "gifu": ("GifuHalfMarathon2023", "MenRegisteredDiv.HalfMarathon", "20kmRECORD"),
    "kanazawa": ("KanazawaMarathon2023", "所属団体/都道府県", "40km記録"),
    "nagano": ("総合男子Finish", "所属登録陸協名都道府県"),
    "tamana": ("玉名ハーフマラソン大会", "順位No氏名都道府県所属団体記録"),
    "fukuoka": ("FukuokaInternationalMarathon", "TimingMeasurement:TransponderGunTimeDec.3,2023"),
}
def university_label(s):
    return bool(re.fullmatch(r"\S+大(?:学|學|学校|院|学院|大院)?(?:二部|大学院|駅伝部|陸上(?:競技)?部)?",s))

def named(prefix):
    name, sep, school = prefix.rpartition(" ")
    return (name, school) if sep and university_label(school) else (None,None)

def line_result(layout, line, tail):
    m = re.fullmatch(r"([1-9][0-9]*) ([0-9]+) (.+)",line)
    if not m: return None
    rank,bib,body=m.groups()
    name=school=mark=None
    if layout in ("student","setagaya"):
        if layout == "student":
            if not re.search(JAPANESE_CLOCK,body) and tail and re.fullmatch(JAPANESE_CLOCK,tail[0]):
                body += " "+tail[0]
            student = re.fullmatch(r"(.+?)\s*"+JAPANESE_CLOCK,body)
            if student:
                name,school=named(student[1].rstrip())
                mark=f"{int(student[2])}:{int(student[3]):02}:{int(student[4]):02}"
                if name and school:return int(rank),bib,name,school,mark
            return None
        clocks = re.sub(JAPANESE_CLOCK,lambda x:f"{int(x[1])}:{int(x[2]):02}:{int(x[3]):02}",body)
        fields=clocks.split()
        count=1 if layout=="student" else 2
        if len(fields)>=2+count and all(re.fullmatch(CLOCK,v) for v in fields[-count:]):
            name,school=named(" ".join(fields[:-count]))
            mark=fields[-count]
    elif layout=="ageo":
        fields=body.split()
        if len(fields)>=13 and all(re.fullmatch(CLOCK,v) for v in fields[-11:]) and fields[-11]==fields[-2]:
            name,school=named(" ".join(fields[:-11]))
            mark=fields[-11]
    elif layout=="marugame":
        a=re.fullmatch(r"("+CLOCK+r") (.+?) [A-Z][a-zA-Z,.' -]* (?:.+?)[・･](\S+)(?: [A-Z][0-9A-Z]+)?",body)
        # Osaka-style club or region tokens must never be inferred from the athlete name.
        if a:
            mark,name,school=a.groups()
    elif layout=="osaka-half":

        a=re.fullmatch(r"(.+?) [A-Z][a-zA-Z,.' -]* [0-9]{2} (?:[^ ]+[・･])?(\S+) ("+CLOCK+r") (.+)",body)
        if a:
            name,school,_,remaining=a.groups()
            marks=re.findall(r"(?<![\d:(])"+CLOCK+r"(?![\d:)])",remaining)
            if len(marks)==5:mark=marks[-2]
    elif layout in ("gifu","tokyo","osaka-full"):
        fields=body.split()
        count=5 if layout=="gifu" else 10
        if fields and re.fullmatch(r"[A-Z][A-Z0-9]+",fields[-1]) and not re.fullmatch(CLOCK,fields[-1]):
            fields.pop()
        a=re.fullmatch(r"(.+?) ([^ ]+)[・･](\S+) \(.*",tail[0]) if tail else None
        if a and len(fields)>count and re.fullmatch(r"[A-Z]{3}",fields[-count-1]) and all(re.fullmatch(CLOCK,v) for v in fields[-count:]):
            name,_,school=a.groups()
            mark=fields[-1]
    elif layout=="kanazawa":
        fields=body.split()
        if len(fields)>=12 and all(re.fullmatch(CLOCK,v) for v in fields[-10:]):
            name,school=named(" ".join(fields[:-10]))
            mark=fields[-1]
    elif layout=="nagano":
        a=re.fullmatch(r"(.+?) [ァ-ヿ ]+ (\S+) \S+ \S+ ("+CLOCK+r")",body)
        if a:name,school,mark=a.groups()
    elif layout=="fukuoka" and len(tail)>=4:
        name=re.sub(r" \([0-9]{2}\)$","",body)
        a=re.fullmatch(r"(\S+) "+CLOCK,tail[1])
        finish=tail[3].split()
        if a and re.fullmatch(r"[A-Z]{3}\(.+\)",tail[2]) and len(finish)==9 and all(re.fullmatch(CLOCK,v) for v in finish):
            school=a[1]
            mark=finish[-1]
    if name and school and mark:
        return int(rank),bib,name,school,mark
    return None

def parsed_rows(text, layout, page, student_heading):
    lines=[" ".join(unicodedata.normalize("NFKC",s).split())for s in text.splitlines()]
    head="".join(lines[:30]+lines[-6:]).replace(" ","")
    if layout=="student" and student_heading:
        pass
    elif not all(part in head for part in HEADINGS[layout]):
        return
    for i,line in enumerate(lines):
        if REJECT.search(line): continue
        if layout=="tamana":
            a=re.fullmatch(r"([0-9]+) (.+?) ("+CLOCK+r")([1-9][0-9]*) (\S+[都道府県]) (\S+)",line)
            fields=(int(a[4]),a[1],a[2],a[6],a[3]) if a else None
        else:
            fields=line_result(layout,line,lines[i+1:i+5])
        if not fields:continue
        rank,bib,name,school,mark=fields
        if not university_label(school) or REJECT.search(name+" "+school) or not mark.strip("0:"):
            continue
        parts=list(map(int,mark.split(":")))
        if len(parts)==2:parts.insert(0,0)
        h,m,s=parts
        yield dict(name=name,team=school,rank=rank,bib=bib,time=f"{h}:{m:02}:{s:02}",
                   locator=f"page/{page}/line/{i+1}",rank_scope="group" if layout in ("setagaya","ageo","osaka-half") else "overall")

def parse(data,entry):
    layout=entry["layout"].removeprefix("rescan-road23-")
    require(layout in HEADINGS,"Unknown 2023 road layout")
    texts=pdf_text(data,entry["pages"])
    student_heading=layout=="student" and 1 in texts and HEADINGS["student"][0] in re.sub(r"\s","",unicodedata.normalize("NFKC",texts[1]))
    for page,text in texts.items():
        yield from parsed_rows(text,layout,page,student_heading)





