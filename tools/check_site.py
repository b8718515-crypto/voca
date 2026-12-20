"""올리기 전 점검: 회차마다 단어 수, 파일, 그리고 노란 표시 시각이 실제 소리와 맞는지 본다.
사용: python check_site.py <site_dir> [교재 ...]      (faster-whisper가 깔린 파이썬으로)
  소리 맞춤: 전체 MP3에서 표시 시작 직전 0.25초는 조용하고, 표시 구간 안에는 소리가 있어야 한다.
"""
import csv
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from faster_whisper import decode_audio

site, only = sys.argv[1], sys.argv[2:]
words = {}
for c in only or ["ep", "es", "mp", "ms", "cp"]:
    for r in csv.DictReader(open(f"{site}/data/words_{c}.csv", encoding="utf-8-sig")):
        words.setdefault((c, int(r["회차"])), []).append(r)


def check(key):
    c, d = key
    rows, folder, bad = words[key], f"{site}/{c}/{d}", []
    if not os.path.exists(f"{folder}/cues.json"):
        return key, None, 0
    cj = json.load(open(f"{folder}/cues.json", encoding="utf-8"))
    cues = cj["cues"]
    if [x["n"] for x in cues] != [int(r["번호"]) for r in rows]:
        bad.append("번호가 단어 목록과 다름")
    for r in rows:
        p = f"{folder}/w/{int(r['번호']):02d}.mp3"
        if not os.path.exists(p) or os.path.getsize(p) < 2000:
            bad.append(f"{r['번호']}번 소리 파일 이상")
    a = decode_audio(f"{folder}/all.mp3", sampling_rate=16000)
    rms = lambda s, e: float(np.sqrt(np.mean(a[int(s * 16000):int(e * 16000)] ** 2)))  # noqa: E731
    for x in cues:
        if rms(x["s"] - 0.25, x["s"] - 0.02) > 0.004 or rms(x["s"], x["e"]) < 0.02:
            bad.append(f"{x['n']}번 표시와 소리가 어긋남")
    if abs(len(a) / 16000 - cj["duration"]) > 0.3:
        bad.append("길이가 다름")
    page = f"{folder}/index.html"
    if os.path.exists(page):
        h = open(page, encoding="utf-8").read()
        data = json.loads(re.search(r"window\.DATA = (\{.*?\});</script>", h, re.S).group(1))
        if data["cues"] != cues:
            bad.append("페이지가 옛 시각을 쓰고 있음 (build_site.py 다시 실행)")
        if len(re.findall(r'class="en">', h)) != len(rows):
            bad.append("페이지 단어 수가 다름")
    else:
        bad.append("페이지 없음")
    return key, bad, len(a) / 16000


with ThreadPoolExecutor(4) as ex:
    res = list(ex.map(check, sorted(words)))
done = [r for r in res if r[1] is not None]
for k, b, _ in done:
    if b:
        print(f"{k[0]} {k[1]}회차:", b[:5], f"(모두 {len(b)}건)")
print(f"회차 {len(done)}/{len(res)} 점검, 문제 있는 회차 {sum(bool(b) for _, b, _ in done)}, 소리 길이 모두 {sum(t for *_, t in done) / 60:.0f}분")
