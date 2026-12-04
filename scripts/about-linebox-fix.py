#!/usr/bin/env python3
"""gh3 关于页行盒裁剪 bug 的等价复现 + 修复对照图。

gh3 实机（红米手表6 432×514、亮色主题）出现「每行字被上下切半、段间重叠、整页不能滚」。
根因不是字号，而是 .about-wrap 是 flex 纵列却没写 flex-shrink: 0：scroll 的内容视图把
12 个子项压进可视高（252 设计 px），行盒高度掉到字高以下，文字被节点边界裁掉；
又因为内容被压到「刚好塞满」，scroll 判定无可滚动内容 → 整页不能滑。

本脚本：
  1) 直接从 src/pages/index/index.ux 的 <style> 里读关于页的 font-size / line-height /
     padding / margin-top，图上的数值就是上线数值；
  2) 按 Vela 行盒模型渲染：line-height 即行盒高，字在行盒内纵向居中，超出行盒即被裁；
     AFTER 用修复后的 CSS 渲染 432×514 首屏 + 下滑一屏，并叠参考线（红=行盒边界、蓝=墨迹上下）；
  3) 单出「模拟裁切」放大条：同一行字在 18px / 6.3px / 3.6px 行盒下的可见量，
     BEFORE 一栏用真机实拍照片。

用法：
  python3 scripts/about-linebox-fix.py            # 出 docs/about-linebox-fix.png
  python3 scripts/about-linebox-fix.py --report   # 只打印测量表
"""
import argparse
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
UX = ROOT / "src" / "pages" / "index" / "index.ux"
OUT = ROOT / "docs" / "about-linebox-fix.png"
PHOTO = Path("/home/user/.doubao/agent_mode/workspace/.sessions/38458241457311490/"
             "attachments/attachment_1796329133_0")

CJK_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
CJK_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

BG = (0xEF, 0xE5, 0xDA)
FG = (0x59, 0x50, 0x3F)
DIM = (0x59, 0x50, 0x3F, 0xBA)
RULE = (0x59, 0x50, 0x3F, 0x28)
SW_ON = (0xFF, 0x86, 0x5D)
SW_OFF = (0x59, 0x50, 0x3F, 0x40)

DPR = 432 / 212          # ≈2.038
WATCH_VIEW_H = 252       # designWidth 212 下的可视高（设计 px）

ITEMS = [
    ("head", None, "关于", "1.2.0-gh3"),
    ("rule", None, None, None),
    ("sect", "about-sect", "玩法", None),
    ("body", "about-body", "25 格 · 滑动合并同数", None),
    ("body", "about-body", "凑出 2048 即胜，可撤销一步", None),
    ("sect", "about-sect", "设置", None),
    ("row", "about-name", "黑暗模式", False),
    ("row", "about-name", "动画效果", False),
    ("row", "about-name", "累加计分", True),
    ("sect", "about-sect", "关于", None),
    ("body", "about-body", "作者 CJackHwang", None),
    ("dim", "about-dim", "github.com/xiaoxun007/2048N", None),
    ("sect", "about-sect", "致谢", None),
    ("dim", "about-dim", "鸣谢 WaiJade / 乐色桶 / 无源流沙", None),
    ("dim", "about-dim", "上游 B2048 / 环10 移植", None),
]

# gh3 实机实测：可见墨迹高 / 应有墨迹高（由照片的像素带高反推）。
GH3_VISIBLE = {"about-sect": 0.19, "about-body": 0.35, "about-dim": 0.35,
               "about-name": 0.90, "about-h1": 0.65, "about-ver": 1.00}


def read_css():
    src = UX.read_text(encoding="utf-8")
    css = src[src.index("<style>"):src.index("</style>")]
    rules = {}
    for m in re.finditer(r"\.(about-[a-z0-9-]+)\s*\{([^}]*)\}", css):
        body = m.group(2)
        d = {}
        for prop in ("font-size", "line-height", "margin-top"):
            v = re.search(rf"{prop}\s*:\s*(-?\d+(?:\.\d+)?)px", body)
            if v:
                d[prop] = float(v.group(1))
        pad = re.search(r"padding\s*:\s*([^;]*);", body)
        if pad:
            d["padding"] = [x.strip() for x in pad.group(1).split()]
        d["shrink0"] = bool(re.search(r"flex-shrink\s*:\s*0", body))
        rules[m.group(1)] = d
    return src, rules


