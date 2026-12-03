#!/usr/bin/env python3
"""生成并校验 2048N 两套棋盘（4×4 / 5×5）的网格底图与 5×5 图标。

Vela 运行时不能靠 flex 自动分配棋盘位置：空格子是“烤”在底图里的位图，方块必须
与底图逐格对齐，静止与 Folme 移动动画都要共用同一套坐标（见 docs/development.md）。
几何只有一个来源 —— ``src/pages/index/index.ux`` script 段里的 ``GEOMETRY`` 表，
本脚本直接从那里解析 4 / 5 两套尺寸，改坐标后重跑 ``gen`` 即可同步底图。

子命令：

    python3 scripts/board-assets.py verify
        不写文件，逐张复测两套素材格子中心与 GEOMETRY 是否对齐：
        ``src/common/``（对应 GEOMETRY[4]）与 ``assets/board5/``（对应 GEOMETRY[5]）。

    python3 scripts/board-assets.py gen 5 [--out DIR]
        重画 5×5 六张底图，默认输出到 ``assets/board5/``。
    python3 scripts/board-assets.py gen 4 --out DIR
        重画 4×4 六张底图；默认绝不覆盖 ``src/common/``，必须显式给 ``--out``。

    python3 scripts/board-assets.py icons
        生成 5×5 版图标 ``assets/board5/logo.png``（192×192 RGBA，四角透明）。

依赖 Pillow（pip install pillow）。
"""

import argparse
import re
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover - 仅用于给出可读报错
    sys.exit("需要 Pillow：pip install pillow")

ROOT = Path(__file__).resolve().parent.parent
UX_PATH = ROOT / "src" / "pages" / "index" / "index.ux"
COMMON = ROOT / "src" / "common"          # 4×4 原版素材（只读，不得覆盖）
BOARD5 = ROOT / "assets" / "board5"       # 5×5 素材目录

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
    ("watch", "light"):   {"panel": (204, 190, 176), "cell": (222, 211, 199)},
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


def parse_geometry():
    """从 index.ux 的 GEOMETRY 表解析两套尺寸的逐格几何。

    返回 ``{size: {layout: {cell, radius, cols, rows}}}``。
    """
    source = UX_PATH.read_text(encoding="utf-8")
    anchor = source.index("const GEOMETRY")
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
    body = source[open_brace + 1:index]

    geometry = {}
    for size in (4, 5):
        size_match = re.search(r"\b%d\s*:\s*\{(.*?)\n\s{6}\}" % size, body, re.S)
        if not size_match:
            raise SystemExit("GEOMETRY 缺少尺寸 %d" % size)
        size_body = size_match.group(1)
        geometry[size] = {}
        for layout in ("capsule", "rect", "watch"):
            layout_match = re.search(r"%s\s*:\s*\{([^}]*)\}" % layout, size_body)
            if not layout_match:
                raise SystemExit("GEOMETRY[%d] 缺少 %s" % (size, layout))
            block = layout_match.group(1)
            cell = int(re.search(r"cell\s*:\s*(\d+)", block).group(1))
            radius = int(re.search(r"radius\s*:\s*(\d+)", block).group(1))
            geometry[size][layout] = {
                "cell": cell,
                "radius": radius,
                "cols": _js_array(block, "cols"),
                "rows": _js_array(block, "rows"),
            }
    return geometry


# ---------------------------------------------------------------------------
# 绘制
# ---------------------------------------------------------------------------
def render(geometry, size, layout, theme):
    meta = META[layout]
    geo = geometry[size][layout]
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


def cmd_gen(geometry, size, out_dir):
    size = int(size)
    if size not in (4, 5):
        raise SystemExit("size 只能是 4 或 5")
    out = Path(out_dir) if out_dir else (COMMON if size == 4 else BOARD5)
    if size == 4 and out == COMMON and not out_dir:
        raise SystemExit("拒绝覆盖 src/common/；4×4 重画请显式传 --out DIR")
    out.mkdir(parents=True, exist_ok=True)

    for layout, meta in META.items():
        for theme, asset in zip(("light", "dark"), meta["assets"]):
            image = render(geometry, size, layout, theme)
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


def _verify_one(geometry, size, folder):
    failures = []
    for layout, meta in META.items():
        geo = geometry[size][layout]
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
    failures = []
    for size, folder in ((4, COMMON), (5, BOARD5)):
        print("== GEOMETRY[%d]  %s" % (size, folder.relative_to(ROOT)))
        failures.extend(_verify_one(geometry, size, folder))
    if failures:
        print("\n不一致明细：")
        for failure in failures[:30]:
            print("  " + failure)
        raise SystemExit("底图与 index.ux 坐标不一致（格子中心偏差 >1px）")
    print("\n两套共 12 张底图与 GEOMETRY 对齐（格子中心偏差 ≤1px）")


# ---------------------------------------------------------------------------
# 图标
# ---------------------------------------------------------------------------
def cmd_icons():
    """以 4×4 原版 logo 为同画布/同主体底，右下角加高对比度「5×5」角标。"""
    source = COMMON / "logo.png"
    base = Image.open(source).convert("RGBA")
    if base.size != (192, 192):
        raise SystemExit("原版 logo 尺寸异常：%s" % (base.size,))

    badge = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge)

    cx, cy, radius = 155, 155, 30
    # 深棕底 + 白色字，与浅色主体和橙色 8 块都拉开对比。
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                 fill=(89, 80, 63, 255))

    label = "5×5"
    font = _load_font(22)
    text_box = draw.textbbox((0, 0), label, font=font)
    tw, th = text_box[2] - text_box[0], text_box[3] - text_box[1]
    draw.text((cx - tw / 2 - text_box[0], cy - th / 2 - text_box[1]),
              label, font=font, fill=(255, 255, 255, 255))

    out = Image.alpha_composite(base, badge)
    BOARD5.mkdir(parents=True, exist_ok=True)
    out.save(BOARD5 / "logo.png", optimize=True)
    print("written assets/board5/logo.png  %s %s" % (out.size, out.mode))


def _load_font(size):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def main():
    parser = argparse.ArgumentParser(description="2048N 棋盘底图 / 图标生成与校验")
    sub = parser.add_subparsers(dest="action", required=True)

    p_gen = sub.add_parser("gen", help="重画指定尺寸的六张底图")
    p_gen.add_argument("size", choices=["4", "5"], help="棋盘尺寸 4 或 5")
    p_gen.add_argument("--out", help="输出目录（4×4 默认拒绝覆盖 src/common）")

    sub.add_parser("verify", help="复测两套素材与 GEOMETRY 是否对齐（不写文件）")
    sub.add_parser("icons", help="生成 5×5 版图标 assets/board5/logo.png")

    args = parser.parse_args()
    geometry = parse_geometry()

    if args.action == "gen":
        cmd_gen(geometry, args.size, args.out)
    elif args.action == "verify":
        cmd_verify(geometry)
    elif args.action == "icons":
        cmd_icons()


if __name__ == "__main__":
    main()
