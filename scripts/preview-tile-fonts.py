#!/usr/bin/env python3
"""字号四版对照图：旧版 / 90% 版 / 平缓版（在用）/ 呼吸位版（已撤）。

每块画真实格子（圆角半径、格子边长按 GEOMETRY），数字按该版字号渲染，
块下标「字号px + 真实墨迹占格宽% + 占格高%」，墨迹占比由像素 bbox 实测。
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
ASCENT, DESCENT, ADVANCE = 0.930, 0.2375, 0.6958
S = 3

LAYOUTS = {"CAPSULE": (36, 11), "RECT": (34, 10), "WATCH": (32, 9)}
SAMPLES = ["8", "16", "128", "1024", "16384"]
FILLS = ["#EFE5DA", "#F0E0C9", "#F6B97E", "#F0A265", "#EF8A57"]
INKC = "#5A4535"

VERSIONS = [
    ("OLD 12/11/10", {"CAPSULE": [12, 12, 12, 11, 9], "RECT": [11, 11, 11, 10, 9], "WATCH": [10, 10, 10, 9, 8]}),
    ("90% (74b7ccf)", {"CAPSULE": [33.4, 22, 14.7, 11, 8.8], "RECT": [31.5, 20.7, 13.8, 10.3, 8.3],
                       "WATCH": [29.7, 19.4, 12.9, 9.7, 7.8]}),
    ("GENTLE (in use)", {"CAPSULE": [22, 16.2, 12, 9.4, 7.6], "RECT": [20.8, 15.3, 11.3, 8.9, 7.2],
                         "WATCH": [19.6, 14.3, 10.7, 8.4, 6.8]}),
    ("PADDED (withdrawn)", {"CAPSULE": [22, 14.7, 10.8, 8.4, 6.8], "RECT": [20.8, 13.8, 10.1, 7.9, 6.4],
                            "WATCH": [19.6, 12.9, 9.5, 7.4, 6.0]}),
]


def main():
    gap, group_gap, padx, pady, colw = 16, 40, 158, 30, 46
    label_h, rowgap, headh = 40, 16, 48
    per = 5
    body = per * colw + (per - 1) * gap
    W = padx + 3 * body + 2 * group_gap + 8
    H = pady + headh + len(VERSIONS) * (36 + label_h + rowgap) + 16
    img = Image.new("RGB", (W * S, H * S), "white")
    d = ImageDraw.Draw(img)

    def font(px):
        return ImageFont.truetype(FONT, max(1, int(round(px * S))))

    coords = []
    x = padx
    for layout in LAYOUTS:
        for i in range(per):
            coords.append((layout, i, x))
            x += colw + gap
        x += group_gap - gap

    for layout in LAYOUTS:
        gx = min(c[2] for c in coords if c[0] == layout)
        d.text(((gx + body // 2) * S, (pady - 22) * S),
               f"{layout} {LAYOUTS[layout][0]}px", font=font(11), fill="#333", anchor="ma")
    for layout, i, x0 in coords:
        d.text(((x0 + colw // 2) * S, (pady + headh - 20) * S), f"{i + 1}d",
               font=font(8), fill="#666", anchor="ma")

    y = pady + headh
    for name, sizes in VERSIONS:
        in_use = name.startswith("GENTLE")
        if in_use:
            d.rectangle([2 * S, (y - 6) * S, (W - 2) * S, (y + 36 + label_h) * S], fill="#FFF7EE")
        d.text((4 * S, (y + 10) * S), name, font=font(8.5), fill="#111" if in_use else "#555", anchor="la")
        for layout, i, x0 in coords:
            cell, radius = LAYOUTS[layout]
            fsize = sizes[layout][0 if i < 2 else i - 1]   # n1–n2 同档，3/4/5 位各降一档
            text = SAMPLES[i]
            base = Image.new("RGB", (cell * S, cell * S), "white")
            bd = ImageDraw.Draw(base)
            bd.rounded_rectangle([0, 0, cell * S - 1, cell * S - 1], radius=radius * S, fill=FILLS[i])
            content = fsize * (ASCENT + DESCENT) * S
            baseline = (cell * S - content) / 2 + ASCENT * fsize * S
            pen = (cell * S - len(text) * ADVANCE * fsize * S) / 2
            bd.text((pen, baseline), text, font=font(fsize), fill=INKC, anchor="ls")
            px = base.load()
            ink = [(ix, iy) for iy in range(cell * S) for ix in range(cell * S)
                   if px[ix, iy][0] < 130 and px[ix, iy][2] < 120]
            iw = (max(p[0] for p in ink) + 1 - min(p[0] for p in ink)) / S
            ih = (max(p[1] for p in ink) + 1 - min(p[1] for p in ink)) / S
            img.paste(base, (x0 * S, y * S))
            d.text(((x0 + colw // 2) * S, (y + 36 + 5) * S), f"{fsize:g}px", font=font(8.5),
                   fill="#111", anchor="ma")
            d.text(((x0 + colw // 2) * S, (y + 36 + 17) * S),
                   f"{iw / cell * 100:.0f}%w {ih / cell * 100:.0f}%h", font=font(7), fill="#777", anchor="ma")
        y += 36 + label_h + rowgap

    out = ROOT / "docs/tile-font-preview.png"
    img.resize((W, H), Image.LANCZOS).save(out)
    print(f"preview: {out}")


if __name__ == "__main__":
    main()
