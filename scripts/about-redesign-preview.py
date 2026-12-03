#!/usr/bin/env python3
"""渲染「关于」页重设计的 3 个方案稿：红米手表6 432×514 与胶囊屏 212×520。

现有实现是一张 212×1069 的静态长图 ``about.png``（近黑底 + 粉色 2048 字样），
不能滚、没有版本号/玩法/作者，在 432×514 屏上按 DPR≈2.038 放大后模糊。本脚本
按「矢量文本 + CSS 排版」把三种信息结构渲成真实物理像素的静止画面，用于选型，
**不改动仓库里的任何代码或素材**。

坐标全部写在 212 设计像素空间，渲染时乘以该屏 DPR（手表 432/212 = 2.038，
胶囊 212/212 = 1.0），与 manifest.json 的 designWidth 一致。

    python3 scripts/about-redesign-preview.py            # 出 docs/about-redesign-preview.png
    python3 scripts/about-redesign-preview.py --report   # 打印每个方案的行宽/占屏比
"""

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
CJK_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
CJK_R = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

SCREENS = {
    "watch": {"device": (432, 514), "design": (212, 252), "label": "红米手表6 432×514"},
    "capsule": {"device": (212, 520), "design": (212, 520), "label": "胶囊屏 212×520"},
}

# 配色全部取自现有主题变量，没有新造一套色
THEME = {
    "light": {
        "bg": "#EFE5DA",          # tile-light-2（卡面当页面底色，对比度 6.39:1）
        "fg": "#59503f",          # 方块文字色
        "muted": (89, 80, 63, 184),
        "rule": (89, 80, 63, 46),
        "accent": "#ff865d",      # tile-light-32（开关 on）
        "lit": ["#ebc22c", "#ff865d", "#fcb477"],
        "switch_off": (89, 80, 63, 64),
        "switch_knob": "#ffffff",
        "back": (89, 80, 63, 210),
    },
    "dark": {
        "bg": "#111111",          # .bg-dark
        "fg": "#EFE5DA",          # tile-dark-2 文字色
        "muted": (239, 229, 218, 158),
        "rule": (239, 229, 218, 41),
        "accent": "#ebc22c",
        "lit": ["#ebc22c", "#fcb477", "#F0E0C9"],
        "switch_off": (239, 229, 218, 61),
        "switch_knob": "#ffffff",
        "back": (255, 255, 255, 200),
    },
}


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def version_name():
    with open(ROOT / "src" / "manifest.json", encoding="utf-8") as f:
        return json.load(f)["versionName"]


VER = version_name()
TOGGLES = [("黑暗模式", True), ("动画效果", True), ("累加计分", False)]


