#!/usr/bin/env python3
"""重建按钮素材的 2× 版本（reset / undo / info，亮暗共 6 张）。

背景：红米手表 6（432×514，designWidth=212 → DPR≈2.04）上按钮 CSS 尺寸是
48×34 设计像素 → 约 98×69 设备像素，而 ``reset.png`` 等只有 86×60 —— 1× 素材
被当成 2× 用：低透明度的白色底板边缘 + 白色字被插值摊成 2~3 个设备像素的灰白
晕边，低亮度下整片按钮区就是「脏」的观感。胶囊屏 DPR=1，素材基本 1:1，所以只有
手表（和矩形屏，放大 1.3 倍）明显。

做法不是简单把 1× 拉大（拉伸不产生真实细节），而是把两层分开重建：

* 底板：从原图 alpha 反推「覆盖率图」，2× 放大后用 S 曲线把过渡带收窄回
  亚像素精度 —— 形状完全沿用原图（不重新拟合圆角、不改 alpha、不改颜色），
  只是把软边换成干净边。
* 字形：从原图 alpha 抽出字形遮罩，2× Lanczos 放大 + 轻度反锐化（低阈值、
  小半径，不撑胖字形），保持同一字形与颜色。

输出沿用 ``<name>_2x.png`` 命名（刻意不用 ``@2x``，避免与 Vela 的 DPI 变体
约定撞车），由模板里 ``isRect`` 分支显式引用；胶囊屏继续用 1× 原图。

    python3 scripts/button-assets-2x.py gen      # 生成 6 张 _2x.png
    python3 scripts/button-assets-2x.py verify   # 不写文件，校验几何与字形
"""

import argparse
from pathlib import Path

try:
    import numpy as np
    from PIL import Image, ImageFilter
except ImportError:  # pragma: no cover
    raise SystemExit("需要 Pillow + numpy：pip install pillow numpy")

ROOT = Path(__file__).resolve().parent.parent
LEGACY = ROOT / "docs" / "legacy-buttons"  # 历史按钮位图（已由矢量按钮取代，不进包体）

ASSETS = [
    ("reset.png", "reset_2x.png"),
    ("undo.png", "undo_2x.png"),
    ("info.png", "info_2x.png"),
    ("reset_b.png", "reset_b_2x.png"),
    ("undo_b.png", "undo_b_2x.png"),
    ("info_b.png", "info_b_2x.png"),
]

EDGE_STEEPEN = 1.7      # 覆盖率图 S 曲线斜率：1.0=不动，越大边越硬
GLYPH_SHARPEN = dict(radius=1.2, percent=35, threshold=6)


def load(name):
    return Image.open(LEGACY / name).convert("RGBA")


def analyse(im, dark):
    """把原图拆成「底板覆盖率图 + 字形 alpha + 板色/板 alpha」。

    字形不是靠阈值硬切：字是「不透明白字压在半透明底板上」，按 alpha 合成式
    ``a = ga + pa*(1-ga/255)`` 反解出字自身的 alpha，能保住 1px 的事字形抗锯齿边，
    避免字形被腐蚀后再放大变细。
    """
    rgba = np.array(im).astype(float)
    a, rgb = rgba[:, :, 3], rgba[:, :, :3]
    lum = rgb.mean(axis=2)
    # 先用粗判把「板面像素」挑出来量板 alpha/板色：亮色主题字不透明白（alpha 高），
    # 暗色主题板本身就很实，只能按亮度分（板 #202020，字纯白）。
    rough_glyph = lum > 150 if dark else a >= 130
    plate_mass = (a > 4) & ~rough_glyph
    plate_alpha = float(np.median(a[plate_mass])) if plate_mass.any() else 30.0
    plate_color = (
        tuple(int(v) for v in np.median(rgb[plate_mass], axis=0))
        if plate_mass.any()
        else (255, 255, 255)
    )
    glyph_alpha = np.clip((a - plate_alpha) / (1.0 - plate_alpha / 255.0), 0, 255)
    glyph_alpha[glyph_alpha < 12] = 0
    # 覆盖率：板面 alpha / 板面基准 alpha；边缘抗锯齿像素就是亚像素覆盖率
    cov = np.clip(a / plate_alpha, 0, 1)
    cov[glyph_alpha > 0] = 0.0
    return {
        "plate_alpha": plate_alpha,
        "plate_color": plate_color,
        "cov": cov,
        "glyph": glyph_alpha,
    }


def _upscale(arr, size, filt=Image.LANCZOS):
    return np.array(Image.fromarray(arr.astype(np.float32), mode="F").resize(size, filt))


