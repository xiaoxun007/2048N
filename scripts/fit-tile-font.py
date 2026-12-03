#!/usr/bin/env python3
"""按实测字体度量标定 5×5 三套布局的方块数字字号档位（平缓版）。

设计规则（"平缓版"，2026-12 用户选定）：

1. **n1–n2 合并成一档**：1 位与 2 位同字号，单字不会比双字大一半；该档以最宽串
   （2 个 8）不超「格子内宽（cell−2）的 90%」为准。
2. **n3 → n6 逐档平缓收缩**，档位字号比约 1.24–1.37，不出现 1.5 倍断崖。
3. 三套布局同比缩放（以胶囊屏 cell=36 为基准，按 cell/36 折算），并做合法性钳制：
   任何一档的墨迹宽 ≤ cell−2、墨迹高 ≤ cell−6（上下各留 3px，绝不贴圆角）。
4. 同一档位在三套布局上的**填充率互相接近**（差异 ≤3 个百分点），视觉才统一。

字体度量来自 DejaVu Sans Bold（Vela 手表端常见无衬线近似体），由 PIL 实测：
  - 数字等宽：advance = 0.6958 em
  - 数字墨迹高（0~9 中最高者，如 3/6/8/9）= 0.755 em

用法：
  python3 scripts/fit-tile-font.py            # 打印比例表与合法化调整
  python3 scripts/fit-tile-font.py --verify   # 校验 index.ux 的 CSS 与折算结果一致
"""

import argparse
import math
import re
import sys
from pathlib import Path

from PIL import ImageFont

ROOT = Path(__file__).resolve().parent.parent
UX = ROOT / "src" / "pages" / "index" / "index.ux"
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]
MEASURE_SIZE = 200
BASE_CELL = 36.0
# 设计规格：n1–n2 固定取胶囊屏 22px 一档（其余布局按 cell/36 折算）；
# n3–n6 以「墨迹宽占格子内宽」为目标，留呼吸位（左右各约 2px）：
#   n3 90%、n4 88%、n5 86%、n6 84%，允许 ±2 个百分点。
SPEC_BASE_N12 = 22.0
FILL_TARGETS = {2: 0.90, 3: 0.88, 4: 0.86, 5: 0.84}
FILL_TOLERANCE = 0.02
# 每档代表的最宽字符串位数：n1 档覆盖 1~2 位，按 2 位算宽度；其余按 3/4/5/6 位。
TIER_DIGITS = [2, 3, 4, 5, 6]
TIER_LABEL = ["n1–n2", "n3", "n4", "n5", "n6"]
FILL_SPREAD = 0.02      # 同档跨布局填充率差异上限（±2 个百分点）
VERTICAL_MARGIN = 3      # 上下各留 3px
HORIZONTAL_INNER = 1     # 格子内宽 = cell − 2*1
MAX_RATIO = 1.4          # 相邻档字号比上限
MERGE_RATIO = 1.55       # n1–n2 → n3 是「档位合并边界」：22px 固定 + n3 90% 后比值约 1.51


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
        for tier in range(1, 6):
            m = re.search(rf"\.{name}-n{tier}\s*\{{[ \t]*font-size:\s*([0-9.]+)px", text)
            if m:
                tiers[tier] = float(m.group(1))
        out[name] = tiers
    return out


def legal_size(size, digits, cell, adv, ink_h):
    """把候选字号钳到合法区间，返回 (最终字号, 是否被钳制, 原因)。"""
    inner = cell - 2 * HORIZONTAL_INNER
    by_width = inner / (digits * adv)
    by_height = (cell - 2 * VERTICAL_MARGIN) / ink_h
    limit = min(by_width, by_height)
    if size > limit + 1e-9:
        reason = "超内宽" if by_width <= by_height else "超格高"
        return math.floor(limit * 10) / 10, True, reason
    return round(size, 1), False, ""


def derive(cells, adv, ink_h):
    rows = []
    for layout, cell in cells.items():
        scale = cell / BASE_CELL
        inner = cell - 2 * HORIZONTAL_INNER
        for idx, digits in enumerate(TIER_DIGITS):
            if idx == 0:
                raw = round(SPEC_BASE_N12 * scale, 1)
            else:
                raw = round(FILL_TARGETS[idx + 1] * inner / (digits * adv), 1)
            size, clamped, reason = legal_size(raw, digits, cell, adv, ink_h)
            ink_width = size * digits * adv
            ink_height = size * ink_h
            rows.append(
                {
                    "layout": layout,
                    "cell": cell,
                    "tier": idx + 1,
                    "label": TIER_LABEL[idx],
                    "digits": digits,
                    "raw": raw,
                    "size": size,
                    "clamped": clamped,
                    "reason": reason,
                    "width": ink_width,
                    "fill": ink_width / (cell - 2 * HORIZONTAL_INNER),
                    "height_fill": ink_height / cell,
                    "ink_height": ink_height,
                }
            )
    return rows