class Canvas:
    """以设计像素为单位作画，内部乘 DPR；记录内容最低点与行宽溢出。"""

    def __init__(self, screen, theme, design_w=212):
        scr = SCREENS[screen]
        self.screen = screen
        self.dpr = scr["device"][0] / scr["design"][0]
        self.W, self.H = scr["device"]
        self.design_w = design_w
        self.design_h = scr["design"][1]
        self.img = Image.new("RGB", (self.W, self.H), hex2rgb(THEME[theme]["bg"]))
        self.draw = ImageDraw.Draw(self.img, "RGBA")
        self.used = 0.0
        self.overflow = []
        self.widths = []

    # -- 基础图元 -------------------------------------------------------
    def text(self, x, y, s, size, color, bold=True, maxw=None, tag=""):
        px = max(1, int(round(size * self.dpr)))
        font = ImageFont.truetype(CJK_B if bold else CJK_R, px)
        tw = self.draw.textlength(s, font=font) / self.dpr
        self.widths.append((tag or s, round(size, 1), round(tw, 1)))
        if maxw is not None and tw > maxw + 0.5:
            self.overflow.append((tag or s, round(tw, 1), round(maxw, 1)))
        self.draw.text((x * self.dpr, y * self.dpr), s, font=font, fill=color)
        self.used = max(self.used, y + size * 1.32)
        return tw

    def tw(self, s, size, bold=True):
        """只量不画。"""
        px = max(1, int(round(size * self.dpr)))
        font = ImageFont.truetype(CJK_B if bold else CJK_R, px)
        return self.draw.textlength(s, font=font) / self.dpr

    def rule(self, x, y, w, theme):
        self.draw.rectangle(
            [x * self.dpr, y * self.dpr,
             (x + w) * self.dpr, (y + 0.9) * self.dpr],
            fill=THEME[theme]["rule"])
        self.used = max(self.used, y + 0.9)

    def switch(self, x, y, on, theme):
        th = THEME[theme]
        w, h = 30, 16
        self.draw.rounded_rectangle(
            [x * self.dpr, y * self.dpr, (x + w) * self.dpr, (y + h) * self.dpr],
            radius=h / 2 * self.dpr,
            fill=hex2rgb(th["accent"]) if on else th["switch_off"])
        knob = h - 4                     # 12 设计 px，圆心落在轨道端部圆心上，不会顶出胶囊
        cy = y + h / 2
        cx = x + (w - h / 2) if on else x + h / 2
        self.draw.ellipse(
            [(cx - knob / 2) * self.dpr, (cy - knob / 2) * self.dpr,
             (cx + knob / 2) * self.dpr, (cy + knob / 2) * self.dpr],
            fill=hex2rgb(th["switch_knob"]))
        self.used = max(self.used, y + h)

    def back(self, x, y, theme):
        s = 9
        col = THEME[theme]["back"]
        wdt = max(1, int(round(1.6 * self.dpr)))
        self.draw.line([(x + s) * self.dpr, y * self.dpr,
                        x * self.dpr, (y + s / 2) * self.dpr], fill=col, width=wdt)
        self.draw.line([x * self.dpr, (y + s / 2) * self.dpr,
                        (x + s) * self.dpr, (y + s) * self.dpr], fill=col, width=wdt)
        self.used = max(self.used, y + s)

    def mini_board(self, x, y, size, theme):
        """5×5 棋盘缩略图（矢量圆角格），替代 about.png 里的方块雕塑。"""
        th = THEME[theme]
        cell = size / 5
        gap = cell * 0.13
        for r in range(5):
            for c in range(5):
                self._cell(x, y, cell, gap, r, c, th["switch_off"])
        for (r, c), col in zip(((4, 4), (3, 3), (0, 0)), th["lit"]):
            self._cell(x, y, cell, gap, r, c, hex2rgb(col))
        self.used = max(self.used, y + size)

    def _cell(self, x, y, cell, gap, r, c, col):
        self.draw.rounded_rectangle(
            [(x + c * cell + gap) * self.dpr, (y + r * cell + gap) * self.dpr,
             (x + (c + 1) * cell - gap) * self.dpr,
             (y + (r + 1) * cell - gap) * self.dpr],
            radius=cell * 0.22 * self.dpr, fill=col)


# -- 三套方案 ------------------------------------------------------------
# 同一份参数表驱动，watch / capsule 只是字体与间距不同
P = {
    "watch": dict(m=16, top=20, title=18, ver=11, body=12, small=11,
                  row=28, gap1=6, gap2=8, gap3=4, gap4=10),
    "capsule": dict(m=22, top=44, title=22, ver=12, body=13, small=12,
                    row=32, gap1=9, gap2=12, gap3=7, gap4=16),
}


def scheme_a(cv, theme, p, y, right):
    """A 极简信息卡：标题 → 版本 → 一条玩法 + 一行操作 → 3 个开关 → 作者/仓库。"""
    cv.back(8, y - 14, theme)
    cv.text(p["m"], y, "2048N", p["title"], THEME[theme]["fg"], maxw=right - 2 * p["m"], tag="A 标题")
    y += p["title"] * 1.15
    cv.text(p["m"], y, f"v{VER} · 5×5 单包", p["ver"], THEME[theme]["muted"], bold=False,
            maxw=right - 2 * p["m"], tag="A 版本")
    y += p["ver"] * 1.5 + p["gap1"]
    cv.rule(p["m"], y, right - p["m"], theme)
    y += p["gap2"]
    cv.text(p["m"], y, "滑动合并同数，凑出 2048。", p["body"], THEME[theme]["fg"],
            maxw=right - 2 * p["m"], tag="A 玩法")
    y += p["body"] * 1.42
    cv.text(p["m"], y, "四方向滑动 · 撤销可回一步", p["small"], THEME[theme]["muted"],
            bold=False, maxw=right - 2 * p["m"], tag="A 操作")
    y += p["small"] * 1.5 + p["gap3"]
    for label, on in TOGGLES:
        cv.text(p["m"], y + 1, label, p["body"], THEME[theme]["fg"], maxw=90, tag="A 开关名")
        cv.switch(right - p["m"] - 30, y, on, theme)
        y += p["row"]
    y += p["gap4"]
    cv.text(p["m"], y, "作者 CJackHwang", p["small"], THEME[theme]["muted"], bold=False,
            maxw=right - 2 * p["m"], tag="A 作者")
    y += p["small"] * 1.45
    cv.text(p["m"], y, "github.com/xiaoxun007/2048N", p["small"] - 1, THEME[theme]["muted"],
            bold=False, maxw=right - 2 * p["m"], tag="A 仓库")
    return y + p["small"]


