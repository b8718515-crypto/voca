"""듣기 페이지(정적 웹) 만들기 — 여러 교재

사용: python build_site.py <site_dir> <logo.png>
  - 교재 목록은 아래 BOOKS. 각 교재의 data/words_<code>.csv 와
    <site_dir>/<code>/<회차>/all.mp3, w/NN.mp3, cues.json 이 있어야 그 교재 페이지를 만든다.
"""
import csv
import html
import json
import os
import re
import shutil
import sys

site, logo = sys.argv[1], sys.argv[2]
ACADEMY = "엘영어학원"
# 순서 = 첫 페이지에 보이는 순서. code는 인쇄한 QR 주소에 들어가므로 바꾸지 않는다.
BOOKS = [
    {"code": "ep", "name": "엘보카 초등필수", "unit": "단어"},
    {"code": "es", "name": "엘보카 초등심화", "unit": "단어"},
    {"code": "mp", "name": "엘보카 중등필수", "unit": "단어"},
    {"code": "ms", "name": "엘보카 중등심화", "unit": "단어"},
    {"code": "cp", "name": "엘보카 콜로케이션", "unit": "표현", "stack": True},
]
# 쓰기 시험용 힌트(첫 글자, 단어 수, 단수·복수)만 뺀다. 뜻 설명(예: 화제전환, can의 과거)은 남긴다.
_T = r"(?:[a-z]{1,3}|단수|복수|세 단어|\d단어|뜻 ?\d개|가운데[a-z]|초성[a-z])"
HINT = re.compile(rf"\s*\((?:[a-z]{{1,4}}|excep|{_T}(?:\s*[-,./ ]\s*{_T})*)\)")


def clean_meaning(s):
    return re.sub(r"\s+", " ", HINT.sub("", s)).strip()


HEAD = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex, nofollow">
<meta name="theme-color" content="#5b4bd0">
<title>{title}</title>
<link rel="stylesheet" href="{root}assets/app.css">
</head>
<body>
"""

os.makedirs(os.path.join(site, "assets"), exist_ok=True)
shutil.copyfile(logo, os.path.join(site, "assets", "logo.png"))
built = []
for book in BOOKS:
    code, name, unit = book["code"], book["name"], book["unit"]
    csv_path = os.path.join(site, "data", f"words_{code}.csv")
    if not os.path.exists(csv_path):
        continue
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8-sig")))
    days = {}
    for r in rows:
        days.setdefault(int(r["회차"]), []).append(r)
    if not all(os.path.exists(os.path.join(site, code, str(d), "cues.json")) for d in days):
        print(f"{code}: MP3가 아직 없어 건너뜀")
        continue
    N = max(days)
    for day, items in sorted(days.items()):
        items.sort(key=lambda r: int(r["번호"]))
        d_dir = os.path.join(site, code, str(day))
        cues = json.load(open(os.path.join(d_dir, "cues.json"), encoding="utf-8"))
        assert len(cues["cues"]) == len(items), (code, day, len(cues["cues"]), len(items))
        minutes = max(1, round(cues["duration"] / 60))
        count_label = f"{len(items)}단어" if unit == "단어" else f"{len(items)}개 {unit}"
        lis = []
        for i, r in enumerate(items):
            eng = r["영어"].replace("’", "'")
            long_cls = ' class="long"' if (len(eng) > 20 or len(clean_meaning(r["뜻"])) > 18) and not book.get("stack") else ""
            lis.append(
                f'<li{long_cls}><button type="button" data-i="{i}" aria-label="{html.escape(eng)} 듣기">'
                f'<span class="n">{int(r["번호"])}</span>'
                f'<span class="en">{html.escape(eng)}</span>'
                f'<span class="ko">{html.escape(clean_meaning(r["뜻"]))}</span>'
                f'<span class="spk" aria-hidden="true"></span></button></li>')
        prev_a = f'<a href="../{day-1}/">◀ {day-1}회차</a>' if day > 1 else '<span></span>'
        next_a = f'<a href="../{day+1}/">{day+1}회차 ▶</a>' if day < N else '<span></span>'
        data = {"title": f"{name} {day}회차", "duration": cues["duration"], "cues": cues["cues"]}
        ol_cls = "words stack" if book.get("stack") else "words"
        page = HEAD.format(title=f"{name} {day}회차 발음 듣기 · {ACADEMY}", root="../../") + f"""
