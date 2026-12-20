"""교재에 적힌 한글 발음과 실제로 읽힌 발음기호를 소리 하나하나 맞대어, 어긋나는 낱말을 찾는다.
사용: hint_check.py <site> <회차 결과 폴더> [기준=0.5]"""
import sys, json, csv, glob, re, collections
site, work, TH = sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"; JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"; JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"
KV = {"ㅏ": "a", "ㅐ": "e", "ㅑ": "ja", "ㅒ": "je", "ㅓ": "A", "ㅔ": "e", "ㅕ": "jA", "ㅖ": "je", "ㅗ": "o", "ㅘ": "wa", "ㅙ": "we", "ㅚ": "we", "ㅛ": "jo", "ㅜ": "u", "ㅝ": "wA", "ㅞ": "we", "ㅟ": "wi", "ㅠ": "ju", "ㅡ": "U", "ㅢ": "Ui", "ㅣ": "i"}
VK = set("aeAouUi")
def kor(s):
    out = []
    for ch in s:
        c = ord(ch) - 0xAC00
        if 0 <= c < 11172:
            a, b, d = CHO[c // 588], KV[JUNG[c % 588 // 28]], JONG[c % 28]
            if a != "ㅇ": out.append(a)
            out += list(b)
            if d != " ": out.append("받침" + d)
    return out
X = {"A": "ei?", "I": "ai?", "O": "ou?", "W": "au", "Y": "oi"}
OK = {"i": "i", "ɪ": "i", "ᵻ": "iUAe", "ɛ": "e", "æ": "e", "ɑ": "ao", "ɔ": "oAa", "ʌ": "A", "ə": "AUa", "ɜ": "A", "u": "u", "ʊ": "u", "ᵊ": "AUiea", "e": "e", "a": "a", "o": "o"}
NEAR = {"ɪ": "eAU", "æ": "a", "ɑ": "A", "ʌ": "ao", "ə": "ieou", "ʊ": "Ao", "o": "A", "ɛ": "i", "i": "e"}
C = {"b": "ㅂㅃ", "d": "ㄷㄸ", "f": "ㅍㅎ", "h": "ㅎ", "k": "ㅋㄱㄲ", "l": "ㄹ", "m": "ㅁ", "n": "ㄴㅇ", "p": "ㅍㅂㅃ", "s": "ㅅㅆ", "t": "ㅌㅅㄷㄸㅊ", "v": "ㅂ", "z": "ㅈ", "ɡ": "ㄱㄲ", "ŋ": "ㅇㄴ", "ɹ": "ㄹ", "ʃ": "ㅅ", "ʒ": "ㅈㅅ", "ʤ": "ㅈ", "ʧ": "ㅊ", "θ": "ㅆㅅㄸ", "ð": "ㄷㄸ", "T": "ㄹㅌㄷㅅ", "j": "j", "w": "wu"}
def eng(p):
    out = []
    for ch in re.sub(r"[ˈˌː\s.,ʔ]", "", p):
        if ch in X:
            for q in re.findall(r".\??", X[ch]): out.append((q[0] if q[0] != "e" else "e", q.endswith("?"), ch))
        else: out.append((ch, False, ch))
    return out
def cost(x, y):
    x0, y0 = x[0], y.replace("받침", "")
    if x0 in OK: return 0 if y0 in OK[x0] else .5 if y0 in NEAR.get(x0, "") else 1 if y0 in VK else 3
    if x0 in C: return 0 if y0 in C[x0] else .5 if (x0, y0) in {("z", "ㅅ"), ("d", "ㅈ"), ("d", "ㅅ"), ("v", "ㅍ"), ("s", "ㅈ"), ("ð", "ㅅ"), ("d", "ㅌ"), ("ɡ", "ㅋ"), ("b", "ㅍ")} else 3 if y0 in VK else 1.2
    return 1
def skipx(x, prev):
    if x[1] or x[0] in "ɹᵊ": return 0
    return {"j": .3, "h": .5, "t": .4, "d": .4, "w": .5, "T": .4}.get(x[0], 1)
def skipy(Y, j):
    y = Y[j]; p = Y[j - 1] if j else ""; q = p.replace("받침", "")
    if y == "U": return 0
    if y.endswith("ㄹ") and (q == "ㄹ" or (j + 1 < len(Y) and Y[j + 1].endswith("ㄹ"))): return 0
    if y == "j" and q in "ㅅㅈㅊㅆ" and q: return 0
    if y in "iu" and q in ("ㅅ", "ㅈ", "ㅊ", "j"): return .1
    if y == "w" and q == "ㅅ": return 0
    if y == "A": return .15
    return .9
def align(X, Y):
    n, m = len(X), len(Y); D = [[0] * (m + 1) for _ in range(n + 1)]; B = {}
    for i in range(n + 1):
        for j in range(m + 1):
            if not i and not j: continue
            o = []
            if i: o.append((D[i - 1][j] + skipx(X[i - 1], None), "x"))
            if j: o.append((D[i][j - 1] + skipy(Y, j - 1), "y"))
            if i and j: o.append((D[i - 1][j - 1] + cost(X[i - 1], Y[j - 1]), "b"))
            D[i][j], B[i, j] = min(o)
    i, j, bad = n, m, []
    while i or j:
        k = B[i, j]
        if k == "b":
            c = cost(X[i - 1], Y[j - 1]); i -= 1; j -= 1
            if c: bad.append((X[i][2], Y[j], c))
        elif k == "x":
            i -= 1; c = skipx(X[i], None)
            if c: bad.append((X[i][2], "없음", c))
        else:
            j -= 1; c = skipy(Y, j)
            if c > .15: bad.append(("없음", Y[j], c))
    return D[n][m], bad[::-1]
R = []; tot = 0
for c in ("ep", "es", "mp", "ms", "cp"):
    H = {(int(r["회차"]), int(r["번호"])): r for r in csv.DictReader(open(f"{site}/data/words_{c}.csv", encoding="utf-8-sig"))}
    for f in glob.glob(f"{work}/{c}_*.json"):
        d = int(re.search(r"_(\d+)\.json", f)[1])
        for r in json.load(open(f, encoding="utf-8")):
            h = H[d, r["n"]]["발음"]; tot += 1; P = [x.strip() for x in r["phon"].split("|")]; K = [x for x in re.split(r"[,/()]| or ", h) if x.strip()]
            if len(P) == 1: s, b = min((align(eng(P[0]), kor(k)) for k in ([h] + K if len(K) > 1 else [h])), key=lambda z: z[0])
            else: s, b = max((min((align(eng(p), kor(k)) for k in K), key=lambda z: z[0]) for p in P), key=lambda z: z[0])
            R.append((s, c, d, r["n"], r["eng"], r["phon"], h, b))
G = collections.defaultdict(list)
for r in R:
    for a, b, w in r[7]:
        if w >= TH: G[a, b].append(r)
print("맞대어 본 낱말", tot, "| 어긋남 점수", TH, "이상", sum(r[0] >= TH for r in R))
json.dump([list(r) for r in R], open(work + "/hint.out", "w", encoding="utf-8"), ensure_ascii=False)
for k, v in sorted(G.items(), key=lambda z: -len(z[1])): print(f"[{k[0]}→{k[1]}] {len(v)}:", " ; ".join(f"{r[1]}{r[2]}-{r[3]} {r[4]} /{r[5]}/ {r[6]}" for r in v[:400]))
