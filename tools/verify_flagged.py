"""1차 검사에서 '확인'으로 나온 단어만 더 큰 받아쓰기 모델(small.en)로 다시 듣고,
단어 앞부분에 모음 같은 소리가 붙었는지 소리 모양(에너지·지글거림)도 본다.

사용: ttsenv/python verify_flagged.py <verify_report.csv> <site_dir> <out.csv>
"""
import csv
import difflib
import re
import sys

import numpy as np
from faster_whisper import WhisperModel, decode_audio

rep, site, out_csv = sys.argv[1:4]
rows = [r for r in csv.DictReader(open(rep, encoding="utf-8-sig")) if r["판정"] != "OK"]
model = WhisperModel("small.en", device="cpu", compute_type="int8")
SR = 16000


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", s.lower().replace("-", " "))).strip()


def onset_profile(a):
    """소리 시작 뒤 150ms를 10ms 칸으로: V=모음처럼 울림, S=ㅅ처럼 지글거림, .=조용"""
    peak = np.max(np.abs(a)) or 1
    idx = np.where(np.abs(a) > 0.05 * peak)[0]
    if not len(idx):
        return ""
    st = idx[0]
    prof = ""
    for k in range(15):
        f = a[st + k * 160: st + (k + 1) * 160]
        if len(f) < 160:
            break
        rms = np.sqrt(np.mean(f ** 2)) / peak
        zcr = np.mean(np.abs(np.diff(np.sign(f)))) / 2
        prof += "." if rms < 0.03 else ("S" if zcr > 0.25 else "V")
    return prof


out = []
for r in rows:
    day, n, eng = int(r["회차"]), int(r["번호"]), r["영어"]
    a = decode_audio(f"{site}/ms/{day}/w/{n:02d}.mp3", sampling_rate=SR)
    padded = np.concatenate([np.zeros(SR // 2, np.float32), a, np.zeros(SR // 2, np.float32)])
    segs, _ = model.transcribe(padded, language="en", beam_size=5, vad_filter=False,
                               condition_on_previous_text=False, without_timestamps=True)
    heard = " ".join(s.text for s in segs).strip()
    h, t = norm(heard), norm(eng)
    ratio = max(difflib.SequenceMatcher(None, h, t).ratio(), difflib.SequenceMatcher(None, h, f"{t} {t}").ratio())
    prof = onset_profile(a)
    out.append({"회차": day, "번호": n, "영어": eng, "1차": r["받아쓴 말"], "2차(small)": heard,
                "2차 일치도": round(ratio, 2), "시작 소리": prof})
    print(f"{day}-{n} {eng:12s} | base: {r['받아쓴 말']:22s} | small: {heard:22s} ({ratio:.2f}) | {prof}", flush=True)

with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
    w.writeheader()
    w.writerows(out)
ok = sum(o["2차 일치도"] >= 0.8 for o in out)
print(f"FLAGGED {len(out)}  NOW_OK {ok}  STILL {len(out) - ok}")
