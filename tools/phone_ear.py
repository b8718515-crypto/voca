"""낱말을 짐작하지 않고 소리 하나하나를 그대로 적는 검사기 (wav2vec2, 발음 기호 출력).

두 가지로 쓴다.
 1) write(a): 들은 그대로 발음 기호로 적는다.
 2) choose(a, 후보들): 후보 발음마다 '이 소리가 그 발음일 가능성'(점수)을 재서 어느 쪽인지 고른다.
    예: infect의 모음이 ɛ인지 æ인지. 받아쓰기와 달리 앞뒤 문맥이나 자주 쓰는 말에 끌려가지 않는다.
"""
import glob
import json
import os

import numpy as np
import torch
from transformers import Wav2Vec2ForCTC

_d = sorted(glob.glob(os.path.expanduser("~/.cache/huggingface/hub/models--facebook--wav2vec2-lv-60-espeak-cv-ft/snapshots/*")))[-1]
VOC = json.load(open(os.path.join(_d, "vocab.json"), encoding="utf-8"))
INV = {v: k for k, v in VOC.items()}
BLANK = VOC["<pad>"]
_m = Wav2Vec2ForCTC.from_pretrained(_d).eval()


def logp(a16):
    """16kHz 소리 -> 20ms마다 발음 기호별 로그 가능성"""
    a = np.concatenate([np.zeros(4800, np.float32), np.asarray(a16, np.float32), np.zeros(4800, np.float32)])
    a = (a - a.mean()) / (a.std() + 1e-7)
    with torch.inference_mode():
        return torch.log_softmax(_m(torch.from_numpy(a)[None]).logits[0], -1)


def write(lp):
    ids, out, prev = lp.argmax(-1).tolist(), [], None
    for i in ids:
        if i != prev and i != BLANK:
            out.append(INV[i])
        prev = i
    return [x for x in out if not x.startswith("<")]


def score(lp, phones):
    """그 발음일 가능성 (CTC, 소리 하나당 평균 로그값). 사전에 없는 기호가 있으면 None"""
    if any(p not in VOC for p in phones):
        return None
    t = torch.tensor([[VOC[p] for p in phones]])
    loss = torch.nn.functional.ctc_loss(lp[:, None], t, torch.tensor([lp.shape[0]]), torch.tensor([len(phones)]), blank=BLANK, reduction="sum")
    return -float(loss)


# 우리 목소리가 쓰는 기호(misaki) -> 검사기가 쓰는 기호(espeak)
MAP = {"A": ["eɪ"], "I": ["aɪ"], "O": ["oʊ"], "W": ["aʊ"], "Y": ["ɔɪ"], "ʤ": ["dʒ"], "ʧ": ["tʃ"], "ɡ": ["ɡ"], "T": ["ɾ"], "ᵻ": ["ɪ"], "i": ["iː"], "u": ["uː"],
       "ɑ": ["ɑː"], "ɔ": ["ɔː"], "r": ["ɹ"]}


def to_phones(p):
    """misaki 발음 기호 줄을 검사기 기호 목록으로"""
    p = p.replace("ˈ", "").replace("ˌ", "")
    for a, b in (("ɜɹ", "\u0001"), ("əɹ", "\u0002"), ("ɑɹ", "\u0003"), ("ɔɹ", "\u0004"), ("ɛɹ", "\u0005"), ("ɪɹ", "\u0006"), ("ʊɹ", "\u0007"), ("ᵊl", "\u0008"), ("ᵊn", "\u000e"), ("ᵊm", "\u000f")):
        p = p.replace(a, b)
    two = {"\u0001": ["ɜː"], "\u0002": ["ɚ"], "\u0003": ["ɑːɹ"], "\u0004": ["ɔːɹ"], "\u0005": ["ɛɹ"], "\u0006": ["ɪɹ"], "\u0007": ["ʊɹ"],
           "\u0008": ["əl"], "\u000e": ["ə", "n"], "\u000f": ["ə", "m"]}
    out = []
    for c in p:
        out += two.get(c) or MAP.get(c) or ([c] if c in VOC else [])
    return out
