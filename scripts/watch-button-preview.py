#!/usr/bin/env python3
"""渲染红米手表 6 布局（432×514 物理像素）的合成对照图。

用途：在没有 Vela 模拟器 / 真机的情况下，按 ``index.ux`` 里 watch 布局的设计
坐标 × DPR（432/212≈2.038）复刻真实排版，把「1× 按钮位图（现状）/ 2× 按钮位图
（修法）/ 矢量文字备选」三种按钮渲染并排，再叠一层 30% 亮度（线性光）模拟低
亮度观感，用于判断按钮区「脏」感来源与修法效果。

    python3 scripts/watch-button-preview.py            # 生成 docs/watch-button-preview.png
    python3 scripts/watch-button-preview.py --report   # 只打印量化指标（过渡带宽度）
"""

import argparse
from pathlib import Path

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    raise SystemExit("需要 Pillow + numpy：pip install pillow numpy")

ROOT = Path(__file__).resolve().parent.parent
COMMON = ROOT / "src" / "common"
LEGACY = ROOT / "docs" / "legacy-buttons"   # 已被矢量按钮取代的历史位图，仅用于对照
DOCS = ROOT / "docs"

DPR = 432.0 / 212.0
DEV_W, DEV_H = 432, 514

NUM_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
CJK_FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"

BG_LIGHT = (188, 173, 160)   # #bbada0
TILE_TEXT = (89, 80, 63)     # #59503f
PALETTE = {
    2: "#EFE5DA", 4: "#F0E0C9", 8: "#fcb477", 16: "#ff9c61", 32: "#ff865d",
    64: "#ff6a38", 128: "#ebcf71", 256: "#ebcc5f", 512: "#ebc94f",
    1024: "#ebc53f", 2048: "#ebc22c", 4096: "#F2B6B6", 8192: "#E8ED51",
    16384: "#FFE3FB", 32768: "#E8FF8C", 65536: "#FFDEC9",
}
TIER_FONTS = [19.6, 14.3, 10.7, 8.4, 6.8]        # 1–2 位 / 3 / 4 / 5 / 6 位
BOARD = {"left": 16, "top": 32, "cell": 32, "gap": 36, "offset": 2, "size": 180}
BUTTONS = {
    "reset": {"left": 10, "top": 214, "w": 48, "h": 34, "label": "重置",
              "one": "reset.png", "two": "reset_2x.png"},
    "undo": {"left": 82, "top": 214, "w": 48, "h": 34, "label": "撤销",
             "one": "undo.png", "two": "undo_2x.png"},
    "info": {"left": 154, "top": 214, "w": 48, "h": 34, "label": "i",
             "one": "info.png", "two": "info_2x.png"},
}
# 用户实机照片里的一局（便于逐格对照）
PHOTO_BOARD = [
    [0, 4, 0, 4, 8],
    [0, 0, 0, 0, 8],
    [0, 0, 16, 4, 4],
    [0, 2, 32, 2, 8],
    [4, 8, 4, 8, 16],
]


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def tier_font(value):
    digits = len(str(value))
    return TIER_FONTS[0] if digits <= 2 else TIER_FONTS[min(digits - 2, 4)]


def load_rgba(name, base=None):
    return Image.open((base or COMMON) / name).convert("RGBA")


def fit(img, box_w, box_h):
    return img.resize((max(1, int(round(box_w))), max(1, int(round(box_h))), ), Image.LANCZOS)


def draw_centered_ink(draw, text, font_path, size, center, fill):
    """按墨迹 bbox 居中（等价于 CSS line-height 居中 + 光学补偿后的结果）。"""
    font = ImageFont.truetype(font_path, int(round(size)))
    bbox = draw.textbbox((0, 0), text, font=font)
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text((center[0] - w / 2 - bbox[0], center[1] - h / 2 - bbox[1]), text, font=font, fill=fill)


def render_board(img, draw):
    grid = load_rgba("watch-grid-light.png")
    grid = fit(grid, BOARD_BOX[0], BOARD_BOX[1])
    img.alpha_composite(grid, (int(round(BOARD_X)), int(round(BOARD_Y))))
    for r in range(5):
        for c in range(5):
            v = PHOTO_BOARD[r][c]
            cx = (BOARD["left"] + BOARD["offset"] + BOARD["gap"] * c + BOARD["cell"] / 2) * DPR
            cy = (BOARD["top"] + BOARD["offset"] + BOARD["gap"] * r + BOARD["cell"] / 2) * DPR
            cell = BOARD["cell"] * DPR
            if v:
                box = [cx - cell / 2, cy - cell / 2, cx + cell / 2, cy + cell / 2]
                draw.rounded_rectangle(box, radius=9 * DPR, fill=hex2rgb(PALETTE[v]))
                draw_centered_ink(
                    draw, str(v), NUM_FONT, tier_font(v) * DPR, (cx, cy), TILE_TEXT
                )
            else:
                pass  # 空格已烤在底图里