def vert_padding(rules, cls):
    p = rules[cls].get("padding")
    if not p:
        return 0.0, 0.0
    top = float(p[0].replace("px", ""))
    bot = float(p[2].replace("px", "")) if len(p) >= 3 else top
    return top, bot


def side_padding(rules, cls):
    p = rules[cls].get("padding")
    if not p:
        return 0.0
    if len(p) == 1:
        return float(p[0].replace("px", ""))
    return float(p[1].replace("px", ""))


def layout(rules):
    pad_top, pad_bot = vert_padding(rules, "about-wrap")
    y = pad_top
    out = []
    for kind, cls, text, extra in ITEMS:
        if kind == "head":
            h, mt = max(rules["about-h1"]["line-height"], rules["about-ver"]["line-height"]), 0
        elif kind == "rule":
            h, mt = 1.0, rules["about-rule"].get("margin-top", 0)
        elif kind == "row":
            h = rules["about-name"]["line-height"] + 2 * 5.0
            mt = rules["about-row"].get("margin-top", 0)
        else:
            h, mt = rules[cls]["line-height"], rules[cls].get("margin-top", 0)
        y += mt
        out.append({"kind": kind, "cls": cls, "text": text, "extra": extra,
                    "y": y, "h": h, "mt": mt})
        y += h
    return out, y + pad_bot, pad_top, pad_bot


def ink_ratio(fs):
    """MiSans 的 CJK 墨迹高约为字号的 0.88（含上下伸部后仍留 12% 余量）。"""
    return 0.88


