#!/usr/bin/env python3
"""数字光学居中：用真实墨迹 bbox 量出「偏上/偏下、偏左/偏右」，并给出补偿量。

排版模型与 `src/pages/index/index.ux` 一致：`<text>` 宽高 = 格子边长 cell，
`line-height = cell`，`text-align: center`，字号 F 取 GEOMETRY.fonts。

- 行盒：高 L = cell，字体内容区高 = F×(A+D)，half-leading = (L − F×(A+D))/2；
  基线 = 内容区顶 + F×A，A/D 取 hhea ascent/descent（DejaVu Sans Bold：0.930 / 0.2375）。
- 墨迹（不是 font metrics 框，是 PIL 在 400px 下逐字量出的真实 bbox）：
  数字无下伸部但字形略低于基线（overshoot），顶 = 基线 − 0.7425F，底 = 基线 + 0.015F；
  单字墨迹宽 ≈0.57–0.60 em，左侧 bearing ≈0.06 em、右侧 ≈0.063 em。
- Δy = 墨迹中心 − 格子中心（正 = 偏下）；Δx = (左留白 − 右留白)/2（正 = 偏右）。

用法：
  python3 scripts/measure-tile-centering.py            # 打印修正前/后对照表
  python3 scripts/measure-tile-centering.py --verify    # 判据：修正后 |Δy|、|Δx| ≤0.5px
  python3 scripts/measure-tile-centering.py --png docs/tile-centering-preview.png
"""
import argparse
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
UX = ROOT / "src/pages/index/index.ux"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

ASCENT = 0.930          # hhea ascent / upem
DESCENT = 0.2375        # hhea descent / upem（正数）
INK_TOP = 0.7425        # 数字墨迹顶相对基线的比例（基线以上）
INK_BOTTOM = 0.015      # 数字墨迹底相对基线的比例（基线以下 overshoot）
ADVANCE = 0.6958        # 数字 advance
TIER_DIGITS = [2, 3, 4, 5, 6]
TIER_LABEL = ["n1–n2", "n3", "n4", "n5", "n6"]
SAMPLES = ["8", "16", "128", "1024", "16384", "123456"]  # 1–6 位
TOL = 0.5

_glyph_cache = {}


def glyph_ink(text):
    """用 PIL 在大字号下量出字符串的真实墨迹 bbox（em 单位，相对笔位原点与基线）。"""
    if text in _glyph_cache:
        return _glyph_cache[text]
    size = 400
    font = ImageFont.truetype(FONT, size)
    canvas = Image.new("L", (size * (len(text) + 3), size * 3), 0)
    ImageDraw.Draw(canvas).text((size, size * 2), text, font=font, fill=255, anchor="ls")
    px = canvas.load()
    xs = [x for y in range(canvas.height) for x in range(canvas.width) if px[x, y] > 128]
    ys = [y for y in range(canvas.height) for x in range(canvas.width) if px[x, y] > 128]
    left = (min(xs) - size) / size
    width = (max(xs) + 1 - min(xs)) / size
    top = (min(ys) - size * 2) / size
    bottom = (max(ys) + 1 - size * 2) / size
    _glyph_cache[text] = {"left": left, "width": width, "top": top, "bottom": bottom}
    return _glyph_cache[text]


def measure(text, font_size, cell, pad_top=0.0, pad_right=0.0):
    """按行盒模型 + 真实墨迹给出偏移与留白（px）。padding 会收缩内容区，从而挪动行盒与居中文本。"""
    ink = glyph_ink(text)
    line_h = cell
    content_h = font_size * (ASCENT + DESCENT)
    baseline = (line_h - content_h) / 2 + ASCENT * font_size + pad_top
    pen_x = (cell - pad_right - len(text) * ADVANCE * font_size) / 2
    ink_left = pen_x + ink["left"] * font_size
    ink_w = ink["width"] * font_size
    ink_top = baseline + ink["top"] * font_size
    ink_bottom = baseline + ink["bottom"] * font_size
    left, right = ink_left, cell - (ink_left + ink_w)
    return {
        "ink_w": ink_w,
        "ink_h": ink_bottom - ink_top,
        "left": left, "right": right,
        "top": ink_top, "bottom": cell - ink_bottom,
        "dy": (ink_top + ink_bottom) / 2 - cell / 2,
        "dx": (left - right) / 2,
        "bbox": (ink_left, ink_top, ink_left + ink_w, ink_bottom),
    }


