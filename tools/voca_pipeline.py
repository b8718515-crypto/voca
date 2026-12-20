"""엘보카 발음 MP3 만들기 + 받아쓰기 검사 (여러 교재, 회차별로 나눠 동시에, 다시 띄우면 이어서)

사용:
  python voca_pipeline.py plan <config.json>   발음 계획만 만들고 보여 준다 (빠름)
  python voca_pipeline.py run  <config.json>   일꾼 여러 개를 띄워 전부 만들고 검사한 뒤 교재별 보고서를 모은다

config.json: {"site", "cache", "work", "status", "done", "workers": 4, "threads": 3,
              "books": [{"code": "ep", "name": "엘보카 초등필수", "csv": ".../words_ep.csv"}]}

읽히는 방법
  이 목소리는 낱말 하나만 덜렁 읽히면 끝소리를 흐린다(strange -> strain, path -> pass).
  그래서 긴 문장 속에서 읽히고 그 낱말만 오려 낸다(long). 어려운 낱말 16개에서 통과가 2개 -> 15개로 늘었다.
검사 기준 (엄격)
  힌트 없이 받아쓴 글자가 똑같거나, 발음 기호가 완전히 똑같을 때만 통과(seem = seam). 비슷하면 통과시키지 않는다.
"""
import csv
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import zlib

MODE, CFG_PATH = sys.argv[1], sys.argv[2]
cfg = json.load(open(CFG_PATH, encoding="utf-8"))
SITE, CACHE, WORK = cfg["site"], cfg["cache"], cfg["work"]
TOOLS = os.path.join(SITE, "tools")
for d in (CACHE, os.path.join(CACHE, "asr"), WORK):
    os.makedirs(d, exist_ok=True)


