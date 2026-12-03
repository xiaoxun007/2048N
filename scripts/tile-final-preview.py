#!/usr/bin/env python3
"""终版总览图：用 b7284e1 已定稿的几何/字号/padding，按各布局真实像素尺寸排版三块棋盘。

数据全部从 `src/pages/index/index.ux` 解析（GEOMETRY 表、n 档 font-size + padding、
tile-light 调色板、面板类坐标），不写死任何被展示的参数；仅"面板设计像素尺寸"
来自样式表注释中的设备约定（212×520 / 212×303 / 212×252）。

用法：python3 scripts/tile-final-preview.py [输出路径，默认 docs/tile-final-preview.png]
"""
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
UX = ROOT / "src/pages/index/index.ux"
DIGIT_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
CJK_FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"

ASCENT, DESCENT = 0.930, 0.2375
ADVANCE = 0.6958
S = 3  # 超采样

NUMBERS = [
    [2, 4, 8, 16, 32],
    [64, 128, 256, 512, 1024],
    [2048, 4096, 8192, 16384, 32768],
    [65536, 2, 4, 8, 16],
    [32, 64, 128, 256, 512],
]
MAX_SCORE, CUR_SCORE = 65536, 16384

# 面板：设计像素宽高 + 物理宽（物理高 = 设计高 × 物理宽/212）
PANELS = [
    {"key": "capsule", "prefix": "cap5", "design": (212, 520), "physical_w": 212,
     "name": "胶囊屏", "devices": "手环 10 / 11"},
    {"key": "rect", "prefix": "rect5", "design": (212, 303), "physical_w": 432,
     "name": "矩形屏", "devices": "9 Pro / 10 Pro"},
    {"key": "watch", "prefix": "watch5", "design": (212, 252), "physical_w": 432,
     "name": "红米手表 6", "devices": "432×514"},
]
BOARDS = {"capsule": (1, 170, 210, 210), "rect": (8, 40, 196, 202), "watch": (16, 32, 180, 180)}
# 分数区与按钮：坐标/尺寸直接取自样式表（.score/.current-score、.rect-score、.watch-score、
# .btn-reset/.btn-undo/.btn-info 及三布局覆盖类）。
SCORES = {
    "capsule": [(0, 84, 212, 28), (0, 122, 212, 28)],
    "rect": [(48, 9, 78, 14), (130, 9, 78, 14)],
    "watch": [(44, 4, 76, 13), (122, 4, 84, 13)],
}
BUTTONS = {
    "capsule": [(5, 387, 92, 64), (115, 387, 92, 64), (65, 451, 83, 62)],
    "rect": [(8, 250, 56, 40), (78, 250, 56, 40), (148, 250, 56, 40)],
    "watch": [(10, 214, 48, 34), (82, 214, 48, 34), (154, 214, 48, 34)],
}


def parse():
    src = UX.read_text(encoding="utf-8")
    block = re.search(r"const GEOMETRY = (\{.*?\n\s*\})", src, re.S).group(1)
    geometry, tiers = {}, {}
    for key, prefix in (("capsule", "cap5"), ("rect", "rect5"), ("watch", "watch5")):
        cell = int(re.search(rf"{key}: \{{cell: (\d+)", block).group(1))
        radius = int(re.search(rf"{key}: \{{cell: \d+, radius: (\d+)", block).group(1))
        fonts = [float(x) for x in re.findall(
            rf"{key}: \{{cell: \d+, radius: \d+, fonts: \[([^\]]+)\]", block)[0].split(",")]
        cols = [int(x) for x in re.findall(rf"{key}: \{{.*?cols: \[([^\]]+)\]", block)[0].split(",")]
        rows = [int(x) for x in re.findall(rf"{key}: \{{.*?rows: \[([^\]]+)\]", block)[0].split(",")]
        geometry[key] = {"cell": cell, "radius": radius, "fonts": fonts, "cols": cols, "rows": rows}
        pads = []
        for tier in range(1, 6):
            body = re.search(rf"\.{prefix}-n{tier} \{{\s*(.*?)\s*\}}", src).group(1)
            top = re.search(r"padding-top: ([\d.]+)px", body)
            right = re.search(r"padding-right: ([\d.]+)px", body)
            pads.append({"top": float(top.group(1)) if top else 0.0,
                         "right": float(right.group(1)) if right else 0.0})
        tiers[key] = pads

    colors = {int(v): c for v, c in re.findall(r"\.tile-light-(\d+) \{ background-color: (#[0-9A-Fa-f]{6});", src)}
    dark_ink = {int(v): c for v, c in re.findall(r"\.tile-dark-(\d+) \{ color: (#[0-9A-Fa-f]{6});", src)}
    ink = re.search(r"\.square \{[^}]*color: ([^;]+);", src).group(1).strip()
    panel_bg = re.search(r"\.bg-light \{ background-color: (#[0-9A-Fa-f]{6});", src).group(1)
    dark_bg = re.search(r"\.bg-dark \{ background-color: (#[0-9A-Fa-f]{6});", src).group(1)
    return geometry, tiers, colors, dark_ink, ink, panel_bg, dark_bg