def paste_line(canvas, x, y_top, box_h, text, fs_px, color, bold, max_w):
    """画一行字：行盒高 box_h，字纵向居中，超出行盒被裁（用临时图层实现裁切）。"""
    font = ImageFont.truetype(CJK_BOLD if bold else CJK_REG, fs_px)
    box = max(1, int(round(box_h)))
    tile = Image.new("RGBA", (int(max_w), box), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    d.text((2, box / 2), text, font=font, fill=color, anchor="lm")
    canvas.alpha_composite(tile, (int(x), int(round(y_top))), source=(0, 0, tile.width, box))


def render_content(rules, items, scale, mode="after", with_guides=False, bg=BG):
    """整块内容（高度自适应）按 scale 渲染；mode='gh3' 按实测压缩比例裁字。"""
    pad_left = side_padding(rules, "about-wrap")
    pad_top, pad_bot = vert_padding(rules, "about-wrap")
    design_w = 212
    content_h = max(it["y"] + it["h"] for it in items) + pad_bot

    # gh3：flex 等比压缩（可视高 − padding − 所有 margin，按 base 高分配）
    if mode == "gh3":
        base = sum(it["h"] for it in items)
        margins = sum(it["mt"] for it in items)
        avail = max(0.0, WATCH_VIEW_H - pad_top - pad_bot - margins)
        k = min(1.0, avail / base) if base else 1.0
    else:
        k = 1.0

    W = int(round(design_w * scale))
    H = int(round(content_h * scale)) + 2
    img = Image.new("RGBA", (W, H), bg + (255,))
    inner_w = int(round((design_w - 2 * pad_left) * scale))
    if with_guides:  # 先画参考线再画字，线条只从字缝与页面边距露出，不压字。
        d = ImageDraw.Draw(img)
        # 只在前三个文字项（玩法标题 + 两行玩法正文）上叠参考线，避免整页被打满横线。
        marked = 0
        for it in items:
            if it["cls"] not in ("about-sect", "about-body") or marked >= 3:
                continue
            marked += 1
            fs = rules[it["cls"]]["font-size"]
            y0, y1 = it["y"] * scale, (it["y"] + it["h"]) * scale
            ink = fs * ink_ratio(fs) * scale
            cy = (y0 + y1) / 2
            d.line([0, y0, W, y0], fill=(214, 62, 62, 210), width=1)
            d.line([0, y1, W, y1], fill=(214, 62, 62, 210), width=1)
            d.line([pad_left * scale, cy - ink / 2, W - pad_left * scale, cy - ink / 2],
                   fill=(42, 118, 216, 210), width=1)
            d.line([pad_left * scale, cy + ink / 2, W - pad_left * scale, cy + ink / 2],
                   fill=(42, 118, 216, 210), width=1)

    for it in items:
        y = it["y"] * scale
        kind, cls = it["kind"], it["cls"]
        if kind == "rule":
            ImageDraw.Draw(img).rectangle([0, y, W, y + max(1, scale * 0.5)], fill=RULE)
            continue
        if kind == "head":
            h1 = dict(rules["about-h1"], color=FG, bold=True)
            ver = dict(rules["about-ver"], color=DIM, bold=False)
            paste_line(img, pad_left * scale, y, rules["about-h1"]["line-height"] * scale * k,
                       it["text"], round(rules["about-h1"]["font-size"] * scale), FG, True, inner_w)
            vfs = round(rules["about-ver"]["font-size"] * scale)
            vfont = ImageFont.truetype(CJK_REG, vfs)
            vw = int(vfont.getlength(it["extra"]))
            vbox = max(1, int(rules["about-ver"]["line-height"] * scale * k))
            vtile = Image.new("RGBA", (vw + 2, vbox), (0, 0, 0, 0))
            ImageDraw.Draw(vtile).text((1, vbox / 2), it["extra"], font=vfont, fill=DIM, anchor="lm")
            img.alpha_composite(vtile, (W - int(pad_left * scale) - vw - 2,
                                        int(y + (rules["about-h1"]["line-height"] * k
                                                 - rules["about-ver"]["line-height"] * k) * scale)))
            continue
        if kind == "row":
            row_h = it["h"] * scale * k
            lh = rules["about-name"]["line-height"] * scale * k
            paste_line(img, pad_left * scale, y + (row_h - lh) / 2, lh, it["text"],
                       round(rules["about-name"]["font-size"] * scale), FG, False, inner_w)
            tw, th = 30 * scale, 18 * scale
            tx, ty = W - pad_left * scale - tw, y + (row_h - th) / 2
            dd = ImageDraw.Draw(img)
            dd.rounded_rectangle([tx, ty, tx + tw, ty + th], radius=th / 2,
                                 fill=SW_ON if it["extra"] else SW_OFF)
            kr = 6 * scale
            kx = tx + (15 * scale if it["extra"] else 3 * scale)
            dd.ellipse([kx, ty + th / 2 - kr, kx + 2 * kr, ty + th / 2 + kr], fill=(255, 255, 255))
            continue

        col = FG if cls == "about-body" else DIM
        vis = GH3_VISIBLE.get(cls, 1.0) if mode == "gh3" else 1.0
        paste_line(img, pad_left * scale, y, it["h"] * scale * k * vis, it["text"],
                   round(rules[cls]["font-size"] * scale), col, cls == "about-sect", inner_w)

    return img


def panel(img, height_px, width_px, offset=0):
    """从整块内容里取一屏（模拟 scroll 的窗口）。"""
    out = Image.new("RGBA", (width_px, height_px), BG + (255,))
    src = img.crop((0, int(offset), width_px, int(offset) + height_px))
    out.alpha_composite(src, (0, 0))
    return out


def photo_panel(target_h):
    if not PHOTO.exists():
        return None
    im = Image.open(PHOTO).convert("RGB")
    crop = im.crop((356, 1056, 1612, 2527))
    w = round(crop.width * target_h / crop.height)
    return crop.resize((w, target_h), Image.LANCZOS)


def text(d, xy, s, px, fill=(30, 30, 30), bold=False):
    ImageDraw.Draw(d).text(xy, s, font=ImageFont.truetype(CJK_BOLD if bold else CJK_REG, px), fill=fill)


def build_report(rules, items, content_h, pad_top, pad_bot):
    lines = [f"{'类名':<12}{'字号':>5}{'行高':>6}{'倍率':>6}{'墨迹':>6}   行盒余量"]
    for cls in ("about-h1", "about-ver", "about-sect", "about-body", "about-dim", "about-name"):
        r = rules[cls]
        fs, lh = r["font-size"], r["line-height"]
        ink = fs * ink_ratio(fs)
        lines.append(f"{cls:<12}{fs:>5.1f}{lh:>6.1f}{lh/fs:>6.2f}{ink:>6.1f}   "
                     f"{lh-ink:+.1f}px")
    lines += ["", f".about-row 上下 padding 5px + 文字行高 → 行盒 {rules['about-name']['line-height']+10:.0f}px（无固定 height）",
              f"内容总高 {content_h:.0f} 设计 px / 手表可视 {WATCH_VIEW_H} → {content_h/WATCH_VIEW_H*100:.0f}%（必然滚动）",
              f"胶囊屏 212×520 可视 520 → {content_h/520*100:.0f}%（单屏可容纳）",
              f"手表 DPR {DPR:.3f}：正文 12px = {12*DPR:.1f} 物理 px，墨迹 ≈ {12*ink_ratio(12)*DPR:.1f} 物理 px",
              "", "gh3 实机实测「可见墨迹高/应有墨迹高」："]
    for k, v in GH3_VISIBLE.items():
        lines.append(f"  {k}: {v:.0%}")
    lines += ["", "gh3 原值（源码原样）：h1 18/24=1.33、ver 11/16=1.45、sect 13.5/18=1.33、",
              "body 12/17=1.42、dim 11/16=1.45、name 12/17=1.42、.about-row height:28px",
              "→ 行高均 ≥1.33×，没有「line-height < font-size」；字形是被容器压缩后的行盒切断的。"]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    _, rules = read_css()
    items, content_h, pad_top, pad_bot = layout(rules)

    if args.report:
        print(build_report(rules, items, content_h, pad_top, pad_bot))
        return

    S = DPR                       # 手表：1 设计 px = 2.038 物理 px
    watch_w = int(round(212 * S))            # 432
    watch_h = int(round(WATCH_VIEW_H * S))   # 513
    after_full = render_content(rules, items, S, mode="after", with_guides=True)
    gh3_full = render_content(rules, items, S, mode="gh3")

    first = panel(after_full, watch_h, watch_w, 0)
    second = panel(after_full, watch_h, watch_w, int(round(152 * S)))  # 下滑一屏

    cap = render_content(rules, items, 1.0, mode="after")
    cap_h = min(cap.height, 520)
    capsule = panel(cap, cap_h, 212)

    photo = photo_panel(watch_h)

    # 画布
    M, GAP = 26, 26
    top_band = 112
    row1_h = watch_h
    zoom_scale = 3.2
    ztile_w = int(round(176 * zoom_scale))
    row2_h = max(520, 44 + 3 * (24 + 70 + 40) + 40)
    notes_h = 130
    W = M + watch_w + GAP + watch_w + GAP + watch_w + M
    W = max(W, M + 212 + GAP + 26 + ztile_w + 120 + M)
    H = top_band + row1_h + 44 + row2_h + notes_h + M
    canvas = Image.new("RGBA", (W, H), (246, 244, 241, 255))
    d = canvas

    text(d, (M, 20), "2048N 关于页 · 行盒裁剪 bug 复现与修复（gh3 实机 → 本地修复版；版本仍为 1.2.0-gh3 / 114523）", 26, bold=True)
    text(d, (M, 58), "根因：.about-wrap 是 flex 纵列但没有 flex-shrink: 0 → scroll 的内容视图把 12 个子项压进 252 设计 px，", 17, fill=(85, 85, 85))
    text(d, (M, 82), "行盒（= line-height）被压到字高以下 → 每行只剩一条带；内容又「刚好塞满」，scroll 判定无可滚内容 → 整页滑不动。", 17, fill=(85, 85, 85))

    y = top_band
    if photo:
        canvas.alpha_composite(photo.convert("RGBA"), (M, y))
    text(d, (M, y + row1_h + 8), "BEFORE · 真机实拍 432×514（亮色）", 15, fill=(165, 45, 45))

    x2 = M + watch_w + GAP
    canvas.alpha_composite(first, (x2, y))
    text(d, (x2, y + row1_h + 8), "AFTER · 首屏（红=行盒边界 蓝=墨迹上下）", 15, fill=(28, 95, 62))

    x3 = x2 + watch_w + GAP
    canvas.alpha_composite(second, (x3, y))
    text(d, (x3, y + row1_h + 8), "AFTER · 下滑一屏（scroll 生效）", 15, fill=(28, 95, 62))

    y2 = y + row1_h + 44
    canvas.alpha_composite(capsule, (M, y2))
    text(d, (M, y2 + cap_h + 8), "AFTER · 胶囊屏 212×520（单屏容纳 78%）", 15, fill=(28, 95, 62))

    zx = M + 212 + GAP + 26
    text(d, (zx, y2), "模拟裁切：同一行字在不同行盒高度下（放大 3.2×）", 20, bold=True)
    samples = [
        ("修复后：行盒 18px（1.50×），墨迹 10.6px", rules["about-body"]["line-height"], "完整", True),
        ("gh3 正文：行盒 ≈6.3px（实测可见 35%）", rules["about-body"]["line-height"] * 0.35, "被切", False),
        ("gh3 段标题：行盒 ≈3.6px（实测可见 19%）", rules["about-sect"]["line-height"] * 0.19, "几乎全切", False),
    ]
    sy = y2 + 38
    for label_, box_design, verdict, ok in samples:
        text(d, (zx, sy), label_, 16, fill=(70, 70, 70))
        sy += 23
        boxpx = max(2, int(round(box_design * zoom_scale)))
        tile = Image.new("RGBA", (ztile_w, boxpx), BG + (255,))
        td = ImageDraw.Draw(tile)
        fs = round(12 * zoom_scale)
        td.text((4, boxpx / 2), "凑出 2048 即胜，可撤销一步",
                font=ImageFont.truetype(CJK_BOLD, fs), fill=FG, anchor="lm")
        ink = 12 * ink_ratio(12) * zoom_scale
        cy = boxpx / 2
        td.line([0, 0, ztile_w, 0], fill=(214, 62, 62, 255))
        td.line([0, boxpx - 1, ztile_w, boxpx - 1], fill=(214, 62, 62, 255))
        td.line([0, cy - ink / 2, ztile_w, cy - ink / 2], fill=(42, 118, 216, 255))
        td.line([0, cy + ink / 2, ztile_w, cy + ink / 2], fill=(42, 118, 216, 255))
        canvas.alpha_composite(tile, (zx, sy))
        text(d, (zx + ztile_w + 14, sy + max(0, boxpx / 2 - 10)), verdict, 18,
             fill=(28, 118, 70) if ok else (178, 40, 40), bold=True)
        sy += boxpx + 40

    ny = y2 + row2_h + 6
    for line in [
        "注：gh3 原值 h1 18/24=1.33×、sect 13.5/18=1.33× 只是偏紧，不是主因；照片实测纯文字项只剩 19%–35% 墨迹，",
        "而带固定 28px 盒的开关行还留 90% —— 差异来自「是否被 flex 压缩」。修复：行高 1.39–1.50×、所有项 flex-shrink: 0、",
        ".about-row 去掉 height:28px 改 padding:5px 0 撑高、.about-wrap 高度自适应（内容 404 设计 px > 可视 252，交给 scroll）。",
    ]:
        text(d, (M, ny), line, 16, fill=(80, 80, 80))
        ny += 24

    OUT.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(OUT, quality=95)
    print(f"saved {OUT} {canvas.size}")
    print(build_report(rules, items, content_h, pad_top, pad_bot))


if __name__ == "__main__":
    sys.exit(main())
