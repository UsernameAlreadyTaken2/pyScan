#!/usr/bin/env python3
"""Draw the F-key label for the fi-6130 (90 x 54 mm) on an A4 page: label.pdf + label.png.
Print at 100% (no fit-to-page): lp -o print-scaling=none label.pdf"""
from PIL import Image, ImageDraw, ImageFont

DPI = 300
mm = lambda v: round(v * DPI / 25.4)
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans{}.ttf"
font = lambda size, bold=False: ImageFont.truetype(F.format("-Bold" if bold else ""), round(size * DPI / 72))

W, H = mm(90), mm(54)
lab = Image.new("L", (W, H), 255)
d = ImageDraw.Draw(lab)
d.rectangle((0, 0, W - 1, H - 1), outline=0, width=3)

x0, y = mm(4), mm(3.5)
d.text((x0, y), "fi-6130 · Funktionen", font=font(11, True), fill=0); y += mm(5.8)
d.text((x0, y), "Stapel lesbar nach oben, Seite 1 oben · immer beidseitig", font=font(6.2), fill=60); y += mm(5)

# documents: pivot result x colour
d.text((x0, y), "Dokumente · 300 dpi · PDF → Paperless", font=font(7.5, True), fill=0); y += mm(4.4)
c1, c2, c3 = x0 + mm(2), x0 + mm(44), x0 + mm(64)
row = mm(4.6)
d.text((c2, y), "Farbe", font=font(7, True), fill=0)
d.text((c3, y), "Grau", font=font(7, True), fill=0); y += mm(4)
for label, a, b in [("eine PDF", "F1", "F2"), ("jedes Blatt eine PDF", "F3", "F4"), ("jede Seite eine PDF", "F5", "F6")]:
    d.line((x0, y - mm(0.6), W - x0, y - mm(0.6)), fill=180, width=2)
    d.text((c1, y), label, font=font(7.5), fill=0)
    d.text((c2, y), a, font=font(8.5, True), fill=0)
    d.text((c3, y), b, font=font(8.5, True), fill=0)
    y += row
y += mm(1.5)

d.text((x0, y), "Fotos · Farbe · zugeschnitten → Scans-Fotos", font=font(7.5, True), fill=0); y += mm(4.8)
cw = (W - 2 * x0) // 3
for i, (k, t) in enumerate([("F7", "300 dpi PNG"), ("F8", "600 dpi JPG"), ("F9", "600 dpi PNG")]):
    x = x0 + i * cw
    d.text((x + mm(1), y), k, font=font(8.5, True), fill=0)
    d.text((x + mm(7), y + mm(0.4)), t, font=font(6.8), fill=0)
y += mm(5.5)
d.text((x0, y), "leere Seiten → Scans-blank", font=font(6.2), fill=60)
assert y + mm(3) < H, "label content overflows"

lab.save("label.png", dpi=(DPI, DPI))
page = Image.new("L", (mm(210), mm(297)), 255)
page.paste(lab, (mm(20), mm(20)))
page.save("label.pdf", resolution=DPI)
