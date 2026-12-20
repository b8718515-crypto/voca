"""듣기 페이지(정적 웹) 만들기

사용: python build_site.py <words.csv> <site_dir> <logo.png>
  - <site_dir>/ms/<회차>/all.mp3, w/NN.mp3, cues.json 이 먼저 있어야 한다 (gen_audio.py 결과)
"""
import csv
import html
import json
import os
import re
import shutil
import sys

words_csv, site, logo = sys.argv[1], sys.argv[2], sys.argv[3]
BOOK_CODE, BOOK_NAME, ACADEMY = "ms", "엘보카 중등심화", "엘영어학원"

HINT = re.compile(r"\s*\((?:[a-z]{1,3}(?:-[a-z])?|be(?: [a-z])?|\d단어|뜻\d개)\)")


def clean_meaning(s):
    return re.sub(r"\s+", " ", HINT.sub("", s)).strip()


rows = list(csv.DictReader(open(words_csv, encoding="utf-8-sig")))
days = {}
for r in rows:
    days.setdefault(int(r["회차"]), []).append(r)
N = max(days)

os.makedirs(os.path.join(site, "assets"), exist_ok=True)
shutil.copyfile(logo, os.path.join(site, "assets", "logo.png"))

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

# ---------- 회차 듣기 페이지 ----------
for day, items in sorted(days.items()):
    items.sort(key=lambda r: int(r["번호"]))
    d_dir = os.path.join(site, BOOK_CODE, str(day))
    cues = json.load(open(os.path.join(d_dir, "cues.json"), encoding="utf-8"))
    assert len(cues["cues"]) == len(items) == 50, (day, len(cues["cues"]), len(items))
    minutes = max(1, round(cues["duration"] / 60))
    lis = []
    for i, r in enumerate(items):
        lis.append(
            f'<li><button type="button" data-i="{i}" aria-label="{html.escape(r["영어"])} 듣기">'
            f'<span class="n">{int(r["번호"])}</span>'
            f'<span class="en">{html.escape(r["영어"])}</span>'
            f'<span class="ko">{html.escape(clean_meaning(r["뜻"]))}</span>'
            f'<span class="spk" aria-hidden="true"></span></button></li>')
    prev_a = f'<a href="../{day-1}/">◀ {day-1}회차</a>' if day > 1 else '<span></span>'
    next_a = f'<a href="../{day+1}/">{day+1}회차 ▶</a>' if day < N else '<span></span>'
    data = {"title": f"{BOOK_NAME} {day}회차", "duration": cues["duration"],
            "cues": cues["cues"]}
    page = HEAD.format(title=f"{BOOK_NAME} {day}회차 발음 듣기 · {ACADEMY}", root="../../../") + f"""
<header class="top">
  <img class="logo" src="../../../assets/logo.png" alt="{ACADEMY}">
  <div class="book">{BOOK_NAME}</div>
  <h1><b>{day}회차</b> 원어민 발음 듣기</h1>
  <p class="meta">{len(items)}단어 · 약 {minutes}분 · 단어마다 2번씩</p>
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
  <p class="tip">단어를 누르면 그 단어만 다시 들려줘요.</p>
</section>
<ol class="words" id="words">
{chr(10).join(lis)}
</ol>
<nav class="nav">{prev_a}<a href="../">전체 회차</a>{next_a}</nav>
<footer>{ACADEMY} · {BOOK_NAME}<br><small>발음은 AI 음성으로 만들었어요.</small></footer>
<audio id="all" src="all.mp3" preload="metadata"></audio>
<audio id="one" preload="none"></audio>
<script>window.DATA = {json.dumps(data, ensure_ascii=False)};</script>
<script src="../../../assets/app.js"></script>
</body>
</html>
"""
    open(os.path.join(d_dir, "index.html"), "w", encoding="utf-8").write(page)

# ---------- 회차 목록 ----------
cells = "\n".join(f'<a class="day" href="{d}/"><b>{d}</b>회차</a>' for d in sorted(days))
open(os.path.join(site, BOOK_CODE, "index.html"), "w", encoding="utf-8").write(
    HEAD.format(title=f"{BOOK_NAME} 발음 듣기 · {ACADEMY}", root="../") + f"""
<header class="top">
  <img class="logo" src="../assets/logo.png" alt="{ACADEMY}">
  <h1>{BOOK_NAME}</h1>
  <p class="meta">회차를 고르면 원어민 발음을 들을 수 있어요.</p>
</header>
<div class="days">
{cells}
</div>
<footer>{ACADEMY}</footer>
</body>
</html>
""")

# ---------- 맨 앞 페이지 / 404 ----------
for name, body in (("index.html", f'<p class="meta">교재를 골라 주세요.</p></header>\n<div class="days one"><a class="day" href="{BOOK_CODE}/">{BOOK_NAME}</a></div>'),
                   ("404.html", f'<p class="meta">주소를 찾을 수 없어요. 교재의 QR을 다시 찍어 주세요.</p></header>\n<div class="days one"><a class="day" href="/voca/{BOOK_CODE}/">{BOOK_NAME} 회차 목록</a></div>')):
    root = "" if name == "index.html" else "/voca/"
    open(os.path.join(site, name), "w", encoding="utf-8").write(
        HEAD.format(title=f"{ACADEMY} 발음 듣기", root=root) + f"""
<header class="top">
  <img class="logo" src="{root}assets/logo.png" alt="{ACADEMY}">
  <h1>발음 듣기</h1>
  {body}
<footer>{ACADEMY}</footer>
</body>
</html>
""")

open(os.path.join(site, "robots.txt"), "w").write("User-agent: *\nDisallow: /\n")
open(os.path.join(site, ".nojekyll"), "w").write("")
print("site built:", sorted(days))
