#!/usr/bin/env python3
"""生成并校验 2048N 5×5（25 格）棋盘的网格底图。

Vela 运行时不能靠 flex 自动分配棋盘位置：空格子是“烤”在底图里的位图，方块必须
与底图逐格对齐，静止与 Folme 移动动画都要共用同一套坐标（见 docs/development.md）。
几何只有一个来源 —— ``src/pages/index/index.ux`` script 段里的 ``GEOMETRY`` 表，
本脚本直接从那里解析 5×5 三套布局（胶囊屏 / 矩形屏 / 手表）的逐格坐标，改坐标后
重跑 ``gen`` 即可同步底图。

子命令：

    python3 scripts/board-assets.py gen [--out DIR]
        重画 5×5 六张底图，默认输出到 ``src/common/``。

    python3 scripts/board-assets.py verify
        不写文件，逐张复测 ``src/common/`` 六张素材格子中心与 GEOMETRY 是否对齐
        （格子中心偏差 ≤1px）。

图标已是静态资产 ``src/common/logo.png``，不再由本脚本生成；脚本不会向 ``assets/``
写任何文件。依赖 Pillow（pip install pillow）。
"""

import argparse
import re
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - 仅用于给出可读报错
    sys.exit("需要 Pillow：pip install pillow")

ROOT = Path(__file__).resolve().parent.parent
UX_PATH = ROOT / "src" / "pages" / "index" / "index.ux"
COMMON = ROOT / "src" / "common"          # 5×5 素材目录

# ---------------------------------------------------------------------------
# 素材美术属性（量自现有产物，不属于 GEOMETRY 坐标表）：
#   image       输出图尺寸（设计像素；watch 为 2 倍位图）
#   panel       棋盘盒在图内的 (left, top, w, h)
#   panel_radius 面板圆角（CSS 圆角之外的面板外轮廓圆角）
#   scale       位图倍率（watch=2，其余=1）
#   full_page   是否为整页背景（胶囊屏）
#   assets     亮 / 暗两张底图文件名
# ---------------------------------------------------------------------------
META = {
    "capsule": {
        "image": (212, 520),
        "panel": (1, 170, 210, 210),
        "panel_radius": 26,
        "scale": 1,
        "full_page": True,
        "assets": ("bg1.png", "bg2.png"),
    },
    "rect": {
        "image": (196, 202),
        "panel": (0, 0, 196, 202),
        "panel_radius": 16,
        "scale": 1,
        "full_page": False,
        "assets": ("rect-grid-light.png", "rect-grid-dark.png"),
    },
    "watch": {
        "image": (360, 360),
        "panel": (0, 0, 360, 360),
        "panel_radius": 20,
        "scale": 2,
        "full_page": False,
        "assets": ("watch-grid-light.png", "watch-grid-dark.png"),
    },
}

# 配色量自现有素材，保持同一主题。
# 胶囊屏：page 页面底色 / panel 面板 / cell 空格；rect、watch 无页面底色。
PALETTE = {
    ("capsule", "light"): {"page": (188, 174, 159), "panel": (204, 193, 180), "cell": (217, 205, 192)},
    ("capsule", "dark"):  {"page": (0, 0, 0),       "panel": (38, 38, 38),  "cell": (49, 49, 49)},
    ("rect", "light"):    {"panel": (204, 190, 176), "cell": (222, 211, 199)},
    ("rect", "dark"):     {"panel": (36, 36, 36),   "cell": (54, 54, 54)},
    ("watch", "light"):  {"panel": (204, 190, 176), "cell": (222, 211, 199)},
    ("watch", "dark"):    {"panel": (36, 36, 36),   "cell": (54, 54, 54)},
}

SS = 4  # 超采样倍率，缩小后得到 1px 级抗锯齿边缘


# ---------------------------------------------------------------------------
# 几何解析
# ---------------------------------------------------------------------------
def _js_array(block, name):
    match = re.search(r"%s\s*:\s*\[([^\]]*)\]" % name, block)
    if not match:
        raise SystemExit("GEOMETRY 缺少 %s 数组" % name)
    return [int(v) for v in match.group(1).split(",") if v.strip()]


