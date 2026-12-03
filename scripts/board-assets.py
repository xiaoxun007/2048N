#!/usr/bin/env python3
"""生成并校验 2048N 棋盘网格底图。

Vela 运行时不能靠 flex 自动分配棋盘位置：空格子是“烤”在底图里的位图，方块必须
与底图逐格对齐，静止与 Folme 移动动画都要共用同一套坐标（见 docs/development.md）。
因此几何只有一个来源 —— src/pages/index/index.ux —— 本脚本直接从那里读取：

    python3 scripts/board-assets.py gen      # 重写 src/common 下的 6 张底图
    python3 scripts/board-assets.py verify   # 重新量图，与 index.ux 对不上就失败

依赖 Pillow（pip install pillow）。改动棋盘坐标后必须先跑 gen，再跑 verify。
"""

import re
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - 仅用于给出可读报错
    sys.exit("需要 Pillow：pip install pillow")

ROOT = Path(__file__).resolve().parent.parent
UX_PATH = ROOT / "src" / "pages" / "index" / "index.ux"
COMMON = ROOT / "src" / "common"

# 面板外轮廓圆角，属于素材本身的美术属性（量自原素材），不在 CSS 坐标里。
PANEL_RADIUS = {"capsule": 26, "rect": 16, "watch": 0}

LAYOUTS = {
    "capsule": {
        "step": "CAPSULE_CELL_STEP",
        "col_base": "CAPSULE_CELL_COL_BASE",
        "rows": "CAPSULE_CELL_ROW_OFFSETS",
        "col_prefix": "cap-col",
        "row_prefix": "cap-row",
        "tile_class": "square",
        "board_class": "game-board",
        "assets": ("bg1.png", "bg2.png"),
        "scale": 1,
        "full_page": True,
    },
    "rect": {
        "step": "RECT_CELL_STEP",
        "col_base": "RECT_CELL_COL_BASE",
        "rows": "RECT_CELL_ROW_OFFSETS",
        "col_prefix": "rect-col",
        "row_prefix": "rect-row",
        "tile_class": "rect-square",
        "board_class": "rect-board-light",
        "assets": ("rect-grid-light.png", "rect-grid-dark.png"),
        "scale": 1,
        "full_page": False,
    },
    "watch": {
        "step": "WATCH_CELL_STEP",
        "col_base": "WATCH_CELL_COL_BASE",
        "rows": "WATCH_CELL_ROW_OFFSETS",
        "col_prefix": "watch-col",
        "row_prefix": "watch-row",
        "tile_class": "watch-square",
        "board_class": "watch-board",
        "assets": ("watch-grid-light.png", "watch-grid-dark.png"),
        "scale": 2,
        "full_page": False,
    },
}

# 配色量自原素材，保持同一主题。
PALETTE = {
    ("capsule", "light"): {"page": (188, 174, 159), "panel": (204, 193, 180), "cell": (217, 205, 192)},
    ("capsule", "dark"): {"page": (0, 0, 0), "panel": (38, 38, 38), "cell": (49, 49, 49)},
    ("rect", "light"): {"panel": (204, 190, 176), "cell": (222, 211, 199)},
    ("rect", "dark"): {"panel": (36, 36, 36), "cell": (54, 54, 54)},
    ("watch", "light"): {"panel": (204, 190, 176), "cell": (222, 211, 199)},
    ("watch", "dark"): {"panel": (36, 36, 36), "cell": (54, 54, 54)},
}


def read_ux():
    return UX_PATH.read_text(encoding="utf-8")


def js_number(source, name):
    match = re.search(r"const %s = (\d+)\s*$" % name, source, re.M)
    if not match:
        raise SystemExit("index.ux 缺少常量 %s" % name)
    return int(match.group(1))


def js_array(source, name):
    match = re.search(r"const %s = \[([^\]]*)\]" % name, source)
    if not match:
        raise SystemExit("index.ux 缺少常量 %s" % name)
    return [int(value) for value in re.findall(r"\d+", match.group(1))]


def css_block(css, selector):
    match = re.search(r"(?m)^\s*\.%s\s*\{([^}]*)\}" % re.escape(selector), css)
    if not match:
        raise SystemExit("index.ux 样式缺少 .%s" % selector)
    block = match.group(1)
    return {key: value.strip() for key, value in re.findall(r"([a-z-]+)\s*:\s*([^;]+);", block)}


