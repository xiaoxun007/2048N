#!/usr/bin/env python3
"""量化三套布局里每个位图素材的「显示尺寸 vs 源像素」比例。

用来说明红米手表 6（432×514，designWidth=212 → DPR≈2.038）上按钮位图
是被拉伸使用的：按钮的 CSS 尺寸按设计像素给出，乘以 DPR 后远大于素材本身的
像素数，等于「1× 素材当 2× 用」。

    python3 scripts/button-scale-audit.py            # 打印表格
    python3 scripts/button-scale-audit.py --markdown  # 输出 markdown 表格
"""

import argparse
import re
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    raise SystemExit("需要 Pillow：pip install pillow")

ROOT = Path(__file__).resolve().parent.parent
UX = ROOT / "src" / "pages" / "index" / "index.ux"
COMMON = ROOT / "src" / "common"
LEGACY = ROOT / "docs" / "legacy-buttons"   # 现由矢量按钮替代，仅留作对照/审计

DESIGN_WIDTH = 212.0
SCREENS = {
    "capsule": {"device": (212, 520), "label": "胶囊屏 Band10/11 212×520"},
    "rect": {"device": (432, 303), "label": "矩形屏 9Pro/10Pro 432×设计 303"},
    "watch": {"device": (432, 514), "label": "红米手表6 432×514"},
}

# 每个位图：显示矩形（设计像素）来自 index.ux 的 CSS，按布局给出。
SHOW = {
    "reset.png": {"capsule": (92, 64), "rect": (56, 40), "watch": (48, 34)},
    "undo.png": {"capsule": (92, 64), "rect": (56, 40), "watch": (48, 34)},
    "info.png": {"capsule": (83, 62), "rect": (56, 40), "watch": (48, 34)},
    "back.png": {"capsule": (102, 72), "rect": (36, 26), "watch": (36, 26)},
    # 已移除：about.png（菜单页改成矢量分区列表）、true.png / false.png
    #（三个开关改成 CSS 轨道+圆点），包体里不再有这三张素材。
}


def source_path(name):
    """按钮位图已移到 docs/legacy-buttons（不进包体），其余素材仍在 src/common。"""
    for base in (LEGACY, COMMON):
        if (base / name).exists():
            return base / name
    raise SystemExit(f"找不到素材 {name}")


def source_size(name):
    with Image.open(source_path(name)) as im:
        return im.size


def rows():
    out = []
    for name, layout_show in SHOW.items():
        sw, sh = source_size(name)
        for layout, (dw, dh) in layout_show.items():
            device_w, device_h = SCREENS[layout]["device"]
            dpr = device_w / DESIGN_WIDTH
            phys_w, phys_h = dw * dpr, dh * dpr
            out.append(
                {
                    "asset": name,
                    "layout": layout,
                    "dpr": dpr,
                    "design": (dw, dh),
                    "phys": (phys_w, phys_h),
                    "source": (sw, sh),
                    "sx": phys_w / sw,
                    "sy": phys_h / sh,
                    # 素材实际提供了多少设备像素（1.0 = 1:1 够用，<1 表示被拉伸）
                    "coverage": (sw / phys_w, sh / phys_h),
                }
            )
    return out


def fmt(v):
    return f"{v:.2f}"


def print_table(markdown=False):
    data = rows()
    if markdown:
        print("| 素材 | 布局 | DPR | 显示(设计px) | 显示(物理px) | 源像素 | 放大倍率 w×h | 素材像素覆盖率 |")
        print("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for r in data:
            print(
                f"| {r['asset']} | {r['layout']} | {fmt(r['dpr'])} | "
                f"{r['design'][0]:.0f}×{r['design'][1]:.0f} | "
                f"{r['phys'][0]:.1f}×{r['phys'][1]:.1f} | "
                f"{r['source'][0]}×{r['source'][1]} | "
                f"{fmt(r['sx'])}×{fmt(r['sy'])} | "
                f"{r['coverage'][0]*100:.0f}% / {r['coverage'][1]*100:.0f}% |"
            )
        return
    header = f"{'素材':<12}{'布局':<9}{'DPR':>6}{'显示设计':>12}{'显示物理':>14}{'源像素':>10}{'放大':>14}{'覆盖率':>14}"
    print(header)
    print("-" * len(header))
    for r in data:
        print(
            f"{r['asset']:<12}{r['layout']:<9}{fmt(r['dpr']):>6}"
            f"{r['design'][0]:>6.0f}×{r['design'][1]:<5.0f}"
            f"{r['phys'][0]:>6.1f}×{r['phys'][1]:<7.1f}"
            f"{r['source'][0]:>5}×{r['source'][1]:<4}"
            f"{r['sx']:>6.2f}×{r['sy']:<7.2f}"
            f"{r['coverage'][0]*100:>6.0f}%/{r['coverage'][1]*100:<6.0f}%"
        )
    print()
    stretched = [r for r in data if r["sx"] > 1.0 or r["sy"] > 1.0]
    worst = max(stretched, key=lambda r: max(r["sx"], r["sy"]))
    print(f"被拉伸（放大倍率 >1.00）的条目共 {len(stretched)} 条；"
          f"最大放大 {worst['asset']} @ {worst['layout']} "
          f"{worst['sx']:.2f}×{worst['sy']:.2f}×")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--markdown", action="store_true", help="输出 markdown 表格")
    print_table(ap.parse_args().markdown)
