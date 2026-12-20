"""만든 단어 MP3를 받아쓰기(Whisper)로 들어 보고, 글자가 다르게 들리는 것만 골라낸다.

사용: ttsenv/python verify_audio.py <words.csv> <site_dir> <report.csv>
"""
import csv
import difflib
import re
import sys

from faster_whisper import WhisperModel

words_csv, site, report = sys.argv[1:4]
model = WhisperModel("base.en", device="cpu", compute_type="int8")


def norm(s):
    s = s.lower().replace("-", " ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", s)).strip()


rows = list(csv.DictReader(open(words_csv, encoding="utf-8-sig")))
out = []
flag = 0
for r in rows:
    day, n, eng = int(r["회차"]), int(r["번호"]), r["영어"].strip()
    path = f"{site}/ms/{day}/w/{n:02d}.mp3"
    segs, _ = model.transcribe(path, language="en", beam_size=5, vad_filter=False,
                               condition_on_previous_text=False, without_timestamps=True)
    heard = " ".join(s.text for s in segs).strip()
    h, t = norm(heard), norm(eng)
    ratio = max(difflib.SequenceMatcher(None, h, t).ratio(),
                difflib.SequenceMatcher(None, h, f"{t} {t}").ratio())
    ok = ratio >= 0.8
    flag += not ok
    out.append({"회차": day, "번호": n, "영어": eng, "받아쓴 말": heard, "일치도": round(ratio, 2), "판정": "OK" if ok else "확인"})
    if not ok:
        print(f"확인 {day}-{n}: {eng!r} -> {heard!r} ({ratio:.2f})", flush=True)

with open(report, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
    w.writeheader()
    w.writerows(out)
print(f"TOTAL {len(out)}  OK {len(out) - flag}  CHECK {flag}")
