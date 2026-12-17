"""Re-read individually pinned Japanese university track PDF partitions.

PDFium page, text segment and line numbers are one-based.  A line number
for a wrapped result points at the athlete line.  A time in a header or
on a summary page is never used on its own as a result.
"""
import hashlib
import re
import unicodedata

# Keyed by file digest, event and exact page list. No athlete data here.
_REVIEWED = {
    ('98503d9201ee9345861975d97d288c0d6cdea1d12bc90df788d355382070c0d5', '5000m', (21,)):
        ('single', '2025-04-13', 'https://www.jaaf.or.jp/files/competition/document/1929-7.pdf', 1),
    ('6fae95c274567b58233b7889ca14ba5cd19244aad89dce4c24d40f20787d4bce', '10000m', (20,)):
        ('tokai', '2025-04-18', 'https://gold.jaic.org/jaic/tgrr/kiroku/2025/rs.pdf', 27),
    ('6fae95c274567b58233b7889ca14ba5cd19244aad89dce4c24d40f20787d4bce', '5000m', (19,)):
        ('tokai', '2025-04-20', 'https://gold.jaic.org/jaic/tgrr/kiroku/2025/rs.pdf', 49),
    ('d2415cf8449631604055e29d941fe2ffa4541cba5bdf4a559daf4c8cdb1a30f0', '5000m', (7,)):
        ('letter', '2025-04-29', 'https://www.jaaf.or.jp/files/competition/document/1937-7.pdf', 8),
    ('1ab68b93751177119e7d45d1992b8ce5610432f046a50a5af34e3c6781096bc8', '10000m', (1, 2)):
        ('hokushinetsu', '2025-07-05', 'https://hokusinetsugakuren.g2.xrea.com/pdf/dannsitaikouzenntaikekka.pdf', 67),
    ('5d7305e812581294d6d6cbb098c33d1f029a352e2fea6639e0463aeaf6b1cf76', '10000m', (1,)):
        ('hiroshima', '2025-09-23', 'https://www.hue.ac.jp/circle/taiku/rikujo/result/2025%28R07%29/20250923%E5%85%A8%E6%97%A5%E6%9C%AC%E5%A4%A7%E5%AD%A6%E9%A7%85%E4%BC%9D%E4%B8%AD%E5%9B%9B%E5%9B%BD%E4%BA%88%E9%81%B8%E4%BC%9A.pdf', 10),
    ('27c6764b021a69700d91a333b32427eae3c63e88fdc0a600d94c6bfbe07c7501', '5000m', (13,)):
        ('single', '2025-09-27', 'https://www.jaaf.or.jp/files/competition/document/1978-7.pdf', 9),
    ('6fb48be5109268640d47fc6fa82010c4bbc6b4a8b73737dbc2da8aabbc464126', '5000m', (7, 8, 9, 10)):
        ('setagaya', '2025-10-04', 'https://www.se-sports.or.jp/se-sports_wp/wp-content/themes/se-sports/__assets/static/pdf/event-setariku-result-2025-1.pdf', 40),
    ('6fb48be5109268640d47fc6fa82010c4bbc6b4a8b73737dbc2da8aabbc464126', '10000m', (12, 13, 14, 15)):
        ('setagaya', '2025-10-04', 'https://www.se-sports.or.jp/se-sports_wp/wp-content/themes/se-sports/__assets/static/pdf/event-setariku-result-2025-1.pdf', 88),
    ('7e8c71bf5d790bef59854454e3149401be2406c114de244f1ecd805a239b936d', '10000m', (7,)):
        ({(7, 'left', 45): (1, False)}, '2025-02-16', 'https://gold.jaic.org/jaic/tgrr/kiroku/2024/chokyori(2).pdf', 1),
    ('5ffa79c9a27b23daa1f8f54e53606ffa877f6a899c1d31f1f999b77efdc8ea82', '10000m', (22,)):
        ({(22, 'left', 5): (None, True), (22, 'left', 7): (None, True), (22, 'left', 15): (None, True), (22, 'left', 33): (None, True), (22, 'left', 37): (None, True), (22, 'left', 39): (None, True), (22, 'left', 43): (None, True)}, '2025-04-05', 'https://tgrr.jp/convention/2025/shunki/25shunki_result2.pdf', 7),
    ('5ffa79c9a27b23daa1f8f54e53606ffa877f6a899c1d31f1f999b77efdc8ea82', '5000m', (20, 21)):
        ({(20, 'left', 36): (1, False), (21, 'right', 37): (4, False), (21, 'right', 39): (4, False)}, '2025-04-06', 'https://tgrr.jp/convention/2025/shunki/25shunki_result2.pdf', 3),
    ('024560432d55a2f6732fa878437b9f6cd2cae1955bd7a24c6ede32e20e64ad95', '10000m', (20,)):
        ({(20, 'left', 16): (None, False)}, '2025-05-04', 'https://gold.jaic.org/jaic/tgrr/kiroku/2025/shunki_result.pdf', 1),
    ('024560432d55a2f6732fa878437b9f6cd2cae1955bd7a24c6ede32e20e64ad95', '5000m', (18,)):
        ({(18, 'left', 13): (1, False), (18, 'right', 51): (2, False), (18, 'right', 53): (2, False), (18, 'right', 55): (2, False), (18, 'right', 57): (2, False), (18, 'right', 59): (2, False)}, '2025-05-11', 'https://gold.jaic.org/jaic/tgrr/kiroku/2025/shunki_result.pdf', 6),
    ('67c6cafbc5885715eb83957cb2be78d74f3db3a93ae48db0fd421085e150085f', '5000m', (14, 15)):
        ({(14, 'left', 39): (1, False), (15, 'left', 9): (3, False), (15, 'left', 11): (3, False), (15, 'left', 13): (3, False), (15, 'left', 15): (3, False), (15, 'left', 17): (3, False), (15, 'left', 19): (3, False), (15, 'left', 21): (3, False), (15, 'left', 23): (3, False)}, '2025-05-11', 'https://gold.jaic.org/jaic/icalcs/info/2025/79chushiIC/79%20result.pdf', 9),
    ('b9880371a1fc6e102edc03711b39ca4643f630d835a4c4c7754a18b6ce41c350', '5000m', (13,)):
        ({(13, 'right', 61): (2, False), (13, 'right', 63): (2, False)}, '2025-05-16', 'https://kyu-athi.sakura.ne.jp/download/R7_%E4%B9%9D%E5%B7%9EIC_%E5%85%A8%E7%B5%90%E6%9E%9C.pdf', 2),
    ('b9880371a1fc6e102edc03711b39ca4643f630d835a4c4c7754a18b6ce41c350', '10000m', (15,)):
        ({(15, 'right', 35): (2, False), (15, 'right', 37): (2, False), (15, 'right', 39): (2, False), (15, 'right', 41): (2, False), (15, 'right', 43): (2, False), (15, 'right', 45): (2, False)}, '2025-05-18', 'https://kyu-athi.sakura.ne.jp/download/R7_%E4%B9%9D%E5%B7%9EIC_%E5%85%A8%E7%B5%90%E6%9E%9C.pdf', 6),
    ('4675ecfce967b26b7348243990aaa49303513e746e30763bf9ac7f89a135eb94', '10000m', (5,)):
        ({(5, 'right', 65): (4, False), (5, 'right', 67): (4, False)}, '2025-06-21', 'https://gold.jaic.org/jaic/tgrr/kiroku/2025/znrs.pdf', 2),
    ('1a00cfee3bf2a4481bc7731395ff6bba78ced6af0a2cbd14a922471da3a3345f', '5000m', (10,)):
        ({(10, 'left', 66): (1, False), (10, 'left', 68): (1, False)}, '2025-07-04', 'https://www.jaaf.or.jp/files/upload/202508/25_115843.pdf', 2),
    ('5ebde0be7505ca450ca35333b458c507e7626ddd7a3f6afadbdae8eedb427537', '5000m', (4,)):
        ({(4, 'left', 5): (None, True), (4, 'left', 7): (None, True), (4, 'left', 9): (None, True), (4, 'left', 11): (None, True)}, '2025-07-13', 'https://s3-ap-northeast-1.amazonaws.com/cs-park/files/waseda-ac/froala/bWFzdGVy-1-6888147b41190.pdf', 4),
    ('4595a0e7a19df98d2fbaba42931a2d6fc8713fc0cff9875746e64a4e4bccfd6f', '5000m', (17,)):
        ({(17, 'right', 51): (2, False)}, '2025-07-20', 'https://trackfield.kkse.jp/app/uploads/2025/06/8fc96d8a8ae3ad030c09b8f60e1c4992.pdf', 1),
    ('9297536acd1f85cee0d5ed269ac806c7b28a5141b8198a956ce861204d7adc85', '5000m', (16,)):
        ({(16, 'left', 56): (1, False)}, '2025-08-11', 'https://www.jaaf-chiba.jp/pages/main/taikai/2025/68th/result.pdf', 1),
    ('fe65285fc7770d195ca5102a01c5ae3827718b0ee2c8e03d3bdfd5c889e953e5', '10000m', (23,)):
        ({(23, 'right', 59): (2, False), (23, 'right', 61): (2, False), (23, 'right', 63): (2, False), (23, 'right', 65): (2, False)}, '2025-09-23', 'https://gold.jaic.org/jaic/tgrr/kiroku/2025/aki2.pdf', 4),
    ('e21dc362a27cd6b43371568a63e1a6013fabbf2cf474ebb827660f57f4d52e8b', '10000m', (1,)):
        ({(1, 'left', 4): (1, False), (1, 'left', 6): (1, False), (1, 'left', 12): (1, False), (1, 'left', 13): (1, False), (1, 'left', 16): (1, False), (1, 'left', 18): (1, False), (1, 'left', 27): (1, False)}, '2025-09-27', 'https://tgrr.jp/convention/2025/yosenkai/%E7%94%B7%E5%AD%9010000m%EF%BC%88%EF%BC%91%E7%B5%84%E7%9B%AE%EF%BC%89.pdf', 7),
    ('6b93ea710f4ce35a7c11cf986eac17ddefc28b59ed5e106d1a8537485d9d86d7', '10000m', (1,)):
        ({(1, 'left', 5): (2, False), (1, 'left', 7): (2, False), (1, 'left', 21): (2, False), (1, 'left', 25): (2, False), (1, 'left', 26): (2, False)}, '2025-09-27', 'https://tgrr.jp/convention/2025/yosenkai/%E7%94%B7%E5%AD%9010000%EF%BD%8D%EF%BC%882%E7%B5%84%E7%9B%AE%EF%BC%89.pdf', 5),
    ('a4ff7b1410034096aaa98a9abe569a220b3850b4ef4455a865e7f4f672517588', '5000m', (10,)):
        ({(10, 'right', 35): (2, False)}, '2025-10-13', 'https://tgrr.jp/convention/2025/kozin/%E7%AC%AC54%E5%9B%9E%E6%9D%B1%E5%8C%97%E5%AD%A6%E7%94%9F%E5%80%8B%E4%BA%BA%E3%83%AA%E3%82%B6%E3%83%AB%E3%83%88%E3%83%AA%E3%82%B9%E3%83%88.pdf', 1),
    ('67c26831b7b6ff36918bec358ca92d6112f68be889b5f97f58bccf7b85484f39', '5000m', (14,)):
        ({(14, 'left', 5): (None, True), (14, 'left', 7): (None, True), (14, 'left', 11): (None, True), (14, 'left', 25): (None, True), (14, 'left', 29): (None, True), (14, 'left', 33): (None, True)}, '2025-10-13', 'https://tsukubathletics.com/wp-content/uploads/2025/12/20251012_result.pdf', 6),
    ('fe65285fc7770d195ca5102a01c5ae3827718b0ee2c8e03d3bdfd5c889e953e5', '5000m', (20, 21, 22)):
        ({(20, 'right', 43): (2, False), (20, 'right', 45): (2, False), (20, 'right', 47): (2, False), (20, 'right', 49): (2, False), (20, 'right', 51): (2, False), (20, 'right', 53): (2, False), (21, 'left', 53): (3, False), (22, 'left', 9): (5, False), (22, 'left', 11): (5, False), (22, 'left', 13): (5, False), (22, 'left', 15): (5, False), (22, 'left', 17): (5, False), (22, 'left', 19): (5, False), (22, 'left', 21): (5, False), (22, 'left', 23): (5, False)}, '2025-10-25', 'https://gold.jaic.org/jaic/tgrr/kiroku/2025/aki2.pdf', 15),
    ('9e4307e977423e91be411aaf598ddcc3918e125646f8fd2494c7c4d9022c7491', '5000m', (20,)):
        ({(20, 'right', 42): (2, False)}, '2025-11-02', 'https://tsukubathletics.com/wp-content/uploads/2025/12/20251101_result.pdf', 1),
    ('a94e81315e81fd892c5fb00553ed47677faac804cb1a79cc0419a53a5036d778', '5000m', (17, 18, 19, 20)):
        ({(17, 'right', 69): (2, False), (17, 'right', 71): (2, False), (17, 'right', 73): (2, False), (18, 'left', 68): (3, False), (18, 'left', 72): (3, False), (19, 'right', 61): (6, False), (20, 'whole', 11): 7}, '2025-12-13', 'https://trackfield.kkse.jp/app/uploads/2025/11/c14e479beac5b5dbad6571311f4a6e55.pdf', 18),
    ('a94e81315e81fd892c5fb00553ed47677faac804cb1a79cc0419a53a5036d778', '10000m', (21, 22)):
        ({(21, 'left', 68): (1, False), (21, 'left', 70): (1, False), (22, 'left', 64): (3, False)}, '2025-12-13', 'https://trackfield.kkse.jp/app/uploads/2025/11/c14e479beac5b5dbad6571311f4a6e55.pdf', 3),
}