def read_geometry():
    src = UX.read_text(encoding="utf-8")
    block = re.search(r"const GEOMETRY = (\{.*?\n\s*\})", src, re.S).group(1)
    geometry = {}
    for layout, prefix in (("capsule", "cap5"), ("rect", "rect5"), ("watch", "watch5")):
        cell = int(re.search(rf"{layout}: \{{cell: (\d+)", block).group(1))
        radius = int(re.search(rf"{layout}: \{{cell: \d+, radius: (\d+)", block).group(1))
        fonts = [float(x) for x in re.findall(
            rf"{layout}: \{{cell: \d+, radius: \d+, fonts: \[([^\]]+)\]", block)[0].split(",")]
        pads = [{"top": 0.0, "right": 0.0} for _ in range(5)]
        for idx in range(1, 6):
            body = re.search(rf"\.{prefix}-n{idx} \{{\s*(.*?)\s*\}}", src).group(1)
            top = re.search(r"padding-top: ([\d.]+)px", body)
            right = re.search(r"padding-right: ([\d.]+)px", body)
            pads[idx - 1] = {
                "top": float(top.group(1)) if top else 0.0,
                "right": float(right.group(1)) if right else 0.0,
            }
        geometry[layout] = {"cell": cell, "radius": radius, "fonts": fonts, "pads": pads}
    return geometry


def rows(geometry):
    out = []
    for layout, spec in geometry.items():
        for tier in range(1, 6):
            font_size = spec["fonts"][tier - 1]
            nums = SAMPLES[:TIER_DIGITS[tier - 1]] if tier == 1 else [SAMPLES[TIER_DIGITS[tier - 1] - 1]]
            if tier == 1:
                nums = SAMPLES[:2]
            for text in nums:
                out.append({
                    "layout": layout, "cell": spec["cell"], "radius": spec["radius"],
                    "tier": tier, "label": TIER_LABEL[tier - 1], "text": text,
                    "digits": len(text), "font": font_size, "pad": spec["pads"][tier - 1],
                    "before": measure(text, font_size, spec["cell"], 0.0, 0.0),
                    "after": measure(text, font_size, spec["cell"],
                                     spec["pads"][tier - 1]["top"], spec["pads"][tier - 1]["right"]),
                })
    return out


def f2(value):
    return f"{value:+.2f}"


def report(data):
    print("| 布局 | 格 | 档位 | 位 | 字号 | 墨迹宽×高(px) | 上/下留白 | 左/右留白 | 修正前 Δy | 修正前 Δx | padding-top | 修正后 Δy | 修正后 Δx |")
    print("| " + " | ".join(["---"] * 13) + " |")
    for r in data:
        b, a = r["before"], r["after"]
        print("| {} | {}px | {} | {}「{}」 | {:g}px | {:.2f}×{:.2f} | {:.2f}/{:.2f} | {:.2f}/{:.2f} "
              "| {} | {} | {} | {} | {} |".format(
                  r["layout"], r["cell"], r["label"], r["digits"], r["text"], r["font"],
                  b["ink_w"], b["ink_h"], b["top"], b["bottom"], b["left"], b["right"],
                  f2(b["dy"]), f2(b["dx"]),
                  f"{r['pad']['top']:g}/{r['pad']['right']:g}", f2(a["dy"]), f2(a["dx"])))
    print("\n修正前 max|Δy| = {:.2f}px，max|Δx| = {:.2f}px".format(
        max(abs(r["before"]["dy"]) for r in data), max(abs(r["before"]["dx"]) for r in data)))
    print("修正后 max|Δy| = {:.2f}px，max|Δx| = {:.2f}px".format(
        max(abs(r["after"]["dy"]) for r in data), max(abs(r["after"]["dx"]) for r in data)))


def verify(data):
    problems = []
    for r in data:
        if abs(r["after"]["dy"]) > TOL:
            problems.append(f"{r['layout']} {r['label']} {r['digits']} 位 Δy={f2(r['after']['dy'])}px")
        if abs(r["after"]["dx"]) > TOL:
            problems.append(f"{r['layout']} {r['label']} {r['digits']} 位 Δx={f2(r['after']['dx'])}px")
    if problems:
        print("判据未通过（>0.5px）：")
        for p in problems:
            print(" -", p)
        return 1
    print("判据通过：三布局 × 1–6 位的 Δy、Δx 均 ≤0.5px（修正后）。")
    return 0