<header class="top">
  <img class="logo" src="../../assets/logo.png" alt="{ACADEMY}">
  <div class="book">{name}</div>
  <h1><b>{day}회차</b> 원어민 발음 듣기</h1>
  <p class="meta">{count_label} · 약 {minutes}분 · {unit}마다 2번씩</p>
</header>
<section class="player" aria-label="재생">
  <button type="button" id="play" class="play">▶ 전체 듣기</button>
  <div class="bar" aria-hidden="true"><i id="bar"></i></div>
  <div class="row">
    <span id="pos" class="pos">0 / {len(items)}</span>
    <div class="speed" role="group" aria-label="빠르기">
      <button type="button" data-rate="0.8">느리게</button><button type="button" data-rate="1" class="on">보통</button>
    </div>
  </div>
  <p class="tip">{unit}를 누르면 그 {unit}만 다시 들려줘요.</p>
</section>
<ol class="{ol_cls}" id="words">
{chr(10).join(lis)}
</ol>
<nav class="nav">{prev_a}<a href="../">전체 회차</a>{next_a}</nav>
<footer>{ACADEMY} · {name}<br><small>발음은 AI 음성으로 만들었어요.</small></footer>
<audio id="all" src="all.mp3" preload="metadata"></audio>
<audio id="one" preload="none"></audio>
<script>window.DATA = {json.dumps(data, ensure_ascii=False)};</script>
<script src="../../assets/app.js"></script>
</body>
</html>
"""
        page = page.replace("표현를", "표현을")
        open(os.path.join(d_dir, "index.html"), "w", encoding="utf-8").write(page)
    cells = "\n".join(f'<a class="day" href="{d}/"><b>{d}</b>회차</a>' for d in sorted(days))
    open(os.path.join(site, code, "index.html"), "w", encoding="utf-8").write(
        HEAD.format(title=f"{name} 발음 듣기 · {ACADEMY}", root="../") + f"""
<header class="top">
  <img class="logo" src="../assets/logo.png" alt="{ACADEMY}">
  <h1>{name}</h1>
  <p class="meta">회차를 고르면 원어민 발음을 들을 수 있어요.</p>
</header>
<div class="days">
{cells}
</div>
<nav class="nav"><span></span><a href="../">전체 교재</a><span></span></nav>
<footer>{ACADEMY}</footer>
</body>
</html>
""")
    built.append(book)
    print(f"{code}: {len(days)}회차 페이지 완성")

books_html = "\n".join(f'<a class="day" href="{b["code"]}/">{b["name"]}</a>' for b in built)
for fname, root, msg in (("index.html", "", "교재를 골라 주세요."),
                         ("404.html", "/voca/", "주소를 찾을 수 없어요. 교재의 QR을 다시 찍어 주세요.")):
    links = books_html if fname == "index.html" else books_html.replace('href="', 'href="/voca/')
    open(os.path.join(site, fname), "w", encoding="utf-8").write(
        HEAD.format(title=f"{ACADEMY} 발음 듣기", root=root) + f"""
<header class="top">
  <img class="logo" src="{root}assets/logo.png" alt="{ACADEMY}">
  <h1>발음 듣기</h1>
  <p class="meta">{msg}</p>
</header>
<div class="days one">
{links}
</div>
<footer>{ACADEMY}</footer>
</body>
</html>
""")
open(os.path.join(site, "robots.txt"), "w").write("User-agent: *\nDisallow: /\n")
open(os.path.join(site, ".nojekyll"), "w").write("")
print("site built:", [b["code"] for b in built])