def scheme_b(cv, theme, p, y, right):
    """B 分区列表：标题区 + 玩法 / 设置 / 关于 / 致谢，细分割线分段。"""
    cv.back(8, y - 12, theme)
    cv.text(p["m"], y, "关于", p["title"] * 0.75, THEME[theme]["fg"], maxw=120, tag="B 标题")
    vtxt = f"v{VER}"
    vw = cv.tw(vtxt, p["ver"], bold=False)
    cv.text(right - vw - p["m"], y + 2, vtxt, p["ver"], THEME[theme]["muted"], bold=False,
            maxw=80, tag="B 版本")
    y += p["title"] * 0.75 * 1.4
    cv.rule(p["m"], y, right - p["m"], theme)
    y += p["gap2"]

    def sect(title):
        nonlocal y
        cv.text(p["m"], y, title, p["small"], THEME[theme]["muted"], maxw=100, tag=f"B 段名{title}")
        y += p["small"] * 1.42

    sect("玩法")
    cv.text(p["m"], y, "25 格 · 滑动合并同数", p["body"] * 0.92, THEME[theme]["fg"],
            maxw=right - 2 * p["m"], tag="B 玩法1")
    y += p["small"] * 1.4
    cv.text(p["m"], y, "凑出 2048 即胜，可撤销一步", p["small"], THEME[theme]["fg"],
            maxw=right - 2 * p["m"], tag="B 玩法2")
    y += p["small"] * 1.55

    sect("设置")
    for label, on in TOGGLES:
        cv.text(p["m"], y, label, p["body"] * 0.92, THEME[theme]["fg"], maxw=90, tag="B 开关名")
        cv.switch(right - p["m"] - 30, y - 1, on, theme)
        y += p["row"] - 3
    y += p["gap3"]

    sect("关于")
    cv.text(p["m"], y, "作者 CJackHwang", p["small"], THEME[theme]["fg"],
            maxw=right - 2 * p["m"], tag="B 作者")
    y += p["small"] * 1.4
    cv.text(p["m"], y, "github.com/xiaoxun007/2048N", p["small"] - 1, THEME[theme]["muted"],
            bold=False, maxw=right - 2 * p["m"], tag="B 仓库")
    y += p["small"] * 1.55

    sect("致谢")
    cv.text(p["m"], y, "鸣谢 WaiJade / 乐色桶 / 无源流沙", p["small"] - 1, THEME[theme]["muted"],
            bold=False, maxw=right - 2 * p["m"], tag="B 鸣谢")
    y += p["small"] * 1.4
    cv.text(p["m"], y, "上游 B2048 / 环10 移植", p["small"] - 1, THEME[theme]["muted"],
            bold=False, maxw=right - 2 * p["m"], tag="B 上游")
    return y + p["small"] * 1.05