def _extract_brace(source, anchor):
    """从 anchor 处的 `{` 起做花括号配对，返回 (内部文本, 结束下标)。"""
    open_brace = source.index("{", anchor)
    depth, index = 0, open_brace
    while index < len(source):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                break
        index += 1
    return source[open_brace + 1:index], index


def _extract_named_block(body, name):
    """在 body 内取顶层 ``name: {...}`` 的内部文本。"""
    match = re.search(r"\b%s\s*:\s*\{" % name, body)
    if not match:
        raise SystemExit("GEOMETRY 缺少 %s 布局" % name)
    inner, _ = _extract_brace(body, match.start())
    return inner


def parse_geometry():
    """从 index.ux 的 GEOMETRY 表解析 5×5 三套布局的逐格几何。

    兼容两种写法：``{5: {capsule: {...}, ...}}``（数字键外层）或直接
    ``{capsule: {...}, rect: {...}, watch: {...}}``（布局表即顶层）。

    返回 ``{layout: {cell, radius, cols, rows}}``。
    """
    source = UX_PATH.read_text(encoding="utf-8")
    anchor = source.index("const GEOMETRY")
    body, _ = _extract_brace(source, anchor)

    # 数字键外层：优先取 "5" 一族；没有数字键时 body 本身就是布局表。
    if re.search(r"\b5\s*:\s*\{", body):
        size_body = _extract_named_block(body, "5")
    else:
        size_body = body

    geometry = {}
    for layout in ("capsule", "rect", "watch"):
        block = _extract_named_block(size_body, layout)
        cell = int(re.search(r"cell\s*:\s*(\d+)", block).group(1))
        radius = int(re.search(r"radius\s*:\s*(\d+)", block).group(1))
        geometry[layout] = {
            "cell": cell,
            "radius": radius,
            "cols": _js_array(block, "cols"),
            "rows": _js_array(block, "rows"),
        }
    return geometry