def render_frame(mode):
    """mode: 'one' | 'two' | 'vector'"""
    img = Image.new("RGBA", (DEV_W, DEV_H), BG_LIGHT + (255,))
    draw = ImageDraw.Draw(img)

    render_board(img, draw)

    # 分数（rgba(255,255,255,0.6)）
    for x_design, w_design, text in ((44, 76, "最高 224"), (122, 84, "当前 224")):
        layer = Image.new("RGBA", (DEV_W, DEV_H), (0, 0, 0, 0))
        d2 = ImageDraw.Draw(layer)
        draw_centered_ink(
            d2, text, CJK_FONT, 13 * DPR,
            ((x_design + w_design / 2) * DPR, (4 + 13 * 0.62) * DPR),
            (255, 255, 255, 153),
        )
        img.alpha_composite(layer)

    # 返回按钮
    back = fit(load_rgba("back.png"), 36 * DPR, 26 * DPR)
    img.alpha_composite(back, (int(round(8 * DPR)), int(round(3 * DPR))))

    # 三个按钮
    for key, cfg in BUTTONS.items():
        x = cfg["left"] * DPR
        y = cfg["top"] * DPR
        w = cfg["w"] * DPR
        h = cfg["h"] * DPR
        if mode in ("one", "two"):
            src = load_rgba(cfg["one" if mode == "one" else "two"], LEGACY)
            art = src.resize((int(round(w)), int(round(h))), Image.BILINEAR)
            img.alpha_composite(art, (int(round(x)), int(round(y))))
        else:  # vector 备选：CSS 胶囊 + 系统字
            layer = Image.new("RGBA", (DEV_W, DEV_H), (0, 0, 0, 0))
            d2 = ImageDraw.Draw(layer)
            # 与新 CSS 一致：圆角 = 半高（胶囊），底板 rgba(255,255,255,0.13)
            d2.rounded_rectangle(
                [x, y, x + w, y + h], radius=h / 2, fill=(255, 255, 255, 33)
            )
            # CSS 里的字号（设计像素）：重置/撤销 15.5、i 22
            size = (15.5 if key != "info" else 22.0) * DPR
            draw_centered_ink(
                d2, cfg["label"], CJK_FONT, size, (x + w / 2, y + h / 2), (255, 255, 255, 255)
            )
            img.alpha_composite(layer)
    return img.convert("RGB")


def dim(img, level):
    """线性光亮度缩放（OLED 低亮度调光的近似）：先转线性、乘系数、回 sRGB。"""
    arr = np.array(img).astype(np.float32) / 255.0
    lin = np.power(arr, 2.2) * level
    out = np.power(np.clip(lin, 0, 1), 1 / 2.2) * 255.0
    return Image.fromarray(out.round().astype(np.uint8))