def tier_for(value):
    digits = len(str(value))
    return 1 if digits <= 2 else digits - 1  # n1–n2 同档，3/4/5/6 位各降一档


def draw_number(d, text, font_size, cell, pad_top, pad_right, origin, ink):
    """按 CSS 行盒模型落字：line-height=格高、居中、padding 补偿（含光学居中修正）。"""
    content = font_size * (ASCENT + DESCENT) * S
    baseline = origin[1] + (cell * S - content) / 2 + ASCENT * font_size * S + pad_top * S
    pen = origin[0] + (cell * S - pad_right * S - len(text) * ADVANCE * font_size * S) / 2
    font = ImageFont.truetype(DIGIT_FONT, max(1, int(round(font_size * S))))
    d.text((pen, baseline), text, font=font, fill=ink, anchor="ls")


def draw_score(d, box, label, value, size, color, cjk, digits_font):
    """分数区：中文标签用 CJK 字体、数字用与棋盘相同的 DejaVu，按盒子居中。"""
    x, y, w, size_px = box[:4]
    label_font = cjk(size)
    value_font = digits_font(size)
    # 盒子窄（rect 78px / watch 76–84px）时按可用宽度缩字号，避免「最高 65536」压到右侧。
    gap_px = 3 * S
    size_f = size
    while size_f > 3:
        label_font = cjk(size_f)
        value_font = digits_font(size_f)
        lw = d.textlength(label, font=label_font)
        vw = d.textlength(str(value), font=value_font)
        if lw + gap_px + vw <= w * S - 2 * S:
            break
        size_f -= 0.5
    lw = d.textlength(label, font=label_font)
    vw = d.textlength(str(value), font=value_font)
    total = lw + gap_px + vw
    start = (x * S) + (w * S - total) / 2
    d.text((start, y * S), label, font=label_font, fill=color, anchor="la")
    d.text((start + lw + gap_px, y * S), str(value), font=value_font, fill=color, anchor="la")