def render_2x(im, info, dark):
    """生成 2× 素材。

    rebuild（亮色）：底板 alpha 摊平为实测常量 + 覆盖率 S 曲线收窄边缘
    （原图的板面 alpha 有 28~48 的调色板噪声，摊平后边缘干净、板面均匀）。
    resample（暗色）：底板本身接近实色且有局部明暗，直接 2× Lanczos 重采样，
    只对字形做轻度锐化，不重塑板面。
    """
    w, h = im.size
    size = (w * 2, h * 2)
    pa = info["plate_alpha"]

    glyph_img = Image.fromarray(info["glyph"].astype(np.uint8), mode="L").resize(
        size, Image.LANCZOS
    )
    glyph_img = glyph_img.filter(ImageFilter.UnsharpMask(**GLYPH_SHARPEN))
    glyph2 = np.array(glyph_img).astype(float)
    glyph_soft = glyph2 > 8

    if dark:
        a2 = np.array(im.getchannel("A").resize(size, Image.LANCZOS)).astype(float)
        alpha = a2
    else:
        cov2 = _upscale(info["cov"] * 255, size, Image.LANCZOS) / 255.0
        cov2 = np.clip((cov2 - 0.5) * EDGE_STEEPEN + 0.5, 0, 1)
        plate2 = cov2 * pa
        # 按 alpha 合成式还原（不透明白字压在半透明底板上）
        alpha = np.clip(glyph2 + plate2 * (1.0 - glyph2 / 255.0), 0, 255)

    # 只留两个色面（板色 / 白字）：RGB 熵≈0，2× 素材不会明显撑大包体
    color = np.zeros((size[1], size[0], 3), dtype=np.uint8)
    color[:, :] = info["plate_color"]
    color[glyph_soft] = (255, 255, 255)
    # alpha 量化到 16 档：板 alpha 是常量，字的斜坡 16 档在 2×→1× 显示时看不出台阶
    q = np.where(alpha < 4, 0, np.where(alpha >= 240, 255, (alpha // 17) * 17))
    rgba = np.dstack([color, q.astype(np.uint8)])
    return Image.fromarray(rgba, mode="RGBA")


def gen():
    for src, dst in ASSETS:
        im = load(src)
        dark = src.endswith("_b.png")
        info = analyse(im, dark)
        out = render_2x(im, info, dark)
        out.save(LEGACY / dst, optimize=True)
        print(
            f"{dst:<16} {im.width}×{im.height} -> {out.width}×{out.height}  "
            f"{'重采样' if dark else '重建'}  板 alpha {info['plate_alpha']:.0f}/255  "
            f"板色 {info['plate_color']}"
        )


def _odd_threshold(dark):
    return 200


def verify():
    fails = []
    for src, dst in ASSETS:
        src_im = load(src)
        dark = src.endswith("_b.png")
        info = analyse(src_im, dark)
        try:
            out = Image.open(LEGACY / dst).convert("RGBA")
        except FileNotFoundError:
            fails.append(f"{dst} 不存在，先跑 gen")
            continue
        if out.size != (src_im.width * 2, src_im.height * 2):
            fails.append(f"{dst} 尺寸 {out.size} != 2×源 {src_im.size}")
            continue

        sa = np.array(src_im.getchannel("A")).astype(int)
        ba = np.array(out.getchannel("A").resize(src_im.size, Image.LANCZOS)).astype(int)
        mean = float(np.abs(sa - ba).mean())
        # 亮色是「重绘底板」：板面 alpha 被摊平（原图 28~48 的噪声被去掉），
        # 允许较大平均差；暗色是纯重采样，容差更紧。
        tol_mean = 16 if not dark else 8
        if mean > tol_mean:
            fails.append(f"{dst} 缩回 1× 后 alpha 平均偏差 {mean:.1f} > {tol_mean}")

        # 字形：bbox 对齐（±4px @2×）+ 字形面积（±8%）
        sa2 = np.array(out.getchannel("A")).astype(int)
        gm = info["glyph"] > 200
        gap = 0.0
        if gm.any():
            ys, xs = np.nonzero(gm)
            exp_box = (xs.min() * 2, ys.min() * 2, xs.max() * 2 + 2, ys.max() * 2 + 2)
            # 只在源字形包围盒内找输出字形（暗色底板本身 alpha>200，不能全局搜）
            region = np.zeros_like(sa2, dtype=bool)
            region[exp_box[1] : exp_box[3], exp_box[0] : exp_box[2]] = True
            glyph_thr = max(200, int(info["plate_alpha"]) + 25)
            om = (sa2 > glyph_thr) & region
            if om.any():
                ys2, xs2 = np.nonzero(om)
                got_box = (xs2.min(), ys2.min(), xs2.max() + 1, ys2.max() + 1)
                if max(abs(a - b) for a, b in zip(exp_box, got_box)) > 4:
                    fails.append(f"{dst} 字形 bbox {got_box} 偏离 {exp_box}")
                # 面积基准用源图原始 alpha 在同一阈值下统计，避免两套阈值不可比
                exp_area = int((sa > glyph_thr).sum()) * 4
                if abs(om.sum() - exp_area) / exp_area > 0.08:
                    fails.append(f"{dst} 字形面积 {om.sum()} 偏离 2×源 {exp_area} 超 8%")
            gap = float(np.abs(sa[gm] - ba[gm]).mean())
            if gap > 12:
                fails.append(f"{dst} 字形区 alpha 偏差 {gap:.1f} > 12")

        # 板面几何：2× 空间同一 alpha 阈值下的面积（1× 缩回对比会因边缘变锐而失真）
        thr = info["plate_alpha"] / 2
        area_src = int((np.array(src_im.getchannel("A")) > thr).sum()) * 4
        area_out = int((sa2 > thr).sum())
        delta = abs(area_out - area_src) / area_src
        if delta > 0.06:
            fails.append(f"{dst} 板面面积偏离 {delta*100:.1f}% > 6%")

        print(
            f"{dst:<16} 2×{out.width}×{out.height}  缩回偏差 {mean:.1f}  "
            f"字形区偏差 {gap:.1f}  板面面积差 {delta*100:.1f}%"
        )
    if fails:
        print("\n校验失败：")
        for f in fails:
            print("  -", f)
        raise SystemExit(1)
    print("\n按钮 2× 素材校验通过")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["gen", "verify"])
    cmd = ap.parse_args().cmd
    gen() if cmd == "gen" else verify()


if __name__ == "__main__":
    main()
