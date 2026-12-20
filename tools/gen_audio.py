"""엘보카 단어 MP3 만들기 (Kokoro TTS, Apache-2.0, 내 컴퓨터에서만 실행)

사용: ttsenv/python gen_audio.py <words.csv> <out_root> [voice] [speed] [overrides.json]
  overrides.json: {"urge": "cap"} 처럼 단어별 읽기 방법 (cap = "Urge.", cut = 문장 속에서 읽힌 단어만 잘라내기)
  같은 글자는 늘 같은 소리가 나도록 단어마다 난수 씨앗을 고정한다.
결과:
  <out_root>/<회차>/all.mp3        회차 전체 (단어마다 2번, 따라 말할 틈)
  <out_root>/<회차>/w/NN.mp3       단어 하나 (두 발음 단어는 두 발음 차례로)
  <out_root>/<회차>/cues.json      전체 MP3에서 단어마다 시작·끝 시각(초)
  <out_root>/pron_report.txt       발음을 직접 정한 단어와 그 발음 기호
"""
import csv
import json
import os
import sys

import numpy as np

words_csv, out_root = sys.argv[1], sys.argv[2]
VOICE = sys.argv[3] if len(sys.argv) > 3 else "af_heart"
SPEED = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0  # 0.9로 늦추면 단어 앞에 "어" 소리가 붙는다
SR = 24000
OVR = json.load(open(sys.argv[5], encoding="utf-8")) if len(sys.argv) > 5 else {}

import zlib  # noqa: E402
import torch  # noqa: E402
from kokoro import KPipeline  # noqa: E402
from misaki import en  # noqa: E402
import lameenc  # noqa: E402

pipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
g2p = en.G2P(trf=False, british=False, fallback=None)


def token_phonemes(sentence, target):
    """문장 속 target 단어의 발음 기호(misaki)"""
    _, tokens = g2p(sentence)
    for t in tokens:
        if t.text.lower().strip("éè") == target.lower().strip("éè") or t.text.lower() == target.lower():
            return t.phonemes
    raise ValueError(f"{target!r} not found in {sentence!r}: {[t.text for t in tokens]}")


# 교재 발음 칸에 품사별 발음이 따로 적힌 단어: (앞 발음 문맥, 뒤 발음 문맥)
TWO_FORMS = {
    "separate": (("They separate the eggs.", "separate"), ("A separate room.", "separate")),      # v. / a.
    "ally": (("He is an ally.", "ally"), (None, "əlˈI")),                                         # n. / v.
    "conflict": (("A big conflict.", "conflict"), (None, "kənflˈɪkt")),                           # n. / v.
    "estimate": (("We estimate the cost.", "estimate"), ("A rough estimate.", "estimate")),       # v. / n.
    "content": (("The content of the box.", "content"), ("I am content.", "content")),            # n.v. / a.
    "deliberate": (("A deliberate act.", "deliberate"), ("They deliberate for hours.", "deliberate")),  # a. / v.
    "resume": ((None, "ɹˈɛzəmˌA"), ("We resume work.", "resume")),                                # n. / v.
}
# 교재가 한 가지 품사 발음만 적은 단어 (기본 읽기와 다를 수 있어 문맥으로 고정)
ONE_FORM = {
    "conduct": ("They conduct research.", "conduct"),        # 컨덕트 (v.)
    "associate": ("We associate colors.", "associate"),      # 어쏘우시에이트 (v.)
    "appropriate": ("An appropriate answer.", "appropriate"),  # 어프로프리엇 (a.)
    "intimate": ("An intimate friend.", "intimate"),          # 인터밋 (a.)
}

report = []
forced = {}
for w, ((s1, t1), (s2, t2)) in TWO_FORMS.items():
    p1 = token_phonemes(s1, t1) if s1 else t1
    p2 = token_phonemes(s2, t2) if s2 else t2
    forced[w] = (p1, p2)
    report.append(f"{w}: 1) /{p1}/  2) /{p2}/  (기본: /{token_phonemes(w + '.', w)}/)")
for w, (s, t) in ONE_FORM.items():
    p = token_phonemes(s, t)
    forced[w] = (p, p)
    report.append(f"{w}: /{p}/  (기본: /{token_phonemes(w + '.', w)}/)")


def synth(text, off=0):
    torch.manual_seed(zlib.crc32(text.encode("utf-8")) + off)
    chunks = [np.asarray(r.audio, dtype=np.float32) for r in pipe(text, voice=VOICE, speed=SPEED) if r.audio is not None]
    if not chunks:
        raise RuntimeError(f"no audio for {text!r}")
    return np.concatenate(chunks)