def css_px(block, prop, selector):
    if prop not in block:
        raise SystemExit("样式 %s 缺少 %s" % (selector, prop))
    return int(float(block[prop].replace("px", "")))


def css_offsets(css, prefix, axis):
    pattern = r"\.%s-(\d+)\s*\{\s*%s:\s*(-?\d+)px" % (re.escape(prefix), axis)
    found = {int(index): int(value) for index, value in re.findall(pattern, css)}
    if sorted(found) != list(range(5)):
        raise SystemExit("%s-%s 需要 0..4 五条规则，实际 %s" % (prefix, axis, sorted(found)))
    return [found[index] for index in range(5)]


def load_geometry():
    source = read_ux()
    css = source[source.index("<style>"):]
    geometry = {}
    for name, spec in LAYOUTS.items():
        board = css_block(css, spec["board_class"])
        tile = css_block(css, spec["tile_class"])
        cols = css_offsets(css, spec["col_prefix"], "left")
        rows = css_offsets(css, spec["row_prefix"], "top")
        step = js_number(source, spec["step"])
        base = js_number(source, spec["col_base"])
        js_rows = js_array(source, spec["rows"])
        # CSS 与动画参数必须完全一致，否则方块会逐格漂移。
        expected = [base + step * index for index in range(5)]
        if cols != expected:
            raise SystemExit("%s 列偏移 %s 与 %s 推导的 %s 不一致" % (name, cols, spec["step"], expected))
        if rows != js_rows:
            raise SystemExit("%s 行偏移 %s 与 index.ux %s 不一致" % (name, rows, spec["rows"]))
        geometry[name] = {
            "size": css_px(tile, "width", spec["tile_class"]),
            "radius": css_px(tile, "border-radius", spec["tile_class"]),
            "cols": cols,
            "rows": rows,
            "board": (css_px(board, "left", spec["board_class"]),
                      css_px(board, "top", spec["board_class"]),
                      css_px(board, "width", spec["board_class"]),
                      css_px(board, "height", spec["board_class"])),
            "scale": spec["scale"],
            "full_page": spec["full_page"],
            "assets": spec["assets"],
        }
    return geometry


def cell_rects(geometry, name):
    """棋盘内每一格的图内坐标（图原点与棋盘原点重合，胶囊屏除外）。"""
    layout = geometry[name]
    size = layout["size"]
    scale = layout["scale"]
    board_left, board_top = layout["board"][0], layout["board"][1]
    if not layout["full_page"]:
        board_left = board_top = 0
    rects = []
    for row in layout["rows"]:
        for col in layout["cols"]:
            rects.append((
                (board_left + col) * scale,
                (board_top + row) * scale,
                size * scale,
                size * scale,
                layout["radius"] * scale,
            ))
    return rects


