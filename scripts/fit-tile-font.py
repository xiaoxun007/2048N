#!/usr/bin/env python3
"""按实测字体度量给 5×5 三套布局定方块的数字字号档位。

判据（可测量，不靠目测）：

1. 宽度：某一档位里最宽的字符串（n 个 8）渲染后墨迹宽度占格子内宽的 88%–92%，
   即左右各留约 3–4px 呼吸位。格子内宽取 cell − 2px（格子边缘各 1px 已算是图形边界）。
2. 竖向：墨迹高度 ≤ cell − 6px（上下各留 3px），避免数字顶到圆角/被切边。
   1 位数例外——它也受这条竖向约束，所以实际宽度占不到 90%，这属正常。
3. 同一档位在三套布局上的填充率保持一致（都锚在 90%±2%），视觉才统一。

字体度量来自 DejaVu Sans Bold（Vela 手表端常见无衬线近似体）：
  - 数字等宽：每个数字的 advance = 0.6958 em
  - 数字墨迹高（0..9 里最高者，如 3/6/8/9）= 0.76 em
数值由 PIL 直接量出，可跑本脚本复算。

用法：
  python3 scripts/fit-tile-font.py            # 打印推荐比例表（不含当前 CSS 对比）
  python3 scripts/fit-tile-font.py --verify   # 校验 index.ux 现有 CSS 是否落在判据内
"""

import argparse
import re
import sys
from pathlib import Path

from PIL import ImageFont

ROOT = Path(__file__).resolve().parent.parent
UX = ROOT / "src" / "pages" / "index" / "index.ux"
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]
MEASURE_SIZE = 200  # 放大测量，减少取整误差
TIERS = [1, 2, 3, 4, 5, 6]
FILL_TARGET = 0.90
WIDTH_BAND = (0.88, 0.92)
VERTICAL_MARGIN = 3      # 上下各留 3px
HORIZONTAL_INNER = 1     # 格子内宽 = cell - 2*1
DIGIT_ONE_HEIGHT_CAP = 0.70  # 1 位数的墨迹高上限（占格高），再大就顶边


def load_metrics():
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            font = ImageFont.truetype(path, MEASURE_SIZE)
            adv = font.getlength("8") / MEASURE_SIZE
            ink = max(
                (font.getbbox(d)[3] - font.getbbox(d)[1]) for d in "0123456789"
            ) / MEASURE_SIZE
            return Path(path).name, adv, ink
    sys.exit("未找到可用字体，请先安装 DejaVu Sans Bold")


def read_geometry():
    text = UX.read_text(encoding="utf-8")
    cells = {}
    for name in ("capsule", "rect", "watch"):
        m = re.search(rf"{name}:\s*\{{cell:\s*(\d+)", text)
        if not m:
            sys.exit(f"index.ux 里找不到 {name} 的 cell")
        cells[name] = int(m.group(1))
    return cells


def read_css_tiers():
    text = UX.read_text(encoding="utf-8")
    out = {}
    for name in ("cap5", "rect5", "watch5"):
        tiers = {}
        cell = re.search(rf"\.{name}-cell\s*\{{[^}}]*font-size:\s*([0-9.]+)px", text)
        if cell:
            tiers[0] = float(cell.group(1))
        for tier in TIERS:
            m = re.search(rf"\.{name}-n{tier}\s*\{{font-size:\s*([0-9.]+)px", text)
            if m:
                tiers[tier] = float(m.group(1))
        out[name] = tiers
    return out


def recommend(cell, adv, ink_h):
    inner = cell - 2 * HORIZONTAL_INNER
    rows = []
    for digits in TIERS:
        by_width = FILL_TARGET * inner / (digits * adv)
        by_height = (cell - 2 * VERTICAL_MARGIN) / ink_h
        if digits == 1:
            by_height = min(by_height, DIGIT_ONE_HEIGHT_CAP * cell / ink_h)
        size = round(min(by_width, by_height), 1)
        width = size * digits * adv
        ink_height = size * ink_h
        rows.append(
            {
                "digits": digits,
                "size": size,
                "width": width,
                "fill": width / inner,
                "ink_height": ink_height,
                "height_fill": ink_height / cell,
            }
        )
    return rows


def fmt_table(font_name, adv, ink_h, cells, css):
    lines = []
    lines.append(f"字体：{font_name}（数字 advance {adv:.4f} em，墨迹高 {ink_h:.3f} em）")
    lines.append("")
    lines.append("| 布局 | 格子 | 位数 | 字号 | 实际宽(px) | 占内宽 | 墨迹高(px) | 占格高 | 状态 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    problems = []
    for layout, cell in cells.items():
        prefix = {"capsule": "cap5", "rect": "rect5", "watch": "watch5"}[layout]
        rows = recommend(cell, adv, ink_h)
        for row in rows:
            width_ok = WIDTH_BAND[0] <= row["fill"] <= WIDTH_BAND[1]
            height_ok = row["ink_height"] <= cell - 2 * VERTICAL_MARGIN
            if row["digits"] == 1:
                width_ok = True  # 1 位数受竖向约束，宽度天然到不了 90%
            ok = width_ok and height_ok
            actual = css.get(prefix, {}).get(row["digits"])
            state = "OK" if ok else "FAIL"
            if actual is not None and abs(actual - row["size"]) > 0.15:
                state += f"（CSS={actual:g}）"
                if ok:
                    problems.append(f"{prefix}-n{row['digits']} 建议 {row['size']:g}px，当前 {actual:g}px")
            lines.append(
                f"| {layout} | {cell} | {row['digits']} | {row['size']:g} | "
                f"{row['width']:.1f} | {row['fill'] * 100:.1f}% | {row['ink_height']:.1f} | "
                f"{row['height_fill'] * 100:.1f}% | {state} |"
            )
    return "\n".join(lines), problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="校验 index.ux 现有 CSS 字号")
    args = parser.parse_args()

    font_name, adv, ink_h = load_metrics()
    cells = read_geometry()
    css = read_css_tiers() if args.verify else {}
    table, problems = fmt_table(font_name, adv, ink_h, cells, css)
    print(table)
    if args.verify:
        if problems:
            print("\n与建议值不一致：")
            for p in problems:
                print(" - " + p)
            return 1
        print("\nCSS 字号档位与实测判据一致。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