def scheme_c(cv, theme, p, y, right):
    """C 图文混合：5×5 棋盘缩略图做视觉锚点 + 标题 + 玩法 + 开关。"""
    board = p["title"] * 2.2
    cv.back(8, y - 12, theme)
    cv.mini_board(p["m"], y, board, theme)
    cv.text(p["m"] + board + 9, y + 1, "2048N", p["title"] * 0.86, THEME[theme]["fg"],
            maxw=right - 2 * p["m"] - board - 9, tag="C 标题")
    cv.text(p["m"] + board + 9, y + p["title"] * 1.2, f"v{VER} · 5×5", p["small"],
            THEME[theme]["muted"], bold=False, maxw=right - 2 * p["m"] - board - 9, tag="C 版本")
    y += board + p["gap2"]
    cv.rule(p["m"], y, right - p["m"], theme)
    y += p["gap2"]
    cv.text(p["m"], y, "滑动合并同数，凑出 2048。", p["body"], THEME[theme]["fg"],
            maxw=right - 2 * p["m"], tag="C 玩法")
    y += p["body"] * 1.42
    cv.text(p["m"], y, "四方向滑动 · 撤销可回一步", p["small"], THEME[theme]["muted"],
            bold=False, maxw=right - 2 * p["m"], tag="C 操作")
    y += p["small"] * 1.5 + p["gap3"]
    for label, on in TOGGLES:
        cv.text(p["m"], y + 1, label, p["body"], THEME[theme]["fg"], maxw=90, tag="C 开关名")
        cv.switch(right - p["m"] - 30, y, on, theme)
        y += p["row"]
    y += p["gap4"]
    cv.text(p["m"], y, "CJackHwang · xiaoxun007", p["small"], THEME[theme]["muted"],
            bold=False, maxw=right - 2 * p["m"], tag="C 署名")
    return y + p["small"]


SCHEMES = {
    "A 极简信息卡": scheme_a,
    "B 分区列表": scheme_b,
    "C 图文混合": scheme_c,
}


def render(name, screen, theme):
    """两遍：先量内容高度；胶囊屏内容不多时把整块垂直居中。"""
    scr = SCREENS[screen]
    p = P[screen]
    cv = Canvas(screen, theme)
    used = SCHEMES[name](cv, theme, p, p["top"], 212)
    y0 = p["top"]
    if screen == "capsule" and used < cv.design_h - 40:
        y0 = p["top"] + (cv.design_h - used - 12) / 2
    cv2 = Canvas(screen, theme)
    SCHEMES[name](cv2, theme, p, y0, 212)
    return cv2, used


def fade_hint(sh, x, y, w, h, bg, hint=(255, 255, 255, 210)):
    """超出单屏的帧：底部渐隐 + 下箭头，表示内容靠 <scroll> 续读。"""
    d = ImageDraw.Draw(sh, "RGBA")
    fade_h = 54
    for i in range(fade_h):
        a = int(255 * (i / fade_h) ** 1.6)
        d.rectangle([x, y + h - fade_h + i, x + w, y + h - fade_h + i + 1],
                    fill=hex2rgb(bg) + (a,))
    cx, cy = x + w // 2, y + h - 22
    for k in (0, 1):
        d.line([cx - 11, cy - 4 + k * 9, cx, cy + 5 + k * 9], fill=hint, width=3)
        d.line([cx, cy + 5 + k * 9, cx + 11, cy - 4 + k * 9], fill=hint, width=3)


