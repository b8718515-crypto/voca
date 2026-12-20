"""발음 채점기: 읽어야 할 발음 기호와 실제 소리를 20ms 칸마다 맞춰 보고, 어느 소리가 얼마나 어긋났는지 찾는다.

어긋난 정도 = 그 자리에서 가장 그럴듯한 소리와 '읽어야 할 소리'의 차이를 더한 값. 0이면 완벽, 클수록 다른 소리.
 - 바뀜: 읽어야 할 소리 자리에 다른 소리가 들림 (ɛ 자리에 æ)
 - 끼어듦: 없어야 할 자리에 소리가 들림 (distract 앞의 z)
힘을 빼고 읽는 모음, 미국식 ㄹ 소리(t가 ɾ로), 영미 표기 차이처럼 뜻이 안 바뀌는 차이는 같은 소리로 본다.
"""
import re

import numpy as np
import phone_ear as E

U = ["ə", "ɐ", "ᵻ", "ʌ", "ɪ", "ʊ", "ɛ", "i", "iː", "e"]                     # 힘 빼고 읽는 모음은 서로 바꿔 들려도 괜찮다
V = {"æ": ["æ", "a", "æː", "aː"], "ɛ": ["ɛ", "e", "e̞", "ɛː"], "e": ["ɛ", "e", "e̞", "ɛː"], "ɪ": ["ɪ", "ᵻ", "i"], "i": ["iː", "i"], "ʌ": ["ʌ", "ɐ", "ə", "ɑ", "a", "aː"],
     "ə": ["ə", "ʌ", "ɐ"], "ɑ": ["ɑː", "ɑ", "ɒ", "ɔː", "ɔ", "aː", "a"], "ɔ": ["ɔː", "ɔ", "ɑː", "ɑ", "ɒ", "oː", "o"], "ʊ": ["ʊ", "u", "ɵ", "o", "oː", "ʌ", "ə", "ɔ", "ɐ"], "u": ["uː", "u", "ʉ", "ʉː"],
     "A": ["eɪ", "e", "eː", "ɛɪ"], "I": ["aɪ", "ai", "aɪə", "aɪɚ", "ɑɪ"], "O": ["oʊ", "o", "oː", "əʊ", "eʊ"], "W": ["aʊ", "au"], "Y": ["ɔɪ", "oɪ", "ɔø"], "ᵻ": ["ɪ", "ᵻ", "ə"]}
R = ["ɹ", "r", "ɚ"]
RV = {"ɑɹ": ["ɑːɹ", "ɑː", "ɑ", "a", "ɔːɹ"], "ɔɹ": ["ɔːɹ", "oːɹ", "ɔː", "oː", "o", "ɔ"], "ɛɹ": ["ɛɹ", "ɛ", "e", "eə"], "ɪɹ": ["ɪɹ", "ɪ", "i", "iː", "iə"],
      "ʊɹ": ["ʊɹ", "ʊ", "ɔːɹ", "oːɹ", "uː", "ɜː"], "ɜɹ": ["ɜː", "ɚ", "ʊɹ", "ɜ"], "əɹ": ["ɚ", "ɜː", "ə", "ɐ", "ɜ"]}
C = {"p": ["p", "ph", "pʰ"], "k": ["k", "kh", "kʰ"], "t": ["t", "ɾ", "r", "ʔ", "tː", "th", "tʰ"], "T": ["ɾ", "r", "t", "d"], "d": ["d", "ɾ"], "ɡ": ["ɡ"], "ʧ": ["tʃ"], "ʤ": ["dʒ"], "l": ["l", "əl", "lː", "l̩"], "ɹ": R, "h": ["h", "ɦ"], "j": ["j"], "w": ["w", "ʍ"]}
col = {}


def ids(toks):
    return [E.VOC[t] for t in toks if t in E.VOC]