def synth_cut(word, off=0):
    """'Now say: word.' 로 읽힌 소리에서 word 구간만 잘라낸다 (모델이 준 단어별 시작·끝 시각)"""
    text = f"Now say: {word}."
    torch.manual_seed(zlib.crc32(text.encode("utf-8")) + off)
    for r in pipe(text, voice=VOICE, speed=SPEED):
        a = np.asarray(r.audio, dtype=np.float32)
        ts = [t for t in r.tokens if t.start_ts is not None]
        first, last = word.split()[0].lower(), word.split()[-1].lower()
        s_tok = [t for t in ts if t.text.strip(".,:!?").lower() == first][-1]
        e_tok = [t for t in ts if t.text.strip(".,:!?").lower() == last][-1]
        return a[max(0, int((s_tok.start_ts - 0.03) * SR)): min(len(a), int((e_tok.end_ts + 0.12) * SR))]
    raise RuntimeError(f"no audio for {text!r}")


def make(eng):
    """overrides 값: "cap", "cut", "plain:2" 처럼 방법[:씨앗 번호]"""
    method, _, off = OVR.get(eng.lower(), "plain").partition(":")
    off = int(off or 0)
    if method == "cap":
        return synth(eng[0].upper() + eng[1:] + ".", off)
    if method == "cut":
        return synth_cut(eng, off)
    return synth(eng, off)


def tidy(a):
    """앞뒤 무음 자르기 + 소리 크기 맞추기"""
    peak = float(np.max(np.abs(a))) or 1.0
    idx = np.where(np.abs(a) > peak * 0.02)[0]
    pad = int(0.04 * SR)
    a = a[max(0, idx[0] - pad): min(len(a), idx[-1] + pad)] if len(idx) else a
    rms = float(np.sqrt(np.mean(a ** 2))) or 1e-6
    a = a * (0.11 / rms)
    pk = float(np.max(np.abs(a)))
    if pk > 0.95:
        a = a * (0.95 / pk)
    fade = int(0.005 * SR)
    a[:fade] *= np.linspace(0, 1, fade)
    a[-fade:] *= np.linspace(1, 0, fade)
    return a


def silence(sec):
    return np.zeros(int(sec * SR), dtype=np.float32)


def write_mp3(path, a, kbps=64):
    pcm = (np.clip(a, -1, 1) * 32767).astype("<i2").tobytes()
    enc = lameenc.Encoder()
    enc.set_bit_rate(kbps)
    enc.set_in_sample_rate(SR)
    enc.set_channels(1)
    enc.set_quality(2)
    data = enc.encode(pcm) + enc.flush()
    with open(path, "wb") as f:
        f.write(data)


rows = list(csv.DictReader(open(words_csv, encoding="utf-8-sig")))
by_day = {}
for r in rows:
    by_day.setdefault(int(r["회차"]), []).append(r)

GAP_REPEAT, GAP_NEXT, LEAD = 0.7, 1.6, 0.6
os.makedirs(out_root, exist_ok=True)
for day in sorted(by_day):
    items = sorted(by_day[day], key=lambda r: int(r["번호"]))
    d_dir = os.path.join(out_root, str(day))
    os.makedirs(os.path.join(d_dir, "w"), exist_ok=True)
    seq = [silence(LEAD)]
    t = LEAD
    cues = []
    for r in items:
        eng = r["영어"].strip()
        key = eng.lower()
        if key in forced:
            p1, p2 = forced[key]
            a1 = tidy(synth(f"[{eng}](/{p1}/)"))
            a2 = a1 if p2 == p1 else tidy(synth(f"[{eng}](/{p2}/)"))
        else:
            a1 = tidy(make(eng))
            a2 = a1
        # 단어 하나 파일
        one = a1 if a2 is a1 else np.concatenate([a1, silence(0.5), a2])
        write_mp3(os.path.join(d_dir, "w", f"{int(r['번호']):02d}.mp3"), np.concatenate([silence(0.08), one]))
        # 회차 전체에 이어 붙이기
        start = t
        part = np.concatenate([a1, silence(GAP_REPEAT), a2])
        seq.append(part)
        t += len(part) / SR
        cues.append({"n": int(r["번호"]), "s": round(start, 3), "e": round(t, 3)})
        seq.append(silence(GAP_NEXT))
        t += GAP_NEXT
    full = np.concatenate(seq)
    write_mp3(os.path.join(d_dir, "all.mp3"), full)
    json.dump({"day": day, "duration": round(len(full) / SR, 2), "cues": cues},
              open(os.path.join(d_dir, "cues.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{day}회차: {len(items)}단어, {len(full)/SR/60:.1f}분", flush=True)

open(os.path.join(out_root, "pron_report.txt"), "w", encoding="utf-8").write(
    f"voice={VOICE} speed={SPEED}\n" + "\n".join(report) + "\n")
print("\n".join(report))
print("DONE", flush=True)