def draw_png(data, path):
    S = 3
    colw, gap, group_gap, padx, pady = 68, 8, 24, 88, 34
    label_h, rowgap = 46, 22
    layouts = ["capsule", "rect", "watch"]
    per = 6
    body_w = per * colw + (per - 1) * gap
    W = padx + 3 * body_w + 2 * group_gap + 14
    H = pady + 58 + 2 * (36 + label_h + rowgap) + 10
    img = Image.new("RGB", (W * S, H * S), "white")
    d = ImageDraw.Draw(img)

    def font(px):
        return ImageFont.truetype(FONT, max(1, int(round(px * S))))

    coords = []
    x = padx
    for layout in layouts:
        for i in range(per):
            coords.append((layout, i, x))
            x += colw + gap
        x += group_gap - gap

    d.text((padx * S, (pady - 26) * S),
           "green box = ink bbox   red cross = cell center   dy/dx = offset from center (px)",
           font=font(8), fill="#555", anchor="la")

    for layout in layouts:
        gx = min(c[2] for c in coords if c[0] == layout)
        cell = next(r for r in data if r["layout"] == layout)["cell"]
        d.text(((gx + body_w // 2) * S, (pady - 8) * S),
               f"{layout.upper()} {cell}px", font=font(11), fill="#333", anchor="ma")

    modes = [("BEFORE", "before"), ("AFTER", "after")]
    y = pady + 58
    for label, key in modes:
        d.text((4 * S, (y + 14) * S), label, font=font(8), fill="#111", anchor="la")
        for layout, i, x0 in coords:
            r = next(item for item in data if item["layout"] == layout and item["digits"] == i + 1)
            m = r[key]
            cell, radius = r["cell"], r["radius"]
            top = y + (36 - cell) // 2
            box = [x0 * S, top * S, (x0 + cell) * S, (top + cell) * S]
            d.rounded_rectangle(box, radius=radius * S, fill="#EFE5DA", outline="#9C8A78", width=1)
            bx = box[0] + m["bbox"][0] * S
            by = box[1] + m["bbox"][1] * S
            d.rectangle([bx, by, bx + m["ink_w"] * S, by + m["ink_h"] * S], outline="#1F7A3F", width=1)
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            d.line([cx - 4 * S, cy, cx + 4 * S, cy], fill="#C0392B", width=1)
            d.line([cx, cy - 4 * S, cx, cy + 4 * S], fill="#C0392B", width=1)
            fsize = r["font"]
            content = fsize * (ASCENT + DESCENT) * S
            pad_top = 0 if key == "before" else r["pad"]["top"] * S
            pad_right = 0 if key == "before" else r["pad"]["right"] * S
            baseline = box[1] + (cell * S - content) / 2 + ASCENT * fsize * S + pad_top
            pen = box[0] + (cell * S - pad_right - len(r["text"]) * ADVANCE * fsize * S) / 2
            d.text((pen, baseline), r["text"], font=font(fsize), fill="#5A4535", anchor="ls")
            ly = y + 36 + 5
            d.text(((x0 + colw // 2) * S, ly * S), f"{r['digits']}d   {r['font']:g}px",
                   font=font(7.2), fill="#333", anchor="ma")
            d.text(((x0 + colw // 2) * S, (ly + 11) * S), f"dy {f2(m['dy'])}   dx {f2(m['dx'])}",
                   font=font(6.4), fill="#1F7A3F" if abs(m["dy"]) <= TOL and abs(m["dx"]) <= TOL else "#B03A2E",
                   anchor="ma")
            if key == "after" and (r["pad"]["top"] or r["pad"]["right"]):
                d.text(((x0 + colw // 2) * S, (ly + 21) * S),
                       f"pad {r['pad']['top']:g}/{r['pad']['right']:g}",
                       font=font(6.5), fill="#888", anchor="ma")
        y += 36 + label_h + rowgap

    img = img.resize((W, H), Image.LANCZOS)
    img.save(path)
    print(f"preview: {path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--png")
    args = parser.parse_args()
    geometry = read_geometry()
    data = rows(geometry)
    print(f"字体：{Path(FONT).name}（ascent {ASCENT} em / descent {DESCENT} em，"
          f"数字墨迹顶 {INK_TOP} em / 底 {INK_BOTTOM} em，advance {ADVANCE} em）")
    report(data)
    if args.png:
        draw_png(data, ROOT / args.png)
    if args.verify:
        sys.exit(verify(data))


if __name__ == "__main__":
    main()