def targets(p):
    """misaki 발음 기호 -> [(이름, 검사기 기호 번호들, 없어도 되는가)]
    사람 녹음도 그렇게 들리는 것만 '없어도 됨'이나 '같은 소리'로 봐준다."""
    VOW = "AIOWYaeiuæɑɔəɛɜɪʊʌᵊᵻ"
    p = re.sub(rf"([^{VOW}ˈˌ\s])([ˈˌ]?)\1", r"\1\2~\1", p)                  # unknown의 nn처럼 겹친 자음은 한 번만 들려도, 두 번 들려도 된다
    p = re.sub(r"[.,!?;:'\"…—\-\s]+", " ", p).strip()
    out, i, stress = [], 0, False
    if re.match(rf"[ˈˌ]?[{VOW}]", p):
        out.append(("ʔ", ids(["ʔ"]), True))                                       # 모음으로 시작하는 말 앞의 목 트임 소리는 영어에서 자연스럽다
    while i < len(p):
        if p[i] == "~":                                                          # 바로 다음 자음은 없어도 된다
            t = ids(C.get(p[i + 1], [p[i + 1]]))
            out.append((p[i + 1], t, True))
            i += 2
            continue
        c, two = p[i], p[i:i + 2]
        if c in "ˈˌ":
            stress = True
            i += 1
            continue
        if c == " ":
            i += 1
            continue
        prev = next((x for x in reversed(p[:i]) if x not in " ˈˌ"), "")
        nxt = next((x for x in p[i + 1:] if x not in " ˈˌ"), "")
        if two in RV:
            s = RV[two] if stress else RV[two] + (U + R if two == "əɹ" else [])     # different -> 디프런트
            out += [(two, ids(s), False), ("ɹ", ids(R + ["ə"]), True)]
            i += 2
        elif two in ("ᵊl", "əl") and (i + 2 == len(p) or p[i + 2] not in "AIOWYaeiuæɑɔəɛɜɪʊʌˈˌ"):
            out += [("ə", ids(U + ["oː", "o", "əl"]), True), ("l", ids(C["l"] + ["oː", "oʊ"]), False)]
            i += 2
        elif c == "ᵊ":
            out.append(("ə", ids(U), True))
            i += 1
        elif c in V:
            mono = c not in "AIOWY"
            s = V[c] if stress else V[c] + (U if mono else []) + (["uː", "u"] if c == "ə" and prev and prev in "ʤʧʒjʃ" else [])     # situation -> 시추에이션
            if c == "ʊ" and nxt == "l":
                s = s + ["oʊ", "ou5"]
            out.append((c, ids(s), c == "ə" and not stress and (prev + nxt == "θl" or (nxt == "w" and prev and prev in "ʤʧʒj"))))
            i += 1
        else:
            t, opt = list(C.get(c, [c])), False
            if c in "td" and prev and nxt and prev not in VOW and nxt not in VOW:
                opt = True                                                       # exactly, balanced diet: 자음 사이의 t·d
            if c == "d" and re.search(r"ænd$", p[:i + 1]) and (i + 1 == len(p) or p[i + 1] == " "):
                opt = True                                                       # trial and error
            if c == "t" and nxt and nxt in VOW and prev and prev in VOW:
                t.append("d")
            if c == "ʧ" and prev == "n":
                t.append("ʃ")                                                    # prevention
            if c == "v" and nxt == "t":
                t.append("f")                                                    # have to -> 해프투
            if c == "z" and nxt and nxt in "stpkfθʃʧ":
                t.append("s")
            if c == "h" and nxt == "w":
                opt = True
            if c == "w" and prev == "ə" and nxt and nxt in "əᵊ":
                opt = True                                                       # gradually
            if c == "l" and prev and prev in VOW and (i + 1 == len(p) or p[i + 1] == " "):
                t += ["oː", "oʊ", "o", "ʊ", "ɑ", "ə", "uː"]                        # 낱말 끝의 어두운 l (meal)
                opt = prev in "ʊO"
            t = ids(t)
            if t:
                if c == "s" and prev == "n":
                    out.append(("t", ids(C["t"]), True))                         # convenience: 사전에도 -nyən(t)s 로 실려 있다
                out.append((c, t, opt))
                if c == "t" and i + 1 < len(p) and p[i + 1] == "n":
                    out.append(("ə", ids(U), True))                              # certain -> 서튼
            i += 1
        stress = False
    return out


def grade(lp, tg):
    """[(어긋난 정도, 종류, 자리 이름, 대신 들린 소리)], 전체 합"""
    lp = lp.numpy()
    T, N = lp.shape[0], len(tg)
    best, bid = lp.max(1), lp.argmax(1)
    S = 2 * N + 1                                                             # 짝수: 쉼, 홀수: 소리
    obs = np.empty((T, S))
    obs[:, 0::2] = lp[:, [E.BLANK]]
    for k, (_, t, _) in enumerate(tg):
        obs[:, 2 * k + 1] = np.logaddexp.reduce(lp[:, t], axis=1) if t else -50
    pre = []
    for s in range(S):
        q = {s}
        if s:
            q.add(s - 1)
        if s % 2 and s >= 2:
            q.add(s - 2)
        j = s - 1 if s % 2 else s                                             # 없어도 되는 소리는 건너뛸 수 있다
        while j >= 2 and tg[j // 2 - 1][2]:
            q |= {j - 2} | ({j - 3} if j >= 3 else set())
            j -= 2
        pre.append(sorted(x for x in q if x >= 0))
    K = max(map(len, pre))
    P = np.array([x + [S] * (K - len(x)) for x in pre])
    cur = np.full(S + 1, -np.inf)
    cur[0], cur[1] = obs[0, 0], obs[0, 1]
    j = 0
    while j < N - 1 and tg[j][2]:
        j += 1
        cur[2 * j + 1] = obs[0, 2 * j + 1]
    back = np.zeros((T, S), int)
    for t in range(1, T):
        c = cur[P]
        a = c.argmax(1)
        back[t] = P[np.arange(S), a]
        cur = np.append(c[np.arange(S), a] + obs[t], -np.inf)
    ends = [S - 1, S - 2]
    j = N
    while j >= 1 and tg[j - 1][2]:
        j -= 1
        ends += [2 * j, 2 * j - 1]
    s = max((e for e in ends if e >= 0), key=lambda e: cur[e])
    path = np.empty(T, int)
    for t in range(T - 1, -1, -1):
        path[t] = s
        s = back[t, s] if t else s
    loss = np.maximum(0, best - obs[np.arange(T), path])
    res = []
    for s in np.unique(path):
        w = path == s
        v = float(loss[w].sum())
        if v < 0.7:
            continue
        hs, pv = [], None
        for x in bid[w]:
            if x != pv and x != E.BLANK:
                hs.append(E.INV[x])
            pv = x
        if s % 2:
            res.append((round(v, 1), "바뀜", tg[s // 2][0], "".join(hs) or "(없음)"))
        elif hs:
            res.append((round(v, 1), "끼어듦", f"{tg[s // 2 - 1][0] if s else '처음'}~{tg[s // 2][0] if s < S - 1 else '끝'}", "".join(hs)))
        else:
            res.append((round(v, 1), "빠짐", tg[min(s // 2, N - 1)][0], "(없음)"))
    return sorted(res, reverse=True), round(float(loss.sum()), 1)
