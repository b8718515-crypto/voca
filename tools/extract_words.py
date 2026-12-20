import sys, csv, re
import pymupdf
doc = pymupdf.open(sys.argv[1])
rows_out = []
for pno, page in enumerate(doc, 1):
    tabs = page.find_tables()
    got = 0
    for t in tabs.tables:
        for row in t.extract():
            cells = [(c or "").replace("\n", " ").strip() for c in row]
            if len(cells) >= 8:
                for k in (0, 4):
                    num, mean, eng, pron = cells[k:k+4]
                    if num.isdigit() and eng:
                        rows_out.append((pno, int(num), mean, eng, pron)); got += 1
    print(f"p{pno}: {got} entries")
with open(sys.argv[2], "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f); w.writerow(["회차", "번호", "뜻", "영어", "발음"]); w.writerows(sorted(rows_out))
print("total", len(rows_out), "| english chars", sum(len(r[3]) for r in rows_out))
for r in sorted(rows_out):
    if re.search(r"\b[nva]\.", r[4]):
        print("  두 발음:", r[0], r[1], r[3], "|", r[4])