def sheet():
    frames, meta = {}, {}
    for name in SCHEMES:
        for scr in SCREENS:
            for th in ("light", "dark"):
                cv, used = render(name, scr, th)
                frames[(name, scr, th)] = cv.img
                meta[(name, scr, th)] = (used, cv)

    PAD, GAP, TOP = 26, 20, 92
    COLW = 432
    row_h = 514 + 62
    total_w = PAD * 2 + COLW * 3 + GAP * 2
    total_h = TOP + row_h + 10 + 520 + 40 + 514 + 64
    sh = Image.new("RGB", (total_w, total_h), (250, 249, 247))
    d = ImageDraw.Draw(sh)
    f_title = ImageFont.truetype(CJK_B, 23)
    f_col = ImageFont.truetype(CJK_B, 16)
    f_sm = ImageFont.truetype(CJK_R, 13)

    d.text((PAD, 8), "「关于」页重设计 3 方案 · 真实物理像素渲染（上：红米手表6 432×514｜下：胶囊屏 212×520）",
           font=f_title, fill=(25, 25, 25))
    d.text((PAD, 40), f"版本号读自 manifest.json：v{VER}（发版升到 gh3 时同步改一处）；亮色底用 tile-light-2 #EFE5DA（正文 6.39:1），暗色底 #111111（正文 15.2:1）",
           font=f_sm, fill=(110, 110, 110))

    y = TOP
    for i, name in enumerate(SCHEMES):
        x = PAD + i * (COLW + GAP)
        sh.paste(frames[(name, "watch", "light")], (x, y))
        d.rectangle([x - 1, y - 1, x + 432, y + 514], outline=(208, 206, 202))
        used, cv = meta[(name, "watch", "light")]
        p = P["watch"]
        d.text((x, y - 26), name, font=f_col, fill=(45, 45, 45))
        state = "单屏可容纳" if used <= cv.design_h else f"超出 {used - cv.design_h:.0f}px，需滚动"
        d.text((x, y + 517), f"内容 {used:.0f}/252 设计px（{used/252*100:.0f}%）· {state}",
               font=f_sm, fill=(80, 80, 80))
        d.text((x, y + 535), f"标题 {p['title']:.0f}／正文 {p['body']:.0f}／次要 {p['small']:.0f} 设计px → 物理 ≈{p['title']*2.038:.0f}／{p['body']*2.038:.0f}／{p['small']*2.038:.0f}px",
               font=f_sm, fill=(125, 125, 125))
        d.text((x, y + 553), f"行高 {p['body']*1.42:.1f}px／左对齐／边距 {p['m']}px", font=f_sm, fill=(125, 125, 125))
        if used > cv.design_h:
            fade_hint(sh, x, y, 432, 514, "EFE5DA", (89, 80, 63, 200))

    y2 = TOP + row_h + 10
    for i, name in enumerate(SCHEMES):
        x = PAD + i * (COLW + GAP)
        sh.paste(frames[(name, "capsule", "light")], (x, y2))
        d.rectangle([x - 1, y2 - 1, x + 212, y2 + 520], outline=(208, 206, 202))
        used, cv = meta[(name, "capsule", "light")]
        p = P["capsule"]
        d.text((x + 226, y2 + 8), "胶囊屏 212×520（DPR 1.0）", font=f_col, fill=(45, 45, 45))
        d.text((x + 226, y2 + 34), f"内容 {used:.0f}/520 px（{used/520*100:.0f}%）· 垂直居中",
               font=f_sm, fill=(80, 80, 80))
        d.text((x + 226, y2 + 54), f"边距 {p['m']}／标题 {p['title']}／正文 {p['body']}", font=f_sm, fill=(125, 125, 125))
        d.text((x + 226, y2 + 74), "同一份内容，靠留白撑满长屏", font=f_sm, fill=(125, 125, 125))

    y3 = y2 + 520 + 38
    d.text((PAD, y3 - 24), "暗色主题同一套排版：底 #111111 / 正文 #EFE5DA / 次要 #EFE5DA@62% / 强调 #ebc22c",
           font=f_sm, fill=(90, 90, 90))
    for i, name in enumerate(SCHEMES):
        x = PAD + i * (COLW + GAP)
        sh.paste(frames[(name, "watch", "dark")], (x, y3))
        d.rectangle([x - 1, y3 - 1, x + 432, y3 + 514], outline=(170, 170, 170))
        if meta[(name, "watch", "dark")][0] > 252:
            fade_hint(sh, x, y3, 432, 514, THEME["dark"]["bg"])

    d.text((PAD, total_h - 30),
           "渲染遵循：系统字体（本机用 Noto Sans CJK 近似 MiSans）· 无 z-index · 无位图 · 返回/开关/棋盘缩略图均为矢量",
           font=f_sm, fill=(120, 120, 120))
    return sh


def report():
    for name in SCHEMES:
        for scr in SCREENS:
            cv, used = render(name, scr, "light")
            print(f"\n{name} / {scr}：内容 {used:.0f} / {cv.design_h} 设计px（{used/cv.design_h*100:.0f}%）")
            widest = sorted(cv.widths, key=lambda t: -t[2])[:3]
            print("  最宽三行:", "，".join(f"{w[0]} {w[2]}px@{w[1]}号" for w in widest))
            print("  行宽溢出:", cv.overflow if cv.overflow else "无")


if __name__ == "__main__":
    DOCS.mkdir(exist_ok=True)
    out = DOCS / "about-redesign-preview.png"
    img = sheet()
    img.save(out, optimize=True)
    print(f"写出 {out} {img.width}×{img.height}")
    if "--report" in sys.argv:
        report()
