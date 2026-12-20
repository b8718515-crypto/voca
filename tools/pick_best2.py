"""gen_audio.py와 똑같은 방법(씨앗 고정)으로 후보를 만들어, 받아쓰기(small.en)가 맞게 알아듣는 첫 후보를 고른다.
후보 순서: plain, cap, cut  ×  씨앗 번호 0, 1, 2, 3
결과는 overrides.json에 합친다 (예: "path": "cut:1").
사용: ttsenv/python pick_best2.py <overrides.json> word1 word2 ...
"""
import difflib
import json
import re
import sys
import zlib

import numpy as np
import torch
from kokoro import KPipeline
from faster_whisper import WhisperModel

ovr_path, words = sys.argv[1], sys.argv[2:]
SR = 24000
VOICE, SPEED = "af_heart", 1.0
pipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
asr = WhisperModel("small.en", device="cpu", compute_type="int8")


def synth(text, off=0):
    torch.manual_seed(zlib.crc32(text.encode("utf-8")) + off)
    return np.concatenate([np.asarray(r.audio, np.float32) for r in pipe(text, voice=VOICE, speed=SPEED) if r.audio is not None])


def synth_cut(word, off=0):
    text = f"Now say: {word}."
    torch.manual_seed(zlib.crc32(text.encode("utf-8")) + off)
    for r in pipe(text, voice=VOICE, speed=SPEED):
        a = np.asarray(r.audio, np.float32)
        ts = [t for t in r.tokens if t.start_ts is not None]
        first, last = word.split()[0].lower(), word.split()[-1].lower()
        s_tok = [t for t in ts if t.text.strip(".,:!?").lower() == first][-1]
        e_tok = [t for t in ts if t.text.strip(".,:!?").lower() == last][-1]
        return a[max(0, int((s_tok.start_ts - 0.03) * SR)): min(len(a), int((e_tok.end_ts + 0.12) * SR))]


def tidy(a):
    peak = float(np.max(np.abs(a))) or 1.0
    idx = np.where(np.abs(a) > peak * 0.02)[0]
    pad = int(0.04 * SR)
    return a[max(0, idx[0] - pad): min(len(a), idx[-1] + pad)] if len(idx) else a


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", s.lower().replace("-", " "))).strip()


def hear(a):
    x = np.interp(np.arange(0, len(a), SR / 16000), np.arange(len(a)), a).astype(np.float32)
    x = np.concatenate([np.zeros(8000, np.float32), x, np.zeros(8000, np.float32)])
    segs, _ = asr.transcribe(x, language="en", beam_size=5, vad_filter=False,
                             condition_on_previous_text=False, without_timestamps=True)
    return " ".join(s.text for s in segs).strip()


ovr = json.load(open(ovr_path, encoding="utf-8"))
for w in words:
    tried, chosen = [], None
    for off in range(4):
        for m in ("plain", "cap", "cut"):
            a = synth(w, off) if m == "plain" else synth(w[0].upper() + w[1:] + ".", off) if m == "cap" else synth_cut(w, off)
            h = hear(tidy(a))
            r = difflib.SequenceMatcher(None, norm(h), norm(w)).ratio()
            tried.append(f"{m}:{off}={h}")
            if r >= 0.85:
                chosen = f"{m}:{off}"
                break
        if chosen:
            break
    if chosen == "plain:0":
        ovr.pop(w.lower(), None)
    elif chosen:
        ovr[w.lower()] = chosen
    print(f"{w:10s} -> {chosen or '못 고름(그대로)'}   " + " | ".join(tried[-4:]), flush=True)

ovr = {k: v for k, v in ovr.items() if v and v != "plain"}
json.dump(ovr, open(ovr_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("OVERRIDES", ovr)
