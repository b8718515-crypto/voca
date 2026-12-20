"""교재 PDF 모든 쪽에 로고(왼쪽 위) + 회차별 발음 듣기 QR(오른쪽 위)을 넣는다.

사용: python -I make_pdf.py <pdf> <logo.png> <font.ttf> <pylib> <base_url> <out.pdf> <preview_dir> [shift_pt] [gap_pt]
  shift_pt: 페이지 내용을 아래로 내리는 양(쪽번호가 바닥에서 12pt 안쪽에 남게), gap_pt: QR과 표 사이 틈
  base_url 예: https://elenglish.github.io/voca/ms/   → 1쪽 QR = base_url + "1/"
"""
import os
import sys

pdf_in, logo_path, font_path, pylib, base_url, out_pdf, preview_dir = sys.argv[1:8]
shift = float(sys.argv[8]) if len(sys.argv) > 8 else 14.0
gap = float(sys.argv[9]) if len(sys.argv) > 9 else 5.0
sys.path.insert(0, pylib)

import pymupdf  # noqa: E402
import segno  # noqa: E402
import zxingcpp  # noqa: E402
from PIL import Image  # noqa: E402

NAVY = (15 / 255, 19 / 255, 41 / 255)
GRAY = (0.38, 0.38, 0.42)
PRINT_TOP = 12.0  # 사무용 프린터가 못 찍는 위쪽 여백(약 4.2mm) 아래부터

src = pymupdf.open(pdf_in)
W, H = src[0].rect.width, src[0].rect.height


def measure(page):
    draws = page.get_drawings()
    x0 = min(d["rect"].x0 for d in draws)
    x1 = max(d["rect"].x1 for d in draws)
    y0 = min(d["rect"].y0 for d in draws)
    title = None
    for w in page.get_text("words"):
        if "엘보카" in w[4] or "중등심화" in w[4]:
            r = pymupdf.Rect(w[:4])
            title = r if title is None else title | r
    return x0, x1, y0, title


geo = [measure(p) for p in src]
# 모든 쪽 QR 크기를 같게: 표가 가장 높이 시작하는 쪽에 맞춘다
qr_bottom = min(g[2] for g in geo) + shift - gap
qr_size = qr_bottom - PRINT_TOP

font = pymupdf.Font(fontfile=font_path)
out = pymupdf.open()
urls = []
for pno, (tx0, tx1, ty0, title) in enumerate(geo):
    day = pno + 1
    url = f"{base_url}{day}/"
    urls.append(url)
    page = out.new_page(width=W, height=H)
    page.show_pdf_page(pymupdf.Rect(0, shift, W, H + shift), src, pno)
    page.insert_font(fontname="malgunbd", fontfile=font_path)

    # 로고: 표 왼쪽 끝, 제목과 같은 높이
    cy_title = (title.y0 + title.y1) / 2 + shift
    logo = pymupdf.Pixmap(logo_path)
    lh = 14.0
    lw = lh * logo.width / logo.height
    page.insert_image(pymupdf.Rect(tx0 + 1, cy_title - lh / 2, tx0 + 1 + lw, cy_title + lh / 2), filename=logo_path)

    # QR: 표 오른쪽 끝에 맞춤, 벡터로 그림
    qr = segno.make(url, error="m", micro=False)
    n = len(qr.matrix)
    rect = pymupdf.Rect(tx1 - 1 - qr_size, PRINT_TOP, tx1 - 1, PRINT_TOP + qr_size)
    m = qr_size / n
    sh = page.new_shape()
    for row, line in enumerate(qr.matrix):
        c = 0
        while c < n:
            if line[c]:
                s = c
                while c < n and line[c]:
                    c += 1
                sh.draw_rect(pymupdf.Rect(rect.x0 + s * m, rect.y0 + row * m, rect.x0 + c * m, rect.y0 + (row + 1) * m))
            else:
                c += 1
    sh.finish(fill=(0, 0, 0), color=None, width=0)
    sh.commit()
    page.insert_link({"kind": pymupdf.LINK_URI, "from": rect, "uri": url})

    # 안내 글씨 + 스피커
    cy = (rect.y0 + rect.y1) / 2
    right = rect.x0 - max(5, gap)   # QR 둘레 흰 여백(표준은 네 칸)을 글씨 쪽에도 지킨다
    l1, f1 = "원어민 발음 듣기", 8.2
    l2, f2 = "폰 카메라로 찍어 보세요", 6.2
    w1, w2 = font.text_length(l1, f1), font.text_length(l2, f2)
    page.insert_text((right - w1, cy - 1.2), l1, fontname="malgunbd", fontsize=f1, color=NAVY)
    page.insert_text((right - w2, cy + 7.6), l2, fontname="malgunbd", fontsize=f2, color=GRAY)
    sx, sy = right - w1 - 13, cy - 4.0
    sp = page.new_shape()
    sp.draw_polyline([(sx, sy - 1.8), (sx + 2.2, sy - 1.8), (sx + 5.2, sy - 4.4), (sx + 5.2, sy + 4.4),
                      (sx + 2.2, sy + 1.8), (sx, sy + 1.8), (sx, sy - 1.8)])
    sp.finish(fill=NAVY, color=NAVY, width=0.3, closePath=True)
    sp.draw_curve((sx + 6.8, sy - 2.2), (sx + 8.3, sy), (sx + 6.8, sy + 2.2))
    sp.draw_curve((sx + 8.4, sy - 4.0), (sx + 10.9, sy), (sx + 8.4, sy + 4.0))
    sp.finish(color=NAVY, width=0.8, closePath=False)
    sp.commit()

out.subset_fonts()
out.save(out_pdf, garbage=3, deflate=True)

# 판독 시험: 저장한 PDF를 다시 열어, 쪽마다 150dpi 그림과 그 절반 크기 그림에서 QR을 읽는다
os.makedirs(preview_dir, exist_ok=True)
chk = pymupdf.open(out_pdf)
bad = 0
mm = 25.4 / 72
for pno, page in enumerate(chk):
    pix = page.get_pixmap(dpi=150)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    got = []
    for sc in (1.0, 0.5):
        t = img if sc == 1 else img.resize((int(img.width * sc), int(img.height * sc)), Image.LANCZOS)
        res = zxingcpp.read_barcodes(t)
        got.append(res[0].text if res else None)
    ok = all(g == urls[pno] for g in got)
    bad += not ok
    print(f"{pno+1}쪽: {'OK' if ok else '실패'}  {urls[pno]}  (읽음: {got[1]})")
    if pno in (0, len(chk) - 1):
        pix.save(os.path.join(preview_dir, f"final_p{pno+1}.png"))
low = max(b[3] for pg in chk for b in pg.get_text("blocks") if b[4].strip())
print(f"QR {qr_size*mm:.1f}mm, 쪽수 {len(chk)}, 실패 {bad}, 맨 아래 글자 {low:.0f}pt(바닥까지 {(H-low)*mm:.1f}mm), 파일 {os.path.getsize(out_pdf)//1024}KB")