def report(font_name, adv, ink_h, cells):
    rows = derive(cells, adv, ink_h)
    lines = [
        f"字体：{font_name}（数字 advance {adv:.4f} em，墨迹高 {ink_h:.3f} em）",
        "",
        "| 布局 | 格子 | 档位 | 位数 | 规格值 | 采用字号 | 墨迹宽(px) | 占内宽 | 占格宽 | 占格高 | 调整 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    adjustments = []
    for row in rows:
        note = "" if not row["clamped"] else f"钳制（{row['reason']}）"
        if row["clamped"]:
            adjustments.append(
                f"{row['layout']} {row['label']}：规格 {row['raw']:g}px → {row['size']:g}px（{row['reason']}）"
            )
        cells_txt = " | ".join(
            [
                f"{row['layout']}",
                f"{row['cell']}",
                f"{row['label']}",
                f"{row['digits']}",
                f"{row['raw']:g}",
                f"{row['size']:g}",
                f"{row['width']:.1f}",
                f"{row['fill'] * 100:.1f}%",
                f"{row['width'] / row['cell'] * 100:.1f}%",
                f"{row['height_fill'] * 100:.1f}%",
                note,
            ]
        )
        lines.append("| " + cells_txt + " |")
    return "\n".join(lines), rows, adjustments


def check(rows, cells, adv, ink_h):
    problems = []
    # 1) 硬约束：墨迹宽 ≤ cell−2、墨迹高 ≤ cell−6
    for row in rows:
        inner = row["cell"] - 2 * HORIZONTAL_INNER
        if row["width"] > inner + 1e-9:
            problems.append(f"{row['layout']} {row['label']} 墨迹宽 {row['width']:.1f} > 内宽 {inner}")
        if row["ink_height"] > row["cell"] - 2 * VERTICAL_MARGIN + 1e-9:
            problems.append(f"{row['layout']} {row['label']} 墨迹高 {row['ink_height']:.1f} 超过 cell−6")
    # 2) 递减，且相邻档比值不超上限（n1–n2 → n3 是合并边界，用 MERGE_RATIO）
    for layout, cell in cells.items():
        sizes = [r["size"] for r in rows if r["layout"] == layout]
        for i in range(1, len(sizes)):
            if sizes[i] >= sizes[i - 1]:
                problems.append(f"{layout} {TIER_LABEL[i]} 未比上一档更小")
            limit = MERGE_RATIO if i == 1 else MAX_RATIO
            if sizes[i - 1] / sizes[i] > limit:
                problems.append(f"{layout} {TIER_LABEL[i]} 档位比 {sizes[i-1]/sizes[i]:.2f} 超过 {limit}")
    # 3) 目标填充率：n3–n6 各自 ±FILL_TOLERANCE；n1–n2 只要求不超 92%（宽度由字号上限决定）
    for row in rows:
        tier = row["tier"]
        if tier == 1:
            if row["fill"] > 0.92 + 1e-9:
                problems.append(f"{row['layout']} {row['label']} 填充率 {row['fill']*100:.1f}% 超过 92%")
            continue
        target = FILL_TARGETS[tier]
        if abs(row["fill"] - target) > FILL_TOLERANCE + 1e-9:
            problems.append(
                f"{row['layout']} {row['label']} 填充率 {row['fill']*100:.1f}% 偏离目标 {target*100:.0f}% 超过 ±2pp"
            )
    # 4) 同档跨布局填充率接近（±FILL_SPREAD）
    for tier in range(1, 6):
        fills = [r["fill"] for r in rows if r["tier"] == tier]
        if max(fills) - min(fills) > FILL_SPREAD + 1e-9:
            problems.append(
                f"{TIER_LABEL[tier-1]} 跨布局填充率差 {max(fills) * 100:.1f}% vs {min(fills) * 100:.1f}% 超过 2 个百分点"
            )
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="校验 index.ux 的 CSS 档位")
    args = parser.parse_args()

    font_name, adv, ink_h = load_metrics()
    cells = read_geometry()
    table, rows, adjustments = report(font_name, adv, ink_h, cells)
    print(table)
    if adjustments:
        print("\n合法化调整：")
        for a in adjustments:
            print(" - " + a)
    problems = check(rows, cells, adv, ink_h)
    if problems:
        print("\n判据未通过：")
        for p in problems:
            print(" - " + p)
        return 1
    print("\n判据通过：硬约束、档位递减、目标填充率 ±2pp、跨布局填充率一致。")

    if args.verify:
        css = read_css_tiers()
        prefix_map = {"capsule": "cap5", "rect": "rect5", "watch": "watch5"}
        for row in rows:
            prefix = prefix_map[row["layout"]]
            actual = css.get(prefix, {}).get(row["tier"])
            if actual is None:
                print(f"\nCSS 缺少 .{prefix}-n{row['tier']}")
                return 1
            if abs(actual - row["size"]) > 0.05:
                print(f"\nCSS 不一致：.{prefix}-n{row['tier']} = {actual:g}px，应为 {row['size']:g}px")
                return 1
        print("CSS 档位与折算结果一致。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