def glyph_ramp(img, y, x0, x1):
    """量「白字压在淡底板」这条横向剖面的边缘过渡带。

    返回 (板面亮度, 字亮度, 中间色像素数, 边沿数)；中间色像素数 / 边沿数 ≈ 每条
    边沿平均占几个设备像素 —— 这就是低亮度下「白字晕开 / 底板发脏」的量化指标。
    """
    arr = np.array(img.convert("L")).astype(float)
    line = arr[y, x0:x1]
    plate = float(np.percentile(line, 20))
    text = float(np.percentile(line, 98))
    mid_lo, mid_hi = plate + 0.15 * (text - plate), plate + 0.85 * (text - plate)
    mid = (line > mid_lo) & (line < mid_hi)
    runs = int(np.sum(mid & ~np.concatenate(([False], mid[:-1]))))
    return plate, text, int(mid.sum()), runs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true", help="只打印量化指标")
    args = ap.parse_args()

    frames = {m: render_frame(m) for m in ("one", "two", "vector")}

    if args.report:
        for m, f in frames.items():
            for key, cfg in BUTTONS.items():
                y = int((cfg["top"] + cfg["h"] / 2) * DPR)
                x0 = int((cfg["left"] + cfg["w"] * 0.10) * DPR)
                x1 = int((cfg["left"] + cfg["w"] * 0.95) * DPR)
                for level, tag in ((1.0, "100%"), (0.30, " 30%")):
                    img = f if level == 1.0 else dim(f, level)
                    plate, text, mid, runs = glyph_ramp(img, y, x0, x1)
                    per = mid / max(runs, 1)
                    print(
                        f"{m:<7}{key:<6}{tag} 板 {plate:5.1f} 字 {text:5.1f} "
                        f"中间色 {mid:3d}px 边沿 {runs:2d} → 每条边沿 {per:.2f}px"
                    )
        return

    # 版式：3 列（现状 1× / 修法 2× / 矢量备选），3 行（100% / 30% / 按钮带 4× 放大）
    PAD, GAP, TOP = 28, 22, 92
    col_w = DEV_W
    band_y0, band_y1 = int(196 * DPR), int(254 * DPR)      # 按钮带
    zoom = 4
    band_h = (band_y1 - band_y0) * zoom
    total_w = PAD * 2 + col_w * 3 + GAP * 2
    total_h = TOP + (DEV_H + 26) * 2 + band_h + 60 + 46

    sheet = Image.new("RGB", (total_w, total_h), (250, 249, 247))
    draw = ImageDraw.Draw(sheet)
    title_f = ImageFont.truetype(CJK_FONT, 24)
    label_f = ImageFont.truetype(CJK_FONT, 17)
    small_f = ImageFont.truetype(CJK_FONT, 14)

    draw.text((PAD, 10), "红米手表6 432×514 按钮区渲染对照（30% 亮度 = 低亮度观感）",
              font=title_f, fill=(30, 30, 30))

    specs = [("one", "现状：1× 位图（86×60 → 98×69，拉伸 1.14×）"),
             ("two", "对照：2× 位图（172×120 → 98×69，已排除）"),
             ("vector", "修法：CSS 胶囊 + 矢量字（现行）")]

    y = TOP
    for row, (level, tag) in enumerate(((1.0, "100% 亮度"), (0.30, "30% 亮度"))):
        x = PAD
        for mode, name in specs:
            frame = frames[mode] if level == 1.0 else dim(frames[mode], level)
            sheet.paste(frame, (x, y))
            draw.rectangle([x - 1, y - 1, x + col_w, y + DEV_H], outline=(210, 208, 204))
            if row == 0:
                draw.text((x, y - 30), name, font=label_f, fill=(60, 60, 60))
            else:
                draw.text((x, y - 22), tag, font=small_f, fill=(90, 90, 90))
            x += col_w + GAP
        y += DEV_H + 26

    # 按钮带放大（100% 亮度，4×），便于看边缘过渡带
    x = PAD
    for mode, name in specs:
        crop = frames[mode].crop((0, band_y0, DEV_W, band_y1))
        crop = crop.resize((DEV_W * zoom, (band_y1 - band_y0) * zoom), Image.NEAREST)
        sheet.paste(crop, (x, y))
        draw.rectangle([x - 1, y - 1, x + DEV_W * zoom, y + crop.height], outline=(210, 208, 204))
        x += DEV_W + GAP
    draw.text((PAD, y - 22), "按钮带 4× 放大（100% 亮度，最近邻，看边缘过渡带宽度）",
              font=small_f, fill=(90, 90, 90))

    foot_y = y + band_h + 12
    draw.text((PAD, foot_y), "测量字体 DejaVu Sans Bold · 光学偏移修正后 Δy/Δx ≤0.5px · 版本 1.2.0-gh2",
              font=small_f, fill=(110, 110, 110))
    draw.text((PAD, foot_y + 20),
              "渲染依据：index.ux watch 布局设计坐标 × DPR(432/212≈2.038)；按钮显示 48×34 设计 → 98×69 物理；矢量字用 Noto 近似系统 MiSans",
              font=small_f, fill=(140, 140, 140))

    DOCS.mkdir(exist_ok=True)
    out = DOCS / "watch-button-preview.png"
    sheet.save(out, optimize=True)
    print(f"写出 {out}  {sheet.width}×{sheet.height}")


BOARD_X = BOARD["left"] * DPR
BOARD_Y = BOARD["top"] * DPR
BOARD_BOX = (BOARD["size"] * DPR, BOARD["size"] * DPR)

if __name__ == "__main__":
    main()