# ---------------------------------------------------------------------------
# 绘制
# ---------------------------------------------------------------------------
def render(geometry, layout, theme):
    meta = META[layout]
    geo = geometry[layout]
    scale = meta["scale"]
    width, height = meta["image"]
    colors = PALETTE[(layout, theme)]

    layer = Image.new("RGBA", (width * SS, height * SS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    panel_left, panel_top, panel_w, panel_h = meta["panel"]

    draw.rounded_rectangle(
        [panel_left * SS, panel_top * SS,
         (panel_left + panel_w) * SS - 1, (panel_top + panel_h) * SS - 1],
        radius=meta["panel_radius"] * SS,
        fill=colors["panel"] + (255,),
    )
    for row in geo["rows"]:
        for col in geo["cols"]:
            x = (panel_left + col) * scale * SS
            y = (panel_top + row) * scale * SS
            side = geo["cell"] * scale * SS
            draw.rounded_rectangle(
                [x, y, x + side - 1, y + side - 1],
                radius=geo["radius"] * scale * SS,
                fill=colors["cell"] + (255,),
            )
    layer = layer.resize((width, height), Image.LANCZOS)

    if meta["full_page"]:
        base = Image.new("RGBA", (width, height), colors["page"] + (255,))
        base.alpha_composite(layer)
        return base.convert("RGB")
    return layer


def save_image(image, path, capsule):
    if capsule:
        # 沿用旧口径：整页背景量化为调色板 PNG（与现有 bg1/bg2 一致）。
        image = image.quantize(colors=48, method=Image.MEDIANCUT)
    image.save(path, optimize=True)


def cmd_gen(geometry, out_dir):
    out = Path(out_dir) if out_dir else COMMON
    out.mkdir(parents=True, exist_ok=True)

    for layout, meta in META.items():
        for theme, asset in zip(("light", "dark"), meta["assets"]):
            image = render(geometry, layout, theme)
            save_image(image, out / asset, capsule=meta["full_page"])
            print("written %s/%s  %s" % (out, asset, image.size))


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------
def _runs(flags):
    """连续的“是格子”区段，返回 (起点, 终点)。"""
    spans, start = [], None
    for index, flag in enumerate(flags):
        if flag and start is None:
            start = index
        elif not flag and start is not None:
            spans.append((start, index - 1))
            start = None
    if start is not None:
        spans.append((start, len(flags) - 1))
    return spans


def _is_cell(pixel, cell_color):
    """抗锯齿边缘会掺色，按“接近格色且不透明”判定，避免误判。"""
    return pixel[3] >= 250 and all(abs(pixel[i] - cell_color[i]) <= 8 for i in range(3))


def _span_center(span):
    return (span[0] + span[1] + 1) / 2


def _verify_one(geometry, folder):
    failures = []
    for layout, meta in META.items():
        geo = geometry[layout]
        scale = meta["scale"]
        panel_left, panel_top = meta["panel"][:2]
        cell = geo["cell"]
        count = len(geo["cols"])
        step = geo["cols"][1] - geo["cols"][0] if count > 1 else 0

        for theme, asset in zip(("light", "dark"), meta["assets"]):
            colors = PALETTE[(layout, theme)]
            image = Image.open(folder / asset).convert("RGBA")
            width, height = image.size
            ok = True

            # 逐行：沿格子中心横线扫，比格子中心位置。
            for row_index, row in enumerate(geo["rows"]):
                line_y = round((panel_top + row + cell / 2) * scale)
                flags = [_is_cell(image.getpixel((x, line_y)), colors["cell"]) for x in range(width)]
                spans = [s for s in _runs(flags) if s[1] - s[0] + 1 >= cell * scale / 2]
                if len(spans) != count:
                    ok = False
                    failures.append("%s 第 %d 行只量到 %d 个格子（期望 %d）"
                                    % (asset, row_index, len(spans), count))
                    continue
                for col_index, span in enumerate(spans):
                    wanted = (panel_left + geo["cols"][col_index] + cell / 2) * scale
                    if abs(_span_center(span) - wanted) > 1:
                        ok = False
                        failures.append("%s 行%d 列%d 中心 %.1f，期望 %.1f"
                                        % (asset, row_index, col_index, _span_center(span), wanted))

            # 逐列：沿格子中心竖线扫。
            for col_index, col in enumerate(geo["cols"]):
                line_x = round((panel_left + col + cell / 2) * scale)
                flags = [_is_cell(image.getpixel((line_x, y)), colors["cell"]) for y in range(height)]
                spans = [s for s in _runs(flags) if s[1] - s[0] + 1 >= cell * scale / 2]
                if len(spans) != count:
                    ok = False
                    failures.append("%s 第 %d 列只量到 %d 个格子（期望 %d）"
                                    % (asset, col_index, len(spans), count))
                    continue
                for row_index, span in enumerate(spans):
                    wanted = (panel_top + geo["rows"][row_index] + cell / 2) * scale
                    if abs(_span_center(span) - wanted) > 1:
                        ok = False
                        failures.append("%s 列%d 行%d 中心 %.1f，期望 %.1f"
                                        % (asset, col_index, row_index, _span_center(span), wanted))

            print("%-26s %3dx%-3d 格子%2d 间距%2d %s"
                  % (asset, width, height, cell, step, "OK" if ok else "MISMATCH"))
    return failures


def cmd_verify(geometry):
    print("== GEOMETRY[5]  %s" % COMMON.relative_to(ROOT))
    failures = _verify_one(geometry, COMMON)
    if failures:
        print("\n不一致明细：")
        for failure in failures[:30]:
            print("  " + failure)
        raise SystemExit("底图与 index.ux 坐标不一致（格子中心偏差 >1px）")
    print("\n六张 5×5 底图与 GEOMETRY 对齐（格子中心偏差 ≤1px）")


def main():
    parser = argparse.ArgumentParser(description="2048N 5×5 棋盘底图生成与校验")
    sub = parser.add_subparsers(dest="action", required=True)

    p_gen = sub.add_parser("gen", help="重画 5×5 六张底图（默认输出 src/common/）")
    p_gen.add_argument("--out", help="输出目录（默认 src/common/）")

    sub.add_parser("verify", help="复测 src/common/ 六张素材与 GEOMETRY 是否对齐（不写文件）")

    args = parser.parse_args()
    geometry = parse_geometry()

    if args.action == "gen":
        cmd_gen(geometry, args.out)
    elif args.action == "verify":
        cmd_verify(geometry)


if __name__ == "__main__":
    main()
