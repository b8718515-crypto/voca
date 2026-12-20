"""엘보카 발음 MP3 만들기 + 받아쓰기 검사 (여러 교재, 회차별로 나눠 동시에, 다시 띄우면 이어서)

사용:
  python voca_pipeline.py plan <config.json>   발음 계획만 만들고 보여 준다 (빠름)
  python voca_pipeline.py run  <config.json>   일꾼 여러 개를 띄워 전부 만들고 검사한 뒤 교재별 보고서를 모은다

config.json: {"site", "cache", "work", "status", "done", "workers": 4, "threads": 3,
              "books": [{"code": "ep", "name": "엘보카 초등필수", "csv": ".../words_ep.csv"}]}

읽히는 방법
  이 목소리는 낱말 하나만 덜렁 읽히면 끝소리를 흐린다(strange -> strain, path -> pass).
  그래서 긴 문장 속에서 읽히고 그 낱말만 오려 낸다(long). 어려운 낱말 16개에서 통과가 2개 -> 15개로 늘었다.
검사 기준 (둘 다 통과해야 함)
  1) 받아쓰기: 힌트 없이 받아쓴 글자가 똑같거나, 발음 기호가 완전히 똑같을 때만 통과(seem = seam). 비슷하면 통과시키지 않는다.
     글자는 달라도 소리가 읽어야 할 발음에 더 가까우면(fine dust / find dust) 소리로 통과시키고 따로 표시한다.
  2) 소리 채점(grader.py): 소리 하나하나가 사전 발음과 맞아야 한다. 받아쓰기가 짐작으로 넘어가는 흠(infect -> in fact)을 잡는다.
  조금이라도 흠이 보이면 TRY의 다른 방법을 끝까지 해 보고 가장 좋은 소리를 고른다.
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
EAR_LIMIT = 1.0      # 발음 채점기에서 한 자리라도 이보다 크게 어긋나면 불합격 (정답을 아는 24쌍으로 정함)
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
               "by_ear": [[f"{r['day']}-{r['n']}", r["eng"], r["heard"][-1]] for r in rows if r["judge"] == "ear"],
               "ear_ok": sum(r["ear"] <= EAR_LIMIT for r in rows), "both_ok": sum(r["good"] for r in rows),
               "remaining": [r for r in rows if not r["good"]],
               "other_method": {f"{r['day']}-{r['n']} {r['eng']}": r["method"] for r in rows if r["method"] != "long:0"},
               "sound_list": [[f"{r['day']}-{r['n']}", r["eng"], r["heard"][-1]] for r in rows if r["judge"] == "sound"],
               "two_forms": [f"{r['day']}-{r['n']} {r['eng']}" for r in rows if r["kind"] == "two"],
               "forced": [f"{r['day']}-{r['n']} {r['eng']}" for r in rows if r["kind"] == "forced"]}
        put_json(os.path.join(TOOLS, f"report_{b['code']}.json"), rep)
        status(f"{b['code']} {b['name']}: 둘 다 통과 {rep['both_ok']} / {rep['total']} (받아쓰기 {rep['same_text'] + rep['same_sound']}, 발음 채점 {rep['ear_ok']}), 남음 {len(rep['remaining'])}")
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
    ("estimate", "NOUN"): "ˈɛstəmɪt",                                # 에스터밋: 동사(에스터메이트)와 또렷이 다르게
}
HINT = re.compile(r"\s*\((?:[a-z]{1,4}(?:[-,] ?[a-z]{1,4})*|be(?: [a-z])?|\d단어|뜻\d개|단수|복수|화제전환)\)")
# 사전 발음도 틀리지는 않지만 교재 한글 발음과 다른 낱말. 교재를 보며 듣는 학생에게 맞춘다.
BOOK = {
    "than": "ðˈæn", "cannot": "kˈænˌɑt", "exit": "ˈɛksət", "diverse": "dIvˈɜɹs", "diversity": "dIvˈɜɹsəTi",      # 댄, 캐낫, 엑싯, 다이버스, 다이버서티
    "financial": "fInˈænʃᵊl", "status": "stˈæTəs", "inherent": "ɪnhˈɪɹənt",                                        # 파이낸셜, 스태터스, 인히어런트
    "complex": "kəmplˈɛks", "installation": "ˌɪnstəlˈAʃən", "obstacle": "ˈɑbstəkᵊl",                                                       # 컴플렉스(복잡한), 인스털레이션, 압스터클
    "emit": "imˈɪt", "obvious": "ˈɑb.viəs",                                                                        # 이미트 / b가 빠지지 않게 끊어 적음
    "eraser": "ɪɹˈAsəɹ", "tremendous": "tɹɪmˈɛndəs", "embarrass": "ɪmbˈɛɹəs", "notorious": "nOtˈɔɹiəs", "proceed": "pɹOsˈid",      # 이레이서, 트리멘더스, 임배러스, 노토리어스, 프로시드
    "employee": "ɪmplˈYi", "economic": "ˌikənˈɑmɪk", "economical": "ˌikənˈɑməkᵊl", "president": "pɹˈɛzɪdᵊnt",                     # 임플로이, 이커나믹, 이커나미컬, 프레지던트
    "object": "ˈɑbʤɛkt", "substantial": "səbstˈænʃᵊl",                                                                                          # 압젝트, 섭스탠셜
    "amuse": "əmjˈuzz",                                                                                            # 끝소리 z가 약해 a moose처럼 들려서 강하게
}
# 구·문장 속에서 교재 발음과 다르게 들린 낱말. 소리를 재 보니 첫소리가 교재의 '이·오'보다 흐린 '어'에 가까웠다(emit smoke: 어밋).
# 모두 사전에 실린 발음이다.
CLEAR = {
    "emit": "imˈɪt", "emission": "ɪmˈɪʃən", "emotion": "ɪmˈOʃən", "emergency": "ɪmˈɜɹʤənsi", "effect": "ɪfˈɛkt", "effective": "ɪfˈɛktɪv", "election": "ɪlˈɛkʃən",
    "event": "ɪvˈɛnt", "equipped": "ɪkwˈɪpt", "establish": "ɪstˈæblɪʃ", "embarrassing": "ɪmbˈɛɹəsɪŋ", "environment": "ɪnvˈIɹənmᵊnt", "environmental": "ɪnvˌIɹənmˈɛntᵊl",
    "negotiate": "nɪɡˈOʃiˌAt", "neglect": "nɪɡlˈɛkt", "remark": "ɹɪmˈɑɹk", "remind": "ɹɪmˈInd", "report": "ɹɪpˈɔɹt", "religion": "ɹɪlˈɪʤᵊn", "believe": "bɪlˈiv", "behind": "bɪhˈInd", "defeat": "dɪfˈit",
    "obey": "ObˈA", "endure": "ɪndjˈʊɹ", "employee": "ɪmplˈYi", "economic": "ˌikənˈɑmɪk", "ancient": "ˈAnʃᵊnt",      # 오베이, 인듀어, 임플로이, 이커나믹, 에인션트
}
# 읽힐 글 자체를 바꾸는 것: 쉼표를 넣어 두 낱말이 엉겨 붙지 않게 (비저'ㄹ'익스텐션)
TEXT_FIX = {"visa extension": "visa, extension"}
# 구·문장 속 낱말을 교재 한글 발음에 맞춰 고정
PHRASE_FIX = {
    "consist of hydrogen and oxygen": ("consist", "kənsˈɪst"),                         # 컨시스트 (동사)
    "content with the result": ("content", "kəntˈɛnt"),                                 # 컨텐트 (형용사)
    "separate fact from opinion": ("separate", "sˈɛpəɹˌAt"),                            # 세퍼레이트 (동사)
    "associate cultural heritage with national identity": ("associate", "əsˈOsiˌAt"),   # 어소시에이트 (동사)
    "deliberate mistake": ("deliberate", "dəlˈɪbəɹət"),                                 # 딜리버릿 (형용사)
    "our school": ("our", "ˈWəɹ"),                                                      # 아워 (아르로 읽힘)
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
            fix, A, pos_ = PHRASE_FIX.get(eng.lower()), TEXT_FIX.get(eng.lower(), eng), 0
            it["A"] = A
            done = []
            for t in g2p(A)[1]:
                w = t.text
                ph = fix[1] if fix and w.lower() == fix[0].lower() else CLEAR[w.lower()] if w.lower() in CLEAR else t.phonemes if variants(w) and re.search("[ˈ]", t.phonemes or "") else None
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
                notes.append(f"{'구 교정' if fix or any(x.split()[0].lower() in CLEAR for x in done) else '구 고정'} {tag}: {', '.join(done)} 교재 {ko}")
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

sys.path.insert(0, TOOLS)
import grader  # noqa: E402
import phone_ear  # noqa: E402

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
    # 앞 문장이 모음으로 끝나 잡소리가 덜 묻는다 (is: distract -> 즈디스트랙트)
    "me": ("Listen carefully, take your time, and then repeat after me: ", " Good job. Let's keep going."),
    "metail": ("Listen carefully, take your time, and then repeat after me: ", ""),
    "verb": ("Now let's look at this verb, and say it together with me: ", " Good job. Let's keep going."),
    # 모음이 사람 녹음보다 흐린 낱말을 위해 더 넓게 찾을 때 쓰는 문장들
    "slow": ("Please listen very carefully. I will say the word slowly and clearly: ", " Good job. Let's keep going."),
    "pair": ("Submit, admit, permit, commit. And one more word for you today: ", " Good job. Let's keep going."),
    "short": ("Say it after me: ", " Good job. Let's keep going."),
    "story": ("The teacher smiled, pointed to the board, and read the new vocabulary word to the whole class: ", " Good job. Let's keep going."),
    "quiz": ("Are you ready for the quiz? Here we go. Question number three: ", " Good job. Let's keep going."),
}
# 방법 이름: 문장틀[@빠르기][+표기]:씨앗
#   +e: 'ɛ'를 'e'로 적는다. 이 목소리는 f·l·m 옆의 '에'를 '애'처럼 벌려 읽는데(infect -> in fact), e로 적으면 또렷한 '에'가 된다.
#   +t: 미국식으로 굴리는 't'(T)를 또렷한 t로 적는다 (status, settle)
#   +u: 힘주는 '어'(ʌ)를 ə로 적는다. 이 목소리는 ʌ를 '아'에 가깝게 벌리는데(rub -> 랍), ə로 적으면 가운데 '어'가 된다
#   +i: 첫 모음 'ɪ'를 i로 적는다 (except를 accept와 확실히 다르게)
TRY = ["long:0", "long2:0", "tail:0", "tail2:0", "me:0", "metail:0", "me+e:0", "me+t:0", "metail+e:0", "metail+t:0", "long+e:0", "long2+e:0", "me@0.9:0", "metail@0.9:0",
       "me@0.9+e:0", "me@0.9+t:0", "long@0.85+e:0", "me+et:0", "me:1", "metail:1", "me+e:1", "long2:1", "me@0.85:0", "me:2", "me@0.9:1", "metail@0.85+e:0", "long:1", "verb:0", "verb@0.9:0", "cap:0"]

# 두 검사는 통과했지만, 소리를 짐작 없이 그대로 적어 보니 앞에 다른 소리가 살짝 묻거나(extract 앞의 '드')
# 끝소리가 약했던(hatch, chop) 낱말. 같은 두 검사를 통과하는 방법 가운데 가장 또렷한 것을 먼저 쓴다.
# 또렷함 = (있어야 할 소리가 있을 가능성) - (빠졌거나 다른 소리가 끼었을 가능성). 일부러 틀리게 읽힌 hat, chob은 -7~-9였다.
PREFER = {("cp", 4, 1): "me+e:0", ("cp", 4, 16): "long2:0", ("cp", 12, 30): "tail2:0", ("ep", 1, 43): "metail+u:0", ("ep", 2, 5): "me:2", ("ep", 2, 9): "verb:2", ("ep", 2, 17): "slow@0.9:4", ("ep", 4, 6): "verb:2", ("ep", 9, 3): "story:3", ("ep", 10, 5): "story:4", ("ep", 10, 7): "me@0.85:2", ("ep", 10, 10): "verb@0.85:4", ("ep", 11, 2): "me@0.85:1", ("ep", 11, 14): "verb:4", ("ep", 11, 39): "tail:1", ("es", 2, 19): "me@0.85:1", ("es", 2, 38): "short+u:1", ("es", 3, 2): "long2:0", ("es", 3, 10): "long@0.9:0", ("es", 4, 2): "slow:1", ("es", 6, 2): "pair+u:0", ("es", 6, 13): "metail+e:0", ("es", 6, 21): "cap:0", ("es", 10, 4): "metail+e:0", ("es", 10, 6): "short+i:1", ("es", 10, 8): "verb:4", ("es", 11, 42): "verb:1", ("mp", 2, 15): "story+e:1", ("mp", 4, 16): "tail:0", ("mp", 5, 25): "long2:0", ("mp", 5, 39): "long2:2", ("mp", 8, 23): "tail2:1", ("mp", 9, 25): "tail2:0", ("mp", 12, 38): "me@0.85:2", ("ms", 3, 1): "me:1", ("ms", 3, 38): "story+e:1", ("ms", 3, 39): "me@0.9:0", ("ms", 6, 13): "metail@0.9:0", ("ms", 7, 1): "metail:1", ("ms", 7, 35): "story:1", ("ms", 10, 8): "long2+e:0", ("ms", 11, 41): "tail:0", ("ms", 11, 47): "tail2:0"}


def speak(text, off, speed=1.0):
    torch.manual_seed(zlib.crc32(text.encode("utf-8")) + off)
    return list(pipe(text, voice=VOICE, speed=speed))


def still(a, lo, hi, need, level=0.005):
    """lo~hi초에서 need초 넘게 조용한 구간들 [(시작, 끝)]"""
    f, th = 240, level * float(np.abs(a).max())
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


def carried(text, which, off, speed=1.0):
    pre, post = CARRIER[which]
    rs = speak(pre + text + ("" if text.endswith((".", "?", "!")) else ".") + post, off, speed)
    if len(rs) != 1:
        raise RuntimeError("문장이 나뉨")
    a, T = np.asarray(rs[0].audio, np.float32), rs[0].tokens
    i = max(k for k, t in enumerate(T) if t.text == ":")
    j = max(k for k in range(len(T) - 1) if T[k].text == "Good" and T[k + 1].text == "job") if post else len(T)
    inside = [t for t in T[i + 1:j] if t.start_ts is not None and re.search(r"\w", t.text)]
    before = [t for t in T[:i] if t.end_ts is not None and re.search(r"\w", t.text)][-1].end_ts
    s, e, nxt = inside[0].start_ts, inside[-1].end_ts, T[j].start_ts if post else len(a) / SR
    left, right = still(a, before - 0.02, s + 0.06, 0.03, 0.01), still(a, e - 0.02, nxt + 0.02, 0.12)
    if not left:
        raise RuntimeError("앞말과 붙어 읽힘")
    x0 = max(left[-1][0], left[-1][1] - 480)          # 낱말 바로 앞의 조용한 틈에서 자른다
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


def clean_head(a):
    """낱말 앞에 조용한 틈을 두고 떨어져 있는 작은 잡소리(앞 문장의 끝소리)를 잘라 낸다"""
    f = 120
    lv = np.abs(a[:len(a) // f * f]).reshape(-1, f).max(1) / (np.abs(a).max() or 1)
    on = next((i for i in range(len(lv) - 2) if lv[i] > 0.18 or (lv[i:i + 6] > 0.06).all()), 0)
    i = on
    while i > 0 and not (i >= 3 and (lv[i - 3:i] < 0.012).all()):
        i -= 1
    if i == 0 or not (lv[:i] > 0.012).any():
        return a
    b = a[max(0, i * f - 360):].copy()
    b[:f] *= np.linspace(0, 1, f, dtype=np.float32)
    return b


def respell(text, kinds):
    """발음을 전부 기호로 적으면서 '에'(e)나 't'를 또렷한 표기로 바꾼다. 바꿀 것이 없으면 None"""
    T = pipe.g2p(CARRIER["long"][0] + text + ("" if text[-1] in ".?!" else "."))[1]
    T = T[max(k for k, t in enumerate(T) if t.text == ":") + 1:]
    changed, out = set(), ""
    for t in T:
        ph = t.phonemes or ""
        if "e" in kinds and "ˈɛ" in ph and "ˈɛɹ" not in ph:
            ph, _ = ph.replace("ˈɛ", "ˈe"), changed.add("e")
        if "t" in kinds and "T" in ph:
            ph, _ = ph.replace("T", "t"), changed.add("t")
        if "u" in kinds and re.search("[ˈˌ]ʌ", ph):
            ph, _ = re.sub("([ˈˌ])ʌ", r"\1ə", ph), changed.add("u")
        if "i" in kinds and re.match("[ˈˌ]?ɪ", ph):
            ph, _ = re.sub("^([ˈˌ]?)ɪ", r"\1i", ph, count=1), changed.add("i")
        out += (f"[{t.text}](/{ph}/)" if ph and re.search(r"\w", t.text) else t.text) + (t.whitespace or "")
    return out.strip() if changed == set(kinds) else None


def clip(text, how):
    m, off = how.split(":")
    if "+" in m:
        m, kinds = m.split("+")
        text = respell(text, kinds)
        if not text:
            raise RuntimeError("바꿀 표기 없음")
    p = os.path.join(CACHE, "v2_" + hashlib.sha1(f"{VOICE}|{m}|{off}|{text}".encode("utf-8")).hexdigest()[:24] + ".npy")
    if os.path.exists(p):
        return clean_head(np.load(p))
    if m == "cap":
        t = text[0].upper() + text[1:]
        a = np.concatenate([np.asarray(r.audio, np.float32) for r in speak(t if t[-1] in ".?!" else t + ".", int(off))])
    else:
        base, _, sp = m.partition("@")
        a = carried(text, base, int(off), float(sp or 1))
    a = tidy(a)
    buf = io.BytesIO()
    np.save(buf, a)
    put(p, buf.getvalue())
    return clean_head(a)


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


def spoken(it):
    """읽어야 할 발음 기호. 두 발음 단어는 ' | '로 나눈다"""
    out = []
    for x in (it["A"], it["B"]):
        if x:
            out.append("|") if out else None
            T = pipe.g2p(CARRIER["long"][0] + x + ("" if x[-1] in ".?!" else "."))[1]
            T = T[max(k for k, t in enumerate(T) if t.text == ":") + 1:]
            out += [t.phonemes for t in T if t.phonemes and re.search(r"\w", t.text)]
    return " ".join(out)


def ear_item(a, b, data, phon):
    """낱말 하나의 채점. 두 발음 단어는 앞뒤 소리를 따로 들려주고 더 나쁜 쪽을 점수로 한다"""
    if b is None:
        return ear(data, phon)
    r = [ear(mp3(np.concatenate([hush(0.08), x])), p.strip()) for x, p in zip((a, b), phon.split("|"))]
    return max(r, key=lambda x: x[0])


def ear(data, phon):
    """발음 채점기: (가장 크게 어긋난 정도, [(정도, 종류, 자리, 들린 소리)])"""
    cp = os.path.join(CACHE, "asr", f"ear4_{hashlib.sha1(data + phon.encode('utf-8')).hexdigest()[:24]}.json")
    if not os.path.exists(cp):
        top, _ = grader.grade(phone_ear.logp(decode_audio(io.BytesIO(data), sampling_rate=16000)), grader.targets(phon))
        put_json(cp, top[:4], indent=None)
    top = json.load(open(cp, encoding="utf-8"))
    return (top[0][0] if top else 0.0), top


def closer(data, phon, heard):
    """받아쓴 글자가 다를 때: 실제 소리가 '읽어야 할 발음'과 '받아쓴 말의 발음' 중 어느 쪽에 더 가까운가.
    fine dust를 find dust로 적은 것처럼 글자만 다른 것은 여기서 가려진다. 읽어야 할 발음 쪽이거나 똑같으면 True"""
    lp = phone_ear.logp(decode_audio(io.BytesIO(data), sampling_rate=16000))
    mine = grader.grade(lp, grader.targets(phon))[1]
    for h in heard:
        alt = " ".join(t.phonemes for t in pipe.g2p(h)[1] if t.phonemes and re.search(r"\w", t.text)) if re.search(r"\w", h) else ""
        tg = grader.targets(alt) if alt else []
        if tg and grader.grade(lp, tg)[1] < mine - 0.3:
            return False
    return True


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
        best, tried, ph = None, [], spoken(it)
        for how in ([PREFER[(code, day, it["n"])]] if (code, day, it["n"]) in PREFER else []) + TRY:
            if how.startswith("cap") and it["kind"] != "plain":
                continue
            try:
                a, b, data = one_file(it, how)
            except Exception as ex:  # noqa: BLE001
                tried.append(f"{how}=오류 {ex}")
                continue
            worst, top = ear_item(a, b, data, ph)
            cut = chopped(a) or (b is not None and chopped(b))
            # 채점기에서 떨어지면 받아쓰기는 건너뛰어 시간을 아낀다 (지금까지 중 가장 나은 것만 받아쓰기)
            v, heard = listen(data, it["eng"]) if worst <= EAR_LIMIT or best is None else ("no", ["-"])
            if v == "no" and worst <= EAR_LIMIT and heard != ["-"] and closer(data, ph.replace("|", " "), heard):
                v = "ear"            # 글자는 다르게 적었지만 소리는 읽어야 할 발음이 맞음
            good = v != "no" and worst <= EAR_LIMIT and not cut
            tried.append(f"{how}={heard[-1]} 어긋남 {worst}" + (f" {top[0][1]} {top[0][2]}→{top[0][3]}" if top else "") + (" 끝이 잘림" if cut else ""))
            rank = (not good, cut, worst > 3, v == "no", v == "ear", worst)
            if best is None or rank < best[0]:
                best = (rank, how, a, b, data, v, heard, worst, top)
            if good and v != "ear" and worst == 0:      # 작은 흠이라도 보이면 더 좋은 소리가 있는지 끝까지 찾아본다
                break
        good, (_, how, a, b, data, v, heard, worst, top) = not best[0][0], best
        if heard == ["-"]:
            v, heard = listen(data, it["eng"])
        put(os.path.join(folder, "w", f"{it['n']:02d}.mp3"), data)
        b = a if b is None else b
        d1, d2 = len(a) / SR, len(b) / SR
        part = np.concatenate([a, hush(0.7 if d1 < 1.5 else 0.7 + 0.2 * (d1 - 1.5)), b])
        cues.append({"n": it["n"], "s": round(t, 3), "e": round(t + len(part) / SR, 3)})
        gap = min(4.0, max(1.6, d2))      # 긴 문장일수록 따라 말할 시간을 더 준다
        seq += [part, hush(gap)]
        t += len(part) / SR + gap
        rows.append({"day": day, "n": it["n"], "eng": it["eng"], "kind": it["kind"], "method": how, "judge": v, "ear": worst, "ear_top": top[:2], "phon": ph,
                     "good": good, "heard": heard, "sec": round(d1, 2), "tried": tried if not good else len(tried)})
    full = np.concatenate(seq)
    put(os.path.join(folder, "all.mp3"), mp3(full))
    put_json(os.path.join(folder, "cues.json"), {"day": day, "duration": round(len(full) / SR, 2), "cues": cues}, indent=None)
    put_json(out, rows)
    bad = [r["eng"] for r in rows if not r["good"]]
    status(f"{code} {day}회차 끝: {len(rows) - len(bad)}/{len(rows)} 통과, {time.time() - t0:.0f}초" + (f", 남음 {bad}" if bad else ""))
