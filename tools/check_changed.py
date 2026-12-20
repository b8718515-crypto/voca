"""다시 만들기 전후 단어 MP3를 비교해 바뀐 파일만 찾고, 바뀐 단어를 받아쓰기(small.en)로 확인한다.
사용: ttsenv/python check_changed.py <before.json> <site_dir> <words.csv>
  before.json 이 없으면 지금 상태의 지문(md5)을 저장만 한다.
"""
import csv
import hashlib
import json
import os
import re
import sys
import difflib

before_path, site, words_csv = sys.argv[1:4]
rows = list(csv.DictReader(open(words_csv, encoding="utf-8-sig")))


def fp():
    d = {}
    for r in rows:
        p = f"{site}/ms/{r['회차']}/w/{int(r['번호']):02d}.mp3"
        d[f"{r['회차']}-{r['번호']}"] = hashlib.md5(open(p, "rb").read()).hexdigest()
    return d


if not os.path.exists(before_path):
    json.dump(fp(), open(before_path, "w"))
    print("saved fingerprints", len(rows))
    sys.exit(0)

before, now = json.load(open(before_path)), fp()
changed = [k for k in now if now[k] != before.get(k)]
print("CHANGED", len(changed), changed)

from faster_whisper import WhisperModel, decode_audio  # noqa: E402
import numpy as np  # noqa: E402

asr = WhisperModel("small.en", device="cpu", compute_type="int8")
eng = {f"{r['회차']}-{r['번호']}": r["영어"] for r in rows}
for k in changed:
    d, n = k.split("-")
    a = decode_audio(f"{site}/ms/{d}/w/{int(n):02d}.mp3", sampling_rate=16000)
    a = np.concatenate([np.zeros(8000, np.float32), a, np.zeros(8000, np.float32)])
    segs, _ = asr.transcribe(a, language="en", beam_size=5, vad_filter=False, condition_on_previous_text=False, without_timestamps=True)
    h = " ".join(s.text for s in segs).strip()
    norm = lambda s: re.sub(r"[^a-z ]", "", s.lower()).strip()  # noqa: E731
    r = difflib.SequenceMatcher(None, norm(h), norm(eng[k])).ratio()
    print(f"  {k} {eng[k]!r} -> {h!r} ({r:.2f})")
