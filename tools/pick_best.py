"""받아쓰기가 다르게 알아들은 단어를 다른 방법으로 다시 만들어 보고, 가장 또렷한 방법을 고른다.
방법: cap = "Urge." (대문자+마침표) / cut = "Now say: urge." 문장으로 읽힌 뒤 단어만 잘라내기
결과: overrides.json  {"urge": "cut", ...}
사용: ttsenv/python pick_best.py <out.json> word1 word2 ...
"""
import difflib
import json
import re
import sys

import numpy as np
from kokoro import KPipeline
from faster_whisper import WhisperModel

out_json, words = sys.argv[1], sys.argv[2:]
SR = 24000
pipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
asr = WhisperModel("small.en", device="cpu", compute_type="int8")


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", s.lower().replace("-", " "))).strip()


def synth(text):
    return np.concatenate([np.asarray(r.audio, np.float32) for r in pipe(text, voice="af_heart", speed=1.0) if r.audio is not None])


def synth_cut(word):
    for r in pipe(f"Now say: {word}.", voice="af_heart", speed=1.0):
        a = np.asarray(r.audio, np.float32)
        last = word.split()[-1].lower()
        first = word.split()[0].lower()
        ts = [t for t in r.tokens if t.start_ts is not None]
        s_tok = [t for t in ts if t.text.strip(".,:!?").lower() == first][-1]
        e_tok = [t for t in ts if t.text.strip(".,:!?").lower() == last][-1]
        return a[max(0, int((s_tok.start_ts - 0.03) * SR)): min(len(a), int((e_tok.end_ts + 0.12) * SR))]


def tidy(a):
    peak = float(np.max(np.abs(a))) or 1.0
    idx = np.where(np.abs(a) > peak * 0.02)[0]
    pad = int(0.04 * SR)
    return a[max(0, idx[0] - pad): min(len(a), idx[-1] + pad)] if len(idx) else a


def hear(a):
    x = np.interp(np.arange(0, len(a), SR / 16000), np.arange(len(a)), a).astype(np.float32)
    x = np.concatenate([np.zeros(8000, np.float32), x, np.zeros(8000, np.float32)])
    segs, _ = asr.transcribe(x, language="en", beam_size=5, vad_filter=False,
                             condition_on_previous_text=False, without_timestamps=True)
    return " ".join(s.text for s in segs).strip()


methods = {"plain": lambda w: synth(w), "cap": lambda w: synth(w[0].upper() + w[1:] + "."), "cut": synth_cut}
result = {}
for w in words:
    tried = []
    best = None
    for m, fn in methods.items():
        h = hear(tidy(fn(w)))
        r = difflib.SequenceMatcher(None, norm(h), norm(w)).ratio()
        tried.append(f"{m}:{h}({r:.2f})")
        if r >= 0.85 and best is None:
            best = m
    if best and best != "plain":
        result[w] = best
    print(f"{w:12s} -> {best or '그대로'}   " + " | ".join(tried), flush=True)

json.dump(result, open(out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("OVERRIDES", result)