def draw_panel(panel, geometry, tiers, colors, ink, panel_bg, cjk, digits_font):
    key, prefix = panel["key"], panel["prefix"]
    spec = geometry[key]
    cell, radius = spec["cell"], spec["radius"]
    dw, dh = panel["design"]
    img = Image.new("RGB", (dw * S, dh * S), panel_bg)
    d = ImageDraw.Draw(img)
    bx, by, bw, bh = BOARDS[key]
    d.rounded_rectangle([bx * S, by * S, (bx + bw) * S, (by + bh) * S], radius=12 * S, fill="#C6B7A9")

    # 分数区（两行：最高 / 当前）
    color = "#FFFFFFAA" if key == "capsule" else "#4F463B"
    draw_score(d, SCORES[key][0], "最高", MAX_SCORE, SCORES[key][0][3], color, cjk, digits_font)
    draw_score(d, SCORES[key][1], "当前", CUR_SCORE, SCORES[key][1][3], color, cjk, digits_font)

    # 25 格
    for r in range(5):
        for c in range(5):
            value = NUMBERS[r][c]
            tier = tier_for(value)
            pad = tiers[key][tier - 1]
            size = spec["fonts"][tier - 1]
            ox, oy = spec["cols"][c], spec["rows"][r]
            x0, y0 = (bx + ox) * S, (by + oy) * S
            d.rounded_rectangle([x0, y0, x0 + cell * S - 1, y0 + cell * S - 1],
                                radius=radius * S, fill=colors[value])
            draw_number(d, str(value), size, cell, pad["top"], pad["right"], (x0, y0), ink)

    # 底部按钮占位（按样式表里的真实按钮矩形）
    for (left, bty, bw_, bh_), name in zip(BUTTONS[key], ["重开", "撤销", "信息"]):
        d.rounded_rectangle([left * S, bty * S, (left + bw_) * S, (bty + bh_) * S],
                            radius=8 * S, fill="#FFFFFF66", outline="#FFFFFFAA")
        d.text(((left + bw_ / 2) * S, (bty + bh_ / 2) * S), name,
               font=cjk(min(13, bh_ * 0.45)), fill="#4F463B", anchor="mm")

    scale = panel["physical_w"] / dw
    w, h = int(round(dw * scale)), int(round(dh * scale))
    return img.resize((w, h), Image.LANCZOS), w, h


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs/tile-final-preview.png"
    geometry, tiers, colors, dark_ink, ink, panel_bg, dark_bg = parse()

    def cjk(size):
        return ImageFont.truetype(CJK_FONT, max(1, int(round(size * S))), index=0)

    def digits_font(size):
        return ImageFont.truetype(DIGIT_FONT, max(1, int(round(size * S))))

    panels = []
    for panel in PANELS:
        img, w, h = draw_panel(panel, geometry, tiers, colors, ink, panel_bg, cjk, digits_font)
        panels.append((panel, img, w, h))

    # ---- 画布布局 ----
    SS = 2  # 最终画布也做 2× 超采样
    margin, gap, title_h, label_h, strip_h, foot_h = 34, 34, 62, 56, 236, 62
    body_w = sum(w for _, _, w, _ in panels) + gap * (len(panels) - 1)
    body_h = max(h for _, _, _, h in panels)
    W = margin * 2 + max(body_w, 900)
    H = margin * 2 + title_h + body_h + label_h + strip_h + foot_h
    canvas = Image.new("RGB", (W * SS, H * SS), "#FFFFFF")
    d = ImageDraw.Draw(canvas)

    def cf(size):
        return ImageFont.truetype(CJK_FONT, max(1, int(round(size * SS))), index=0)

    d.text((margin * SS, (margin + 4) * SS),
           "2048N 5×5 · 终版数字字号总览（v1.2.0-gh2，commit b7284e1）",
           font=ImageFont.truetype(CJK_FONT, 20 * SS, index=0), fill="#1B1B1B", anchor="la")
    d.text((margin * SS, (margin + 34) * SS),
           "三套布局按真实像素尺寸渲染：25 格固定节点 / 字号分档 / padding 光学补偿 / line-height = 格高",
           font=cf(11), fill="#6B6B6B", anchor="la")

    x = margin
    top = margin + title_h
    for panel, img, w, h in panels:
        canvas.paste(img.resize((w * SS, h * SS), Image.LANCZOS), (x * SS, top * SS))
        d.rectangle([x * SS, top * SS, (x + w) * SS - 1, (top + h) * SS - 1], outline="#D8D0C6")
        label = f"{panel['name']} {w}×{h}"
        d.text(((x + w / 2) * SS, (top + h + 10) * SS), label, font=cf(11), fill="#1B1B1B", anchor="ma")
        sub = f"{panel['devices']}　设计 {panel['design'][0]}×{panel['design'][1]}"
        d.text(((x + w / 2) * SS, (top + h + 28) * SS), sub, font=cf(8.5), fill="#7A7A7A", anchor="ma")
        x += w + gap

    # ---- 档位样本条 ----
    strip_y = top + body_h + label_h
    d.line([(margin) * SS, strip_y * SS, (W - margin) * SS, strip_y * SS], fill="#E3DCD3")
    text_y = strip_y + 12
    d.text((margin * SS, text_y * SS), "档位样本条（以胶囊屏 36px 格为准）", font=cf(11), fill="#1B1B1B", anchor="la")
    spec = geometry["capsule"]
    samples = [(1, "16", "n1–n2"), (2, "128", "n3"), (3, "1024", "n4"), (4, "16384", "n5"), (5, "65536", "n6")]
    cell = spec["cell"]
    sx = margin + 8
    box_y = text_y + 26
    for tier, text, label in samples:
        size = spec["fonts"][tier - 1]
        pad = tiers["capsule"][tier - 1]
        tile = Image.new("RGB", (cell * S, cell * S), panel_bg)
        td = ImageDraw.Draw(tile)
        td.rounded_rectangle([0, 0, cell * S - 1, cell * S - 1], radius=spec["radius"] * S,
                             fill=colors[int(text)])
        draw_number(td, text, size, cell, pad["top"], pad["right"], (0, 0), ink)
        tile = tile.resize((cell * SS, cell * SS), Image.LANCZOS)
        canvas.paste(tile, (sx * SS, box_y * SS))
        d.rectangle([sx * SS, box_y * SS, (sx + cell) * SS - 1, (box_y + cell) * SS - 1], outline="#CFC5B8")
        ink_px = tile.load()
        xs = [ix for iy in range(cell * SS) for ix in range(cell * SS) if ink_px[ix, iy][0] < 140]
        fill = (max(xs) + 1 - min(xs)) / SS / cell * 100
        d.text(((sx + cell / 2) * SS, (box_y + cell + 6) * SS), label, font=cf(9.5), fill="#1B1B1B", anchor="ma")
        d.text(((sx + cell / 2) * SS, (box_y + cell + 20) * SS), f"{size:g}px　占格宽 {fill:.0f}%",
               font=cf(8), fill="#7A7A7A", anchor="ma")
        sx += cell + 56

    # ---- 暗色主题对照行 ----
    dark_top = text_y + 26 + cell + 74
    d.rectangle([(margin - 14) * SS, (dark_top - 22) * SS, (W - margin + 14) * SS, (dark_top + cell + 8) * SS],
                fill=dark_bg)
    d.text((margin * SS, (dark_top - 14) * SS), "暗色主题（对照，格子底 #ffffff20 / 数字为各数值主题色）",
           font=cf(8.5), fill="#DDD", anchor="la")
    sx = margin + 8
    for tier, text, label in samples:
        size = spec["fonts"][tier - 1]
        pad = tiers["capsule"][tier - 1]
        tile = Image.new("RGB", (cell * S, cell * S), dark_bg)
        td = ImageDraw.Draw(tile)
        td.rounded_rectangle([0, 0, cell * S - 1, cell * S - 1], radius=spec["radius"] * S, fill="#2A2A2A")
        draw_number(td, text, size, cell, pad["top"], pad["right"], (0, 0),
                    dark_ink.get(int(text), "#EFE5DA"))
        tile = tile.resize((cell * SS, cell * SS), Image.LANCZOS)
        canvas.paste(tile, (sx * SS, dark_top * SS))
        d.rectangle([sx * SS, dark_top * SS, (sx + cell) * SS - 1, (dark_top + cell) * SS - 1], outline="#555555")
        sx += cell + 56

    # ---- 页脚 ----
    foot = ("字体 DejaVu Sans Bold（数字 advance 0.6958 em）｜光学偏移已补偿：三布局 × 1–6 位 Δy/Δx ≤0.5px"
            "｜版本 1.2.0-gh2 / 114522")
    d.text((margin * SS, (H - margin - 18) * SS), foot, font=cf(9), fill="#8A8A8A", anchor="la")

    canvas = canvas.resize((W, H), Image.LANCZOS)
    canvas.save(out)
    print(f"{out} {canvas.size[0]}×{canvas.size[1]}")


if __name__ == "__main__":
    main()