def _clean(s):
    return " ".join(unicodedata.normalize("NFKC", s).split())


def _strip_year(s):
    return re.sub(r"\s*(?:[（(][^()（）]{1,7}[)）]\s*){1,3}$", "", s).strip()


def _university(team):
    return (re.search(r"大[学學]?(?:院|部)?$|大学関西$|大学医陸$", team)
            and not re.search(r"同好|体同連|クラブ|学友会|陸友会|附属|高校|OB|自衛", team))


def _rows(pattern, p, lines, side, event):
    if isinstance(pattern, dict):
        # A PDF column continues past the last result of the adjacent
        # column. Re-read only gaps identified by page, side and line.
        for (page, col, number), info in pattern.items():
            if (p, side) != (page, col):
                continue
            if isinstance(info, int):
                # Heat 7 is a flattened page without fixed columns.
                yield from _rows("kyoto7", p, lines, side, event)
                continue
            heat, joined = info
            line = lines[number-1].strip()
            if joined:
                # The placing and one-digit lane touch visually.
                # The unmerged text run and column order agree.
                prefix = r"(\d{1,2})\d +"
            else:
                prefix = r"(\d+) +\d+ +"
            z = re.fullmatch(prefix + r"[A-Za-z0-9\-]+ +(.+?) +([^\s]+) +(\d\d:\d\d\.\d\d)(?: .*)?", line)
            if not z or re.search("参考|非公認|途中棄|OPN?|DNS|DNF|DSQ|PM|ペース|DQ", line):
                raise ValueError("Reviewed column row changed")
            yield number, "", int(z[1]), heat, _strip_year(z[2]), z[3], z[4]
    elif pattern == "tokai":
        heat = None
        for n, line in enumerate(lines):
            if "総合" in line:
                break
            z = re.fullmatch(r"【([12])組】", line)
            if z:
                heat = int(z[1])
                continue
            if not re.match(r"^\d+\[", line):
                continue
            end = n + 1
            while end < len(lines) and not re.match(r"^\d*\[|^【|^総合", lines[end]):
                end += 1
            z = re.match(r"^(\d+)\[ *\d+\] \d+ [ァ-ヿ・]+(?: [ァ-ヿ・]+)? (.+?)[MD]?\d *\(.*?([^ ]+)[･・][^ )]+\) *(\d\d:\d\d\.\d\d)", " ".join(lines[n:end]))
            if z:
                yield n+1, "/thru/"+str(end), int(z[1]), heat, z[2], z[3].split("(")[-1], z[4]
    elif pattern == "hokushinetsu":
        for n, line in enumerate(lines, 1):
            # Overall place and heat place are distinct on the same line.
            z = re.fullmatch(r"\s*\d+ +\d+ +(.+?) +\( *[^()]+? *\) +(\S+) +([123]) +\d+ +(\d+) +(\d\d:\d\d\.\d\d)(?: .*)?", line.replace("\u00a0", " "))
            if z:
                yield n, "", int(z[4]), int(z[3]), z[1], z[2], z[5]
    elif pattern == "hiroshima":
        for n, line in enumerate(lines, 1):
            z = re.fullmatch(r"(\d\d)'(\d\d)\"(\d\d) ― (.+?) \d .+? (\d+)位 *", line)
            if z:
                yield n, "", int(z[5]), None, z[4], "広島経済大学", f"{z[1]}:{z[2]}.{z[3]}"
    elif pattern == "setagaya":
        heat = None
        for n, line in enumerate(lines, 1):
            # The final heat is followed by the overall standings.
            if (p, n) in ((10, 72), (15, 76)):
                break
            z = re.fullmatch(r"(\d+)組", _clean(line))
            if z:
                heat = int(z[1])
                continue
            if not heat or n < 2 or re.search(r"参考|非公認|OPN?|DNS|DNF|失格|PM |ペース|DQ", line):
                continue
            mark = re.search(r"\d\d:\d\d\.\d\d", line)
            if not mark:
                continue
            head = line[:mark.start()].strip()
            name_line = lines[n-2].strip()
            name = re.fullmatch(r"(\d+) +\d+ +(?:\d+ +)?(.+)", name_line)
            if name and head and not re.match(r"^\d+ ", head):
                team = head.split(" ・")[0].strip().rsplit(" ", 1)[-1].split("・")[0]
                yield n-1, "", int(name[1]), heat, _strip_year(name[2]), team, mark[0]
    elif pattern == "kyoto7":
        if "7組" not in lines:
            raise ValueError("Missing heat 7")
        # This page has no column separators. Use the placing prefix,
        # year in parentheses, and the consecutive result ordinal together.
        text = "".join(lines[10:])
        start = 0
        for j, mark in enumerate(re.finditer(r"\d\d:\d\d\.\d\d", text), 1):
            pre, start = text[start:mark.start()], mark.end()
            z = re.search(r"(\d{3,})([^\d()]+)\((?:高校|M)?\d\)(\D+)$", pre)
            if not z:
                continue
            if not z[1].startswith(str(j)):
                raise ValueError("Kyoto heat 7 placing mismatch")
            yield 11, "/result/"+str(j), j, 7, z[2], z[3], mark[0]
    elif pattern in ("single", "letter"):
        active = False
        for n, line in enumerate(lines, 1):
            line = line.strip()
            if "ORD" in line and "順位" in line:
                active = True
                continue
            if not active or re.search("参考|非公認|途中棄|OPN?|DNS|DNF|DSQ|PM|ペース|DQ", line):
                continue
            z = re.fullmatch(r"(\d{1,2}) +\d{1,2} +[0-9A-Za-z\-]+ +(.+?) +(\d\d:\d\d\.\d\d)(?: .*)?", line)
            if z and " " in z[2]:
                name, team = z[2].rsplit(" ", 1)
                yield n, "", int(z[1]), None, _strip_year(name), team, z[3]
    else:
        raise ValueError("Unexpected PDF partition")