def draw_layer(image_size, panel_box, panel_radius, rects, colors, supersample=4):
    width, height = image_size
    layer = Image.new("RGBA", (width * supersample, height * supersample), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    left, top, box_w, box_h = [value * supersample for value in panel_box]
    draw.rounded_rectangle(
        [left, top, left + box_w - 1, top + box_h - 1],
        radius=panel_radius * supersample,
        fill=colors["panel"] + (255,),
    )
    for x, y, cell_w, cell_h, radius in rects:
        draw.rounded_rectangle(
            [x * supersample, y * supersample, (x + cell_w) * supersample - 1, (y + cell_h) * supersample - 1],
            radius=radius * supersample,
            fill=colors["cell"] + (255,),
        )
    return layer.resize((width, height), Image.LANCZOS)


def generate(geometry):
    for name, layout in geometry.items():
        scale = layout["scale"]
        board_left, board_top, board_w, board_h = layout["board"]
        panel_box = (
            board_left * scale,
            board_top * scale,
            board_w * scale,
            board_h * scale,
        )
        rects = cell_rects(geometry, name)
        for asset in layout["assets"]:
            theme = "dark" if "dark" in asset else "light"
            colors = PALETTE[(name, theme)]
            path = COMMON / asset
            image_size = ((board_w * scale, board_h * scale) if not layout["full_page"]
                          else Image.open(path).size)
            layer = draw_layer(image_size, panel_box, PANEL_RADIUS[name], rects, colors)
            if layout["full_page"]:
                base = Image.open(path).convert("RGBA")
                base.paste(colors["page"] + (255,), (panel_box[0], panel_box[1],
                                                     panel_box[0] + panel_box[2], panel_box[1] + panel_box[3]))
                base.alpha_composite(layer)
                out = base.convert("RGB").quantize(colors=48, method=Image.MEDIANCUT)
            else:
                out = layer
            out.save(path, optimize=True)
            print("written %-22s %s" % (asset, out.size))


def runs(values):
    """连续的“是格子”区段，返回 (起点, 终点)。"""
    spans, start = [], None
    for index, flag in enumerate(values):
        if flag and start is None:
            start = index
        elif not flag and start is not None:
            spans.append((start, index - 1))
            start = None
    if start is not None:
        spans.append((start, len(values) - 1))
    return spans


def is_cell(pixel, cell_color):
    """抗锯齿边缘会掺色，按“接近格色且不透明”判定，避免误判。"""
    return pixel[3] >= 250 and all(abs(pixel[i] - cell_color[i]) <= 8 for i in range(3))


def span_at(flags, index):
    start = index
    while start > 0 and flags[start - 1]:
        start -= 1
    end = index
    while end < len(flags) - 1 and flags[end + 1]:
        end += 1
    return start, end


def verify(geometry):
    failures = []
    for name, layout in geometry.items():
        step = layout["cols"][1] - layout["cols"][0]
        scale = layout["scale"]
        board_left = 0 if not layout["full_page"] else layout["board"][0]
        board_top = 0 if not layout["full_page"] else layout["board"][1]
        cell = layout["size"]
        for asset in layout["assets"]:
            theme = "dark" if "dark" in asset else "light"
            colors = PALETTE[(name, theme)]
            image = Image.open(COMMON / asset).convert("RGBA")
            width, height = image.size
            ok = True
            # 逐行、逐列取格心中线扫一遍：只比格子中心，天然免疫抗锯齿边缘。
            for row_index, row in enumerate(layout["rows"]):
                line_y = round((board_top + row + cell / 2) * scale)
                flags = [is_cell(image.getpixel((x, line_y)), colors["cell"]) for x in range(width)]
                spans = [span for span in runs(flags) if span[1] - span[0] + 1 >= cell * scale / 2]
                if len(spans) != 5:
                    ok = False
                    failures.append("%s 第 %d 行只量到 %d 个格子" % (asset, row_index, len(spans)))
                    continue
                for col_index, span in enumerate(spans):
                    wanted = (board_left + layout["cols"][col_index] + cell / 2) * scale
                    if abs((span[0] + span[1] + 1) / 2 - wanted) > 1:
                        ok = False
                        failures.append("%s 行%d 列%d 中心 %s，期望 %.1f" % (
                            asset, row_index, col_index, (span[0] + span[1] + 1) / 2, wanted))
            for col_index, col in enumerate(layout["cols"]):
                line_x = round((board_left + col + cell / 2) * scale)
                flags = [is_cell(image.getpixel((line_x, y)), colors["cell"]) for y in range(height)]
                spans = [span for span in runs(flags) if span[1] - span[0] + 1 >= cell * scale / 2]
                if len(spans) != 5:
                    ok = False
                    failures.append("%s 第 %d 列只量到 %d 个格子" % (asset, col_index, len(spans)))
                    continue
                for row_index, span in enumerate(spans):
                    wanted = (board_top + layout["rows"][row_index] + cell / 2) * scale
                    if abs((span[0] + span[1] + 1) / 2 - wanted) > 1:
                        ok = False
                        failures.append("%s 列%d 行%d 中心 %s，期望 %.1f" % (
                            asset, col_index, row_index, (span[0] + span[1] + 1) / 2, wanted))
            print("%-22s %3dx%-3d 格子%2d 间距%2d %s" % (asset, width, height, cell, step,
                                                     "OK" if ok else "MISMATCH"))
    if failures:
        for failure in failures[:20]:
            print("  " + failure)
        raise SystemExit("底图与 index.ux 坐标不一致，先跑 gen")
    print("全部底图与 index.ux 的 5x5 坐标一致（格子中心偏差 ≤1px）")


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "verify"
    geometry = load_geometry()
    if action == "gen":
        generate(geometry)
        verify(geometry)
    elif action == "verify":
        verify(geometry)
    else:
        raise SystemExit("用法: board-assets.py [gen|verify]")


if __name__ == "__main__":
    main()
