"""교재 PDF 표에서 단어를 뽑는다 (위치 기준, 4칸 표와 8칸 표 모두).
- 세로선으로 칸의 경계를 찾고, 번호 글자의 높이로 줄의 경계를 정한다.
- 글자를 칸 경계에서 나눈 뒤, 가운데가 들어가는 칸에 넣는다. 두 줄짜리 칸도 제자리에 들어간다.

사용: python extract_words.py <교재.pdf> <결과.csv>
"""
import csv
import re
import sys
from collections import defaultdict

import pymupdf

pdf, out_csv = sys.argv[1], sys.argv[2]
rows = []
for pno, page in enumerate(pymupdf.open(pdf), 1):
    edges = []
    for x in sorted((d["rect"].x0 + d["rect"].x1) / 2 for d in page.get_drawings() if d["rect"].width <= 1.6 and d["rect"].height >= 150):
        if not edges or x - edges[-1] > 3:
            edges.append(x)
    bottom = max(d["rect"].y1 for d in page.get_drawings())  # 표 아래 쪽번호는 무시
    groups = defaultdict(list)
    for w in page.get_text("words"):
        if w[1] > bottom:
            continue
        cx = (w[0] + w[2]) / 2
        col = next((c for c in range(len(edges) - 1) if edges[c] <= cx < edges[c + 1]), None)
        if col is not None:
            groups[(col, w[5], w[6])].append(w)
    cols = defaultdict(list)
    for (col, _, _), ws in groups.items():
        ws.sort(key=lambda w: w[0])
        cols[col].append(((min(w[1] for w in ws) + max(w[3] for w in ws)) / 2, ws[0][0], " ".join(w[4] for w in ws).replace("\x01", " ")))
    n = 0
    for h in ([0, 4] if len(edges) - 1 >= 8 else [0]):
        nums = sorted((cy, int(t)) for cy, _, t in cols[h] if re.fullmatch(r"\d{1,3}", t.strip()))
        ys = [cy for cy, _ in nums]
        pitch = (ys[-1] - ys[0]) / (len(ys) - 1)
        tops = [ys[0] - pitch / 2] + [(a + b) / 2 for a, b in zip(ys, ys[1:])] + [ys[-1] + pitch / 2]
        for i, (_, num) in enumerate(nums):
            cell = [" ".join(t for cy, _, t in sorted((round(c), x, t) for c, x, t in cols[h + k] if tops[i] <= c < tops[i + 1])) for k in (1, 2, 3)]
            rows.append({"회차": pno, "번호": num, "뜻": cell[0], "영어": cell[1], "발음": cell[2]})
            n += 1
            if not all(cell):
                print(f"   빈 칸: {rows[-1]}")
    got = sorted(r["번호"] for r in rows if r["회차"] == pno)
    if got != list(range(1, n + 1)):
        print(f"   {pno}쪽 번호가 이어지지 않음: {got}")
rows.sort(key=lambda r: (r["회차"], r["번호"]))
with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=["회차", "번호", "뜻", "영어", "발음"])
    w.writeheader()
    w.writerows(rows)
print(f"{len(rows)}개")