def parse(data: bytes, entry: dict):
    """Read only reviewed pages and return raw source_record fields."""
    import pypdfium2 as pdf

    digest = hashlib.sha256(data).hexdigest()
    event = entry["event"]
    key = digest, event, tuple(entry["pages"])
    is_team = digest == "5d7305e812581294d6d6cbb098c33d1f029a352e2fea6639e0463aeaf6b1cf76"
    layout = "team-2025-track" if is_team else "track-2025-review"
    if (entry["layout"] != layout or entry["kind"] != "track-pdf"
            or digest != entry["sha256"] or key not in _REVIEWED):
        raise ValueError("Unreviewed track PDF or partition")
    pattern, date, url, expected = _REVIEWED[key]
    if entry["date"] != date or entry["url"] != url:
        raise ValueError("Mismatching PDF date or source")
    out = []
    with pdf.PdfDocument(data) as doc:
        for p in entry["pages"]:
            page = doc[p-1]
            text = page.get_textpage()
            try:
                parts = {"whole": text.get_text_bounded().splitlines()}
                if isinstance(pattern, dict) or pattern in ("single", "letter", "setagaya"):
                    mid = page.get_width()/2
                    parts.update(left=text.get_text_bounded(right=mid).splitlines(),
                                 right=text.get_text_bounded(left=mid).splitlines())
                sides = ("left", "right") if pattern in ("single", "letter") else ("whole",)
                if isinstance(pattern, dict):
                    sides = tuple(parts)
                for side in sides:
                    for n, suffix, rank, heat, name, team, mark in _rows(pattern, p, parts[side], side, event):
                        if not _university(team):
                            continue
                        if pattern == "setagaya":
                            cols = [s for s in ("left", "right") if
                                    name in " ".join(parts[s]) and mark in " ".join(parts[s])]
                            if len(cols) == 1:
                                suffix = "/" + cols[0]
                        locator = f"page/{p}/{side}/pdfium-line/{n}" + suffix
                        out.append(dict(name=name, team=team, time=mark, rank=rank, heat=heat,
                                        rank_scope="group" if heat or pattern=="letter" else "overall",
                                        locator=locator))
            finally:
                text.close()
                page.close()
    if len(out) != expected or len({q["locator"] for q in out}) != expected:
        raise ValueError("Unexpected reviewed track row count or locator collision")
    if is_team and any(row["team"] != "広島経済大学" for row in out):
        raise ValueError("Unexpected school in team report")
    if digest == "1a00cfee3bf2a4481bc7731395ff6bba78ced6af0a2cbd14a922471da3a3345f":
        for row in out:
            row["round"] = "heat"
    if digest == "d2415cf8449631604055e29d941fe2ffa4541cba5bdf4a559daf4c8cdb1a30f0":
        for row in out:
            row["round"] = "final"
    return out
