#!/usr/bin/env python3
"""按最终上线的 CSS 数值渲染「关于」页终版（方案 B 分区列表），双屏 + 亮/暗四联。

数值全部照抄 `src/pages/index/index.ux` 的 `.about-*` / `.sw-*` 规则，屏幕换算与
`manifest.json` 的 designWidth=212 一致：手表 432×514（DPR≈2.038，可视设计高 252），
胶囊屏 212×520（DPR 1.0）。用于发版前人工核对，不参与构建。

    python3 scripts/about-page-final.py            # 出 docs/about-page-final.png
    python3 scripts/about-page-final.py --report   # 打印内容高度与溢出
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
    "watch": {"device": (432, 514), "design_h": 252, "tight": True},
    "capsule": {"device": (212, 520), "design_h": 520, "tight": False},
}

THEME = {
    "light": {
        "bg": "#EFE5DA", "fg": "#59503f",
        "dim": (89, 80, 63, 184), "rule": (89, 80, 63, 41),
        "sw_on": "#ff865d", "sw_off": (89, 80, 63, 64), "knob": "#ffffff",
        "back": (89, 80, 63, 210),
    },
    "dark": {
        "bg": "#111111", "fg": "#EFE5DA",
        "dim": (239, 229, 218, 158), "rule": (239, 229, 218, 41),
        "sw_on": "#ebc22c", "sw_off": (239, 229, 218, 61), "knob": "#ffffff",
        "back": (255, 255, 255, 200),
    },
}

VER = json.loads((ROOT / "src" / "manifest.json").read_text(encoding="utf-8"))["versionName"]


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def build(screen, theme):
    scr = SCREENS[screen]
    dpr = scr["device"][0] / 212
    W, H = scr["device"]
    th = THEME[theme]
    img = Image.new("RGB", (W, H), rgb(th["bg"]))
    d = ImageDraw.Draw(img, "RGBA")
    pad_x = 16 if scr["tight"] else 22
    content_w = 212 - pad_x * 2
    y = 20.0
    marks = []

    def text(s, size, color, bold=True, x=pad_x, line=None, align_right=False):
        nonlocal y
        px = max(1, int(round(size * dpr)))
        f = ImageFont.truetype(CJK_B if bold else CJK_R, px)
        tw = d.textlength(s, f) / dpr
        xd = 212 - pad_x - tw if align_right else x
        d.text((xd * dpr, y * dpr), s, font=f, fill=color)
        line = line or size * 1.33
        y += line

    def rule():
        nonlocal y
        d.rectangle([pad_x * dpr, y * dpr, (212 - pad_x) * dpr, (y + 1) * dpr], fill=th["rule"])
        y += 1

    def switch(on):
        w, h, knob = 30, 18, 12
        x0 = 212 - pad_x - w
        d.rounded_rectangle([x0 * dpr, y * dpr, (x0 + w) * dpr, (y + h) * dpr],
                            radius=h / 2 * dpr, fill=rgb(th["sw_on"]) if on else th["sw_off"])
        kx = x0 + (w - h / 2) if on else x0 + h / 2
        cy = y + h / 2
        d.ellipse([(kx - knob / 2) * dpr, (cy - knob / 2) * dpr,
                   (kx + knob / 2) * dpr, (cy + knob / 2) * dpr], fill=rgb(th["knob"]))

    # 返回 chevron（页面外层的 back 按钮，位置不变）
    s = 9
    for (xa, ya, xb, yb) in ((8 + s, 6, 8, 10.5), (8, 10.5, 8 + s, 15)):
        d.line([xa * dpr, ya * dpr, xb * dpr, yb * dpr], fill=th["back"], width=max(1, int(1.6 * dpr)))

    # 标题区
    head_top = y
    text("关于", 18, th["fg"], line=24)
    y = head_top
    text(f"v{VER}", 11, th["dim"], bold=False, line=16, align_right=True)
    y = head_top + 24
    y += 8
    rule()

    def section(title):
        nonlocal y
        y += 14
        text(title, 13.5, th["dim"], line=18)

    def body(s, dim=False):
        nonlocal y
        y += 3 if not dim else 2
        text(s, 12 if not dim else 11, th["dim"] if dim else th["fg"], bold=not dim,
             line=17 if not dim else 16)

    section("玩法")
    body("25 格 · 滑动合并同数")
    body("凑出 2048 即胜，可撤销一步")

    section("设置")
    for label, on in (("黑暗模式", theme == "dark"), ("动画效果", True), ("累加计分", True)):
        y += 2
        row_top = y
        text(label, 12, th["fg"], line=17)
        y = row_top
        switch(on)
        y = row_top + 28
        marks.append((label, on))

    section("关于")
    body("作者 CJackHwang")
    body("github.com/xiaoxun007/2048N", dim=True)

    section("致谢")
    body("鸣谢 WaiJade / 乐色桶 / 无源流沙", dim=True)
    body("上游 B2048 / 环10 移植", dim=True)

    y += 24
    return img, y


def sheet():
    frames, metas = {}, {}
    for scr in SCREENS:
        for th in THEME:
            img, used = build(scr, th)
            frames[(scr, th)] = img
            metas[(scr, th)] = used

    PAD, GAP = 26, 20
    W1, H1 = 432, 514
    W2, H2 = 212, 520
    total_w = PAD * 2 + W1 + GAP + W2
    y0 = 128
    y_dark = y0 + H2 + 74
    total_h = y_dark + 30 + H2 + 48
    sh = Image.new("RGB", (total_w, total_h), (250, 249, 247))
    d = ImageDraw.Draw(sh)
    f_t = ImageFont.truetype(CJK_B, 22)
    f_c = ImageFont.truetype(CJK_B, 15)
    f_s = ImageFont.truetype(CJK_R, 13)

    d.text((PAD, 10), "「关于」页终版（方案 B 分区列表）· 按上线 CSS 数值渲染", font=f_t, fill=(25, 25, 25))
    d.text((PAD, 42), f"版本号读自 manifest.json：v{VER}（页面读 APP_VERSION 常量，test 守护三处一致）",
           font=f_s, fill=(110, 110, 110))
    d.text((PAD, 62), "字号 标题18 / 段标题13.5 / 正文12 / 辅助11；行高 24 / 18 / 17 / 16；边距 16（手表）· 22（胶囊）",
           font=f_s, fill=(110, 110, 110))
    d.text((PAD, 80), "配色 亮 #EFE5DA + #59503f（6.39:1）· 暗 #111111 + #EFE5DA（15.2:1）；开关 on 亮 #ff865d / 暗 #ebc22c",
           font=f_s, fill=(110, 110, 110))

    # 上排：亮色
    x1 = PAD
    sh.paste(frames[("watch", "light")], (x1, y0))
    d.rectangle([x1 - 1, y0 - 1, x1 + W1, y0 + H1], outline=(205, 203, 199))
    d.text((x1, y0 - 24), "红米手表6 432×514 · 亮色", font=f_c, fill=(45, 45, 45))
    used = metas[("watch", "light")]
    d.text((x1, y0 + H1 + 6), f"内容 {used:.0f}/252 设计px（{used/252*100:.0f}%）→ 首屏到「累加计分」，其余靠 <scroll>",
           font=f_s, fill=(85, 85, 85))
    d.text((x1, y0 + H1 + 24), "物理字号：标题 37 / 正文 24 / 辅助 22 px；开关热区整行 180×28（≈57 px 高）",
           font=f_s, fill=(120, 120, 120))

    x2 = PAD + W1 + GAP
    sh.paste(frames[("capsule", "light")], (x2, y0))
    d.rectangle([x2 - 1, y0 - 1, x2 + W2, y0 + H2], outline=(205, 203, 199))
    d.text((x2, y0 - 24), "胶囊屏 212×520 · 亮色 1:1", font=f_c, fill=(45, 45, 45))
    used2 = metas[("capsule", "light")]
    d.text((x2, y0 + H2 + 6), f"内容 {used2:.0f}/520 px（{used2/520*100:.0f}%）· 单屏可容纳",
           font=f_s, fill=(85, 85, 85))
    d.text((x2, y0 + H2 + 24), "同一份内容，长屏靠留白撑住", font=f_s, fill=(120, 120, 120))

    # 下排：暗色
    d.text((PAD, y_dark - 22), "暗色主题（同一套排版与字号）：底 #111111 / 正文 #EFE5DA / 次要 62% / 分隔线 16%",
           font=f_s, fill=(90, 90, 90))
    x3 = PAD
    sh.paste(frames[("watch", "dark")], (x3, y_dark))
    d.rectangle([x3 - 1, y_dark - 1, x3 + W1, y_dark + H1], outline=(170, 170, 170))
    x4 = PAD + W1 + GAP
    sh.paste(frames[("capsule", "dark")], (x4, y_dark))
    d.rectangle([x4 - 1, y_dark - 1, x4 + W2, y_dark + H2], outline=(170, 170, 170))

    d.text((PAD, total_h - 26), "全部矢量：无位图、无 z-index、纵向 flex；开关逻辑沿用 changeMode / changeAni / changeScoreMode",
           font=f_s, fill=(120, 120, 120))
    return sh


if __name__ == "__main__":
    out = DOCS / "about-page-final.png"
    img = sheet()
    img.save(out, optimize=True)
    print(f"写出 {out} {img.width}×{img.height}")
    if "--report" in sys.argv:
        for scr in SCREENS:
            for th in THEME:
                _, used = build(scr, th)
                print(f"{scr}/{th}: 内容 {used:.0f} / {SCREENS[scr]['design_h']} 设计px"
                      f"（{used/SCREENS[scr]['design_h']*100:.0f}%）")