def status(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    with open(cfg["status"], "a", encoding="utf-8") as f:
        f.write(line + "\n")


def put(path, data):
    """다 쓴 뒤 이름을 바꿔 넣는다 (중간에 꺼져도 반쪽 파일이 남지 않게)"""
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def put_json(path, obj, indent=1):
    put(path, json.dumps(obj, ensure_ascii=False, indent=indent).encode("utf-8"))


def lock(name):
    """같은 일이 두 번 떠도 하나만 돌게 하는 자물쇠"""
    import msvcrt
    f = open(os.path.join(WORK, name + ".lock"), "w")
    try:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        print("이미 돌고 있음:", name)
        sys.exit(0)
    return f


def shards():
    out = []
    for b in cfg["books"]:
        for d in sorted({i["day"] for i in json.load(open(os.path.join(TOOLS, f"plan_{b['code']}.json"), encoding="utf-8"))}):
            out.append((b["code"], d))
    return out


# ------------------------------------------------------------------ run: 일꾼 띄우기 + 보고서 모으기
if MODE == "run":
    _l = lock("main")
    n = int(cfg.get("workers", 4))
    env = dict(os.environ, OMP_NUM_THREADS=str(cfg.get("threads", 3)))
    status(f"시작: 회차 {len(shards())}개를 일꾼 {n}개로")
    ps = []
    for k in range(n):
        log = open(os.path.join(WORK, f"worker{k}.log"), "ab")
        ps.append(subprocess.Popen([sys.executable, "-I", "-X", "utf8", os.path.abspath(__file__), "worker", CFG_PATH, str(k), str(n)],
                                   env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=0x08000000))
    codes = [p.wait() for p in ps]
    missing = [s for s in shards() if not os.path.exists(os.path.join(WORK, f"{s[0]}_{s[1]}.json"))]
    if missing:
        status(f"[멈춤] 일꾼 종료 코드 {codes}, 못 끝낸 회차 {missing}")
        sys.exit(1)
    for b in cfg["books"]:
        rows = [r for s in shards() if s[0] == b["code"] for r in json.load(open(os.path.join(WORK, f"{s[0]}_{s[1]}.json"), encoding="utf-8"))]
        rep = {"code": b["code"], "name": b["name"], "total": len(rows),
               "same_text": sum(r["judge"] == "text" for r in rows), "same_sound": sum(r["judge"] == "sound" for r in rows),
               "remaining": [r for r in rows if r["judge"] == "no"],
               "other_method": {f"{r['day']}-{r['n']} {r['eng']}": r["method"] for r in rows if r["method"] != "long:0"},
               "sound_list": [[f"{r['day']}-{r['n']}", r["eng"], r["heard"][-1]] for r in rows if r["judge"] == "sound"],
               "two_forms": [f"{r['day']}-{r['n']} {r['eng']}" for r in rows if r["kind"] == "two"],
               "forced": [f"{r['day']}-{r['n']} {r['eng']}" for r in rows if r["kind"] == "forced"]}
        put_json(os.path.join(TOOLS, f"report_{b['code']}.json"), rep)
        status(f"{b['code']} {b['name']}: 통과 {rep['same_text'] + rep['same_sound']} / {rep['total']}, 남음 {len(rep['remaining'])}")
    put(cfg["done"], (time.strftime("%Y-%m-%d %H:%M:%S") + " 끝\n").encode("utf-8"))
    status("전체 끝")
    sys.exit(0)

# ------------------------------------------------------------------ 발음 사전
from misaki import en  # noqa: E402

g2p = en.G2P(trf=False, british=False, fallback=None)
LEX = g2p.lexicon
POSMAP = {"n": "NOUN", "v": "VERB", "a": "ADJ"}
# 사전에 없거나 사전이 두 품사를 똑같이 읽는 단어는 직접 정한다 (교재 표기 기준)
MANUAL = {
    ("ally", "VERB"): "əlˈI", ("resume", "NOUN"): "ɹˈɛzəmˌA", ("resume", "VERB"): "ɹəzˈum",
    ("conflict", "VERB"): "kənflˈɪkt",
    ("tear", "NOUN"): "tˈɪɹ", ("tear", "VERB"): "tˈɛɹ",              # 눈물(티어) / 찢다(테어)
    ("address", "NOUN"): "ˈædɹˌɛs", ("address", "VERB"): "ədɹˈɛs",
}
HINT = re.compile(r"\s*\((?:[a-z]{1,4}(?:[-,] ?[a-z]{1,4})*|be(?: [a-z])?|\d단어|뜻\d개|단수|복수|화제전환)\)")
# 사전 발음도 틀리지는 않지만 교재 한글 발음과 다른 낱말. 교재를 보며 듣는 학생에게 맞춘다.
BOOK = {
    "than": "ðˈæn", "cannot": "kˈænˌɑt", "exit": "ˈɛksət", "diverse": "dIvˈɜɹs", "diversity": "dIvˈɜɹsəTi",      # 댄, 캐낫, 엑싯, 다이버스, 다이버서티
    "financial": "fInˈænʃᵊl", "status": "stˈæTəs", "inherent": "ɪnhˈɪɹənt",                                        # 파이낸셜, 스태터스, 인히어런트
    "complex": "kəmplˈɛks", "installation": "ˌɪnstəlˈAʃən", "obstacle": "ˈɑbstəkᵊl",                                                       # 컴플렉스(복잡한), 인스털레이션, 압스터클
    "amuse": "əmjˈuzz",                                                                                            # 끝소리 z가 약해 a moose처럼 들려서 강하게
}
# 구·문장 속 낱말을 교재 한글 발음에 맞춰 고정
PHRASE_FIX = {
    "consist of hydrogen and oxygen": ("consist", "kənsˈɪst"),                         # 컨시스트 (동사)
    "content with the result": ("content", "kəntˈɛnt"),                                 # 컨텐트 (형용사)
    "separate fact from opinion": ("separate", "sˈɛpəɹˌAt"),                            # 세퍼레이트 (동사)
    "associate cultural heritage with national identity": ("associate", "əsˈOsiˌAt"),   # 어소시에이트 (동사)
    "deliberate mistake": ("deliberate", "dəlˈɪbəɹət"),                                 # 딜리버릿 (형용사)
    "financial reward": ("financial", "fInˈænʃᵊl"),                                     # 파이낸셜
    "how long does it take from seoul to busan?": ("Busan", "busˈɑn"),                  # 부산 (사전에 없어 '뷰선'으로 읽힘)
}


def lex_entry(w):
    return LEX.golds.get(w.lower()) or LEX.silvers.get(w.lower())


def phon_for(word, pos):
    if (word.lower(), pos) in MANUAL:
        return MANUAL[(word.lower(), pos)]
    e = lex_entry(word)
    return (e.get(pos) or e.get("DEFAULT")) if isinstance(e, dict) else e


def pos_groups(pron):
    """'n. v. 칸텐트 a. 컨텐트' -> [['n','v'], ['a']]"""
    groups, prev = [], False
    for tok in pron.split():
        mark = re.fullmatch(r"(?:[nva]\.)+", tok) is not None
        if mark:
            letters = re.findall(r"[nva]", tok)
            if prev:
                groups[-1].extend(letters)
            else:
                groups.append(letters)
        prev = mark
    return groups


def korean_pos(meaning):
    m = re.sub(r"\([^)]*\)", "", HINT.sub("", meaning))
    tags = set()
    for s in (x.strip(" ~") for x in re.split(r"[,/]", m)):
        if s:
            tags.add("VERB" if s.endswith("다") else "ADJ" if re.search(r"(한|인|의|운|는|된|던|은)$", s) else "NOUN")
    return tags.pop() if len(tags) == 1 else None


# 한글 발음과 발음 기호를 같은 글자로 바꿔 견준다
_V = ["a", "e", "ya", "ye", "o", "e", "yo", "ye", "O", "wa", "we", "we", "yO", "u", "wo", "we", "wi", "yu", "", "i", "i"]
_I = ["g", "g", "n", "d", "d", "r", "m", "b", "b", "s", "s", "", "j", "j", "c", "k", "t", "p", "h"]
_F = ["", "k", "k", "k", "n", "n", "n", "t", "r", "k", "m", "p", "s", "t", "p", "h", "m", "p", "p", "s", "s", "n", "t", "c", "k", "t", "p", "h"]
_P = {"æ": "e", "ɛ": "e", "ə": "o", "ʌ": "o", "ᵊ": "", "ɪ": "i", "ᵻ": "i", "ɑ": "a", "ɔ": "O", "ɜ": "o", "ʊ": "u", "A": "ei", "I": "ai", "O": "O", "W": "au",
      "Y": "Oi", "f": "p", "v": "b", "θ": "s", "ð": "d", "z": "j", "ʃ": "s", "ʒ": "j", "ʤ": "j", "ʧ": "c", "ŋ": "n", "l": "r", "ɹ": "r", "T": "r", "ɡ": "g", "j": "y"}


def closeness(p, ko):
    h = "".join(_I[n // 588] + _V[n % 588 // 28] + _F[n % 28] for n in (ord(c) - 0xAC00 for c in ko) if 0 <= n < 11172)
    q = "".join(_P.get(c, c) for c in re.sub(r"[ˈˌ]", "", p))
    return difflib.SequenceMatcher(None, q, h).ratio()


def strong(p):
    """문장 속에서 힘을 빼고 읽는 짧은 낱말(me, for, than)을 단어장답게 또박또박"""
    if "ˈ" in p:
        return p
    if "ˌ" in p:
        return p.replace("ˌ", "ˈ", 1)
    return re.sub(r"([AIOQWYaiuæɑɒɔəɛɜɪʊʌ])", r"ˈ\1", p, count=1)


def clear_i(p, ko):
    """첫 모음을 '어'로 흐려 읽는 낱말인데 교재 첫 글자가 ㅣ이면 '이'로 또렷하게 (effect 이펙트, except 익셉트).
    사전에 실린 표준 발음이고, affect/effect처럼 헷갈리는 짝을 구별할 수 있다."""
    m = re.match(r"[^AIOQWYaiuæɑɒɔəɛɜɪʊʌᵻˈ]*ə(?!ɹ)", p or "")
    k = next((ord(c) - 0xAC00 for c in ko if "가" <= c <= "힣"), None)
    return p[:m.end() - 1] + "ɪ" + p[m.end():] if m and k is not None and k % 588 // 28 == 20 else p


def variants(w):
    e = lex_entry(w)
    v = {k: x for k, x in e.items() if k != "None" and x} if isinstance(e, dict) else {}
    return v if len(set(v.values())) > 1 else {}


def make_plan(book):
    plan, notes = [], []
    for r in csv.DictReader(open(book["csv"], encoding="utf-8-sig")):
        eng = r["영어"].replace("’", "'").replace("‘", "'").strip()
        single = re.fullmatch(r"[A-Za-z][A-Za-z'-]*", eng) is not None
        it = {"day": int(r["회차"]), "n": int(r["번호"]), "eng": eng, "kind": "plain", "A": eng, "B": None}
        tag, groups, ko = f"{it['day']}-{it['n']} {eng}", pos_groups(r["발음"]), r["발음"]
        if single and len(groups) >= 2:
            p1, p2 = (phon_for(eng, POSMAP[x[0]]) for x in groups[:2])
            kos = [t for t in ko.split() if not re.fullmatch(r"(?:[nva]\.)+", t)]
            if len(kos) == 2:
                p1, p2 = clear_i(p1, kos[0]), clear_i(p2, kos[1])
            if p1 and p2 and p1 != p2:
                it.update(kind="two", A=f"[{eng}](/{p1}/)", B=f"[{eng}](/{p2}/)")
                notes.append(f"두 발음 {tag}: {groups[0][0]}=/{p1}/ {groups[1][0]}=/{p2}/ 교재 {ko}")
            else:
                notes.append(f"[확인 필요] 사전이 두 발음을 같게 읽음 {tag}: {p1} / {p2}")
        elif single:
            v, p, why = variants(eng), None, ""
            if eng.lower() in BOOK:
                p, why = BOOK[eng.lower()], "교재 발음"
            elif v:
                pos = korean_pos(r["뜻"])
                p = (v.get(pos) or v.get("DEFAULT")) if pos else v.get("DEFAULT")
                alt = max(v.values(), key=lambda x: closeness(x, ko))
                if closeness(alt, ko) - closeness(p, ko) >= 0.2:      # 교재 한글이 뚜렷하게 다른 쪽일 때만 (close 클로우즈)
                    p = alt
                why = f"여러 발음 중 고름({pos or '뜻 여러 개'}, 뜻 {r['뜻']})"
            else:
                q = g2p(f"The next word is: {eng}.")[1]
                q = q[max(k for k, t in enumerate(q) if t.text == ":") + 1].phonemes or ""
                if q and "ˈ" not in q:
                    p, why = strong(q), "또박또박"
                elif clear_i(q, ko) != q:
                    p, why = q, "첫소리 또렷이"
            if p:
                p = clear_i(p, ko)
                it.update(kind="forced", A=f"[{eng}](/{p}/)")
                notes.append(f"{why} {tag}: /{p}/ 교재 {ko}" + (f" 후보 {sorted(set(v.values()))}" if v else ""))
        else:
            fix, A, pos_ = PHRASE_FIX.get(eng.lower()), eng, 0
            done = []
            for t in g2p(eng)[1]:
                w = t.text
                ph = fix[1] if fix and w.lower() == fix[0].lower() else t.phonemes if variants(w) and re.search("[ˈ]", t.phonemes or "") else None
                at = A.find(w, pos_)
                if at < 0:
                    continue
                if ph:                                   # 앞뒤 문장이 달라져도 발음이 바뀌지 않게 못 박는다
                    A = A[:at] + f"[{w}](/{ph}/)" + A[at + len(w):]
                    pos_ = at + len(f"[{w}](/{ph}/)")
                    done.append(f"{w} /{ph}/")
                else:
                    pos_ = at + len(w)
            if done:
                it.update(kind="forced", A=A)
                notes.append(f"{'구 교정' if fix else '구 고정'} {tag}: {', '.join(done)} 교재 {ko}")
        plan.append(it)
    return plan, notes


if MODE == "plan":
    for book in cfg["books"]:
        plan, notes = make_plan(book)
        put_json(os.path.join(TOOLS, f"plan_{book['code']}.json"), plan, indent=0)
        print(f"== {book['code']} {book['name']}: {len(plan)}개")
        print("\n".join("   " + n for n in notes))
    sys.exit(0)

# ------------------------------------------------------------------ worker
import ctypes  # noqa: E402
import io  # noqa: E402

import lameenc  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from faster_whisper import WhisperModel, decode_audio  # noqa: E402
from kokoro import KPipeline  # noqa: E402

K, NW = int(sys.argv[3]), int(sys.argv[4])
_l = lock(f"worker{K}")
ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # 보통보다 낮은 우선순위
SR, VOICE = 24000, "af_heart"
pipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
_asr = {}
CARRIER = {
    "long": ("Listen carefully, and then repeat after me. The next word is: ", " Good job. Let's keep going."),
    "long2": ("Okay, are you ready? Please listen to this one, and say it out loud: ", " Good job. Now, here comes the next one."),
    # 뒤에 문장을 두지 않는다. 'I.', 'A.'처럼 쉬지 않고 다음 문장으로 넘어가 오려 낼 자리가 없는 말에 쓴다.
    "tail": ("Listen carefully, and then repeat after me. The next word is: ", ""),
    "tail2": ("Okay, are you ready? Please listen to this one, and say it out loud: ", ""),
}
TRY = ["long:0", "long2:0", "tail:0", "tail2:0", "long:1", "long2:1", "tail:1", "long:2", "cap:0", "long2:2", "long:3"]


def speak(text, off):
    torch.manual_seed(zlib.crc32(text.encode("utf-8")) + off)
    return list(pipe(text, voice=VOICE, speed=1.0))


def still(a, lo, hi, need):
    """lo~hi초에서 need초 넘게 조용한 구간들 [(시작, 끝)]"""
    f, th = 240, 0.005 * float(np.abs(a).max())
    runs, st = [], None
    i0, i1 = max(0, int(lo * SR) // f), min(len(a) // f, int(hi * SR) // f + 1)
    for i in range(i0, i1 + 1):
        q = i < i1 and np.abs(a[i * f:(i + 1) * f]).max() < th
        if q and st is None:
            st = i
        if not q and st is not None:
            if (i - st) * f / SR >= need:
                runs.append((st * f, i * f))
            st = None
    return runs


def quietest(a, lo, hi):
    lo, hi, f = max(0, int(lo * SR)), min(len(a), int(hi * SR)), 240
    if hi - lo < 2 * f:
        return lo
    return lo + int(np.argmin([np.mean(a[i:i + f] ** 2) for i in range(lo, hi - f, f)])) * f + f // 2


def carried(text, which, off):
    pre, post = CARRIER[which]
    rs = speak(pre + text + ("" if text.endswith((".", "?", "!")) else ".") + post, off)
    if len(rs) != 1:
        raise RuntimeError("문장이 나뉨")
    a, T = np.asarray(rs[0].audio, np.float32), rs[0].tokens
    i = max(k for k, t in enumerate(T) if t.text == ":")
    j = max(k for k in range(len(T) - 1) if T[k].text == "Good" and T[k + 1].text == "job") if post else len(T)
    inside = [t for t in T[i + 1:j] if t.start_ts is not None and re.search(r"\w", t.text)]
    before = [t for t in T[:i] if t.end_ts is not None and re.search(r"\w", t.text)][-1].end_ts
    s, e, nxt = inside[0].start_ts, inside[-1].end_ts, T[j].start_ts if post else len(a) / SR
    left, right = still(a, before - 0.02, s + 0.04, 0.05), still(a, e - 0.02, nxt + 0.02, 0.12)
    x0 = max(left[-1][0], left[-1][1] - 960) if left else quietest(a, before, s + 0.01)
    x1 = len(a) if not post else min(right[0][1], right[0][0] + 1440) if right else quietest(a, e + 0.35 * (nxt - e), nxt)
    return a[x0:x1]


def tidy(a):
    idx = np.where(np.abs(a) > 0.01 * np.abs(a).max())[0]
    p = int(0.05 * SR)
    a = a[max(0, idx[0] - p): idx[-1] + p].astype(np.float32).copy()
    a *= 0.11 / (float(np.sqrt(np.mean(a ** 2))) or 1e-6)
    pk = float(np.abs(a).max())
    if pk > 0.95:
        a *= 0.95 / pk
    f = 120
    a[:f] *= np.linspace(0, 1, f, dtype=np.float32)
    a[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
    return a


def clip(text, how):
    m, off = how.split(":")
    p = os.path.join(CACHE, "v2_" + hashlib.sha1(f"{VOICE}|{m}|{off}|{text}".encode("utf-8")).hexdigest()[:24] + ".npy")
    if os.path.exists(p):
        return np.load(p)
    if m == "cap":
        t = text[0].upper() + text[1:]
        a = np.concatenate([np.asarray(r.audio, np.float32) for r in speak(t if t[-1] in ".?!" else t + ".", int(off))])
    else:
        a = carried(text, m, int(off))
    a = tidy(a)
    buf = io.BytesIO()
    np.save(buf, a)
    put(p, buf.getvalue())
    return a


def chopped(a):
    """끝이 소리 한가운데서 잘렸는가 (마지막 15ms가 가장 큰 소리의 12%를 넘음). 받아쓰기는 이걸 못 잡는다."""
    b = np.abs(a)
    i = np.where(b > 0.01 * b.max())[0][-1]
    return b[max(0, i - 360):i + 1].max() > 0.12 * b.max()


def hush(sec):
    return np.zeros(int(sec * SR), np.float32)


def mp3(a):
    enc = lameenc.Encoder()
    enc.set_bit_rate(64)
    enc.set_in_sample_rate(SR)
    enc.set_channels(1)
    enc.set_quality(2)
    return bytes(enc.encode((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes()) + enc.flush())


def hear(data, model):
    cp = os.path.join(CACHE, "asr", f"v2_{model}_{hashlib.sha1(data).hexdigest()[:24]}.txt")
    if os.path.exists(cp):
        return open(cp, encoding="utf-8").read()
    if model not in _asr:
        _asr[model] = WhisperModel(model, device="cpu", compute_type="int8")
    x = decode_audio(io.BytesIO(data), sampling_rate=16000)
    x = np.concatenate([np.zeros(8000, np.float32), x, np.zeros(8000, np.float32)])
    segs, _ = _asr[model].transcribe(x, language="en", beam_size=5, vad_filter=False,
                                     condition_on_previous_text=False, without_timestamps=True)
    t = " ".join(s.text for s in segs).strip()
    put(cp, t.encode("utf-8"))
    return t


def letters(s):
    return re.sub(r"[^a-z]", "", s.lower())


def sounds(s):
    try:
        p = g2p(s)[0] or ""
    except Exception:  # noqa: BLE001
        return ""
    p = re.sub(r"[ˈˌ\s.,!?;:'\"…—-]", "", p)
    return "" if "❓" in p else p.replace("ʌ", "ə").replace("ɐ", "ə").replace("ᵊ", "ə").replace("ᵻ", "ɪ")


def judge(heard, target):
    if letters(heard) and letters(heard) in (letters(target), letters(target) * 2):
        return "text"
    h, t = sounds(heard), sounds(target)
    return "sound" if h and h in (t, t * 2) else "no"


def listen(data, target):
    """(판정, 들은 말들). 작은 모델이 맞히면 통과, 아니면 큰 모델로 한 번 더"""
    heard = []
    for m in ("base.en", "small.en"):
        heard.append(hear(data, m))
        v = judge(heard[-1], target)
        if v != "no":
            return v, heard
    return "no", heard


def one_file(it, how):
    a = clip(it["A"], how)
    b = clip(it["B"], how) if it["B"] else None
    return a, b, mp3(np.concatenate([hush(0.08), a] + ([hush(0.5), b] if it["B"] else [])))


for idx, (code, day) in enumerate(shards()):
    out = os.path.join(WORK, f"{code}_{day}.json")
    if idx % NW != K or os.path.exists(out):
        continue
    t0 = time.time()
    plan = [i for i in json.load(open(os.path.join(TOOLS, f"plan_{code}.json"), encoding="utf-8")) if i["day"] == day]
    folder = os.path.join(SITE, code, str(day))
    os.makedirs(os.path.join(folder, "w"), exist_ok=True)
    rows, seq, t, cues = [], [hush(0.6)], 0.6, []
    for it in sorted(plan, key=lambda i: i["n"]):
        best = None
        tried = []
        for how in TRY:
            if how.startswith("cap") and it["kind"] != "plain":
                continue
            try:
                a, b, data = one_file(it, how)
            except Exception as ex:  # noqa: BLE001
                tried.append(f"{how}=오류 {ex}")
                continue
            v, heard = listen(data, it["eng"])
            cut = chopped(a) or (b is not None and chopped(b))
            tried.append(f"{how}={heard[-1]}" + ("(끝이 잘림)" if cut else ""))
            if cut:
                v = "no"
            if best is None or v != "no":
                best = (how, a, b, data, v, heard)
            if v != "no":
                break
        how, a, b, data, v, heard = best
        put(os.path.join(folder, "w", f"{it['n']:02d}.mp3"), data)
        b = a if b is None else b
        d1, d2 = len(a) / SR, len(b) / SR
        part = np.concatenate([a, hush(0.7 if d1 < 1.5 else 0.7 + 0.2 * (d1 - 1.5)), b])
        cues.append({"n": it["n"], "s": round(t, 3), "e": round(t + len(part) / SR, 3)})
        gap = min(4.0, max(1.6, d2))      # 긴 문장일수록 따라 말할 시간을 더 준다
        seq += [part, hush(gap)]
        t += len(part) / SR + gap
        rows.append({"day": day, "n": it["n"], "eng": it["eng"], "kind": it["kind"], "method": how, "judge": v,
                     "heard": heard, "sec": round(d1, 2), "tried": tried if v == "no" else len(tried)})
    full = np.concatenate(seq)
    put(os.path.join(folder, "all.mp3"), mp3(full))
    put_json(os.path.join(folder, "cues.json"), {"day": day, "duration": round(len(full) / SR, 2), "cues": cues}, indent=None)
    put_json(out, rows)
    bad = [r["eng"] for r in rows if r["judge"] == "no"]
    status(f"{code} {day}회차 끝: {len(rows) - len(bad)}/{len(rows)} 통과, {time.time() - t0:.0f}초" + (f", 남음 {bad}" if bad else ""))
