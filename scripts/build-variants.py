#!/usr/bin/env python3
"""按 variants.json 从同一份 src/ 产出多个可并存的 RPK 变体。

逻辑源只有一份 `src/`：本脚本为每个变体在 `build/<key>/` 下做一份干净 staging，
覆盖变体素材、改写页面里的单行 VARIANT 配置与 manifest 关键字段，再尝试调用
aiot 工具链打包；工具链或证书缺失时只打印可读的 SKIP 说明，不会报错退出。

用法：

    python3 scripts/build-variants.py              # stage 全部变体并尝试打包
    python3 scripts/build-variants.py --stage-only # 只做 staging，不调用打包工具链

仅依赖 Python 3 标准库；打包阶段通过 subprocess 调用仓库里的 aiot / npx。
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VARIANTS_FILE = ROOT / "scripts" / "variants.json"
BUILD_ROOT = ROOT / "build"
DIST_ROOT = ROOT / "dist-variants"
UX_REL = Path("src/pages/index/index.ux")
MANIFEST_REL = Path("src/manifest.json")
COMMON_REL = Path("src/common")

# manifest 中允许按变体改写的字段；icon 等其余字段原样保留。
MANIFEST_FIELDS = ("package", "name", "versionName", "versionCode", "description")


def md5_of(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_variants() -> dict:
    return json.loads(VARIANTS_FILE.read_text(encoding="utf-8"))


def clean_staging(staging: Path) -> None:
    """从干净目录重建 staging，避免上一轮变体素材残留串到下一个变体。"""
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)


def stage_variant(meta: dict) -> dict:
    key = meta["key"]
    staging = BUILD_ROOT / key

    clean_staging(staging)

    # 1. 拷入源码与构建工具链需要的工程文件。
    shutil.copytree(ROOT / "src", staging / "src")
    for fname in ("package.json", "jsconfig.json"):
        shutil.copy2(ROOT / fname, staging / fname)

    # 2. 变体素材同名覆盖到 staging 的 src/common/。
    assets_src = ROOT / meta["assets"]
    common_dst = staging / COMMON_REL
    asset_entries = []
    for png in sorted(assets_src.glob("*.png")):
        shutil.copy2(png, common_dst / png.name)
        asset_entries.append(
            {
                "file": png.name,
                "source": meta["assets"],
                "md5": md5_of(common_dst / png.name),
                "size": (common_dst / png.name).stat().st_size,
            }
        )

    # 3. 改写 index.ux 里的单行 VARIANT 配置（保留前缀与原行尾分号风格）。
    ux_path = staging / UX_REL
    ux_text = ux_path.read_text(encoding="utf-8")
    variant_obj = {
        "key": meta["key"],
        "boardSize": meta["boardSize"],
        "saveDir": meta["saveDir"],
        "tileMax": meta["tileMax"],
    }
    variant_json = json.dumps(variant_obj, separators=(",", ":"), ensure_ascii=False)

    import re

    pattern = re.compile(
        r"^(?P<prefix>\s*const VARIANT\s*=\s*)(?P<body>.*?)(?P<semi>;?)\s*$",
        re.MULTILINE,
    )
    match = pattern.search(ux_text)
    if not match:
        raise SystemExit(f"[ERROR] {UX_REL} 中未找到 const VARIANT 配置行")
    ux_text = pattern.sub(
        lambda m: f"{m.group('prefix')}{variant_json}{m.group('semi')}",
        ux_text,
        count=1,
    )
    ux_path.write_text(ux_text, encoding="utf-8")

    # 4. 改写 manifest 关键字段，其余字段（含 icon）原样保留。
    manifest_path = staging / MANIFEST_REL
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for field in MANIFEST_FIELDS:
        manifest[field] = meta[field]
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # 5. 落构建元数据，便于核对。
    manifest_key_fields = {field: manifest[field] for field in MANIFEST_FIELDS}
    manifest_key_fields["icon"] = manifest.get("icon")
    meta_out = {
        "variant": meta,
        "variantConfig": variant_obj,
        "manifest": manifest_key_fields,
        "assets": asset_entries,
        "staging": str(staging.relative_to(ROOT)),
    }
    (staging / "build-meta.json").write_text(
        json.dumps(meta_out, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return meta_out


def detect_aiot(staging: Path):
    """返回 (cmd_list, how)；找不到可用工具链时返回 (None, reason)。"""
    root_aiot = ROOT / "node_modules" / ".bin" / "aiot"
    staging_aiot = staging / "node_modules" / ".bin" / "aiot"
    for candidate in (root_aiot, staging_aiot):
        if candidate.is_file():
            return [str(candidate)], str(candidate.relative_to(ROOT))
    on_path = shutil.which("aiot")
    if on_path:
        return [on_path], "PATH 中的 aiot"
    # npx 兜底：--no-install 避免联网拉包；不可用就明确跳过。
    probe = subprocess.run(
        ["npx", "--no-install", "aiot", "--version"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    if probe.returncode == 0:
        return ["npx", "aiot"], "npx aiot"
    return None, "未找到 aiot 打包工具链（node_modules/.bin/aiot / PATH / npx 均不可用）"


def build_command(aiot_cmd: list) -> list:
    """按 package.json 现有 build 脚本拼命令，把首个 aiot 替换为探测到的可执行体。"""
    pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    script = pkg["scripts"]["build"]  # aiot release --enable-jsc
    tokens = script.split()
    if tokens and tokens[0] == "aiot":
        tokens = aiot_cmd + tokens[1:]
    else:
        tokens = aiot_cmd + tokens
    return tokens


def package_variant(meta: dict, staged: dict) -> dict:
    staging = BUILD_ROOT / meta["key"]
    result = {"staging": str(staging.relative_to(ROOT)), "rpk": None, "skipped": None}

    aiot, reason = detect_aiot(staging)
    if aiot is None:
        result["skipped"] = (
            f"{reason}。本地补齐方式：在仓库根目录执行 `npm install` 安装 devDependencies "
            "里的 aiot-toolkit / @aiot-toolkit/jsc；release 签名还需 sign/private.pem 与 "
            "sign/certificate.pem（见 README「签名证书」）。否则 RPK 由 GitHub Actions CI 产出。"
        )
        return result

    # 复用根目录注入的 aiot.config.js（签名配置），拷贝进 staging 供 aiot 读取。
    root_config = ROOT / "aiot.config.js"
    if root_config.exists():
        shutil.copy2(root_config, staging / "aiot.config.js")

    cmd = build_command(aiot)
    proc = subprocess.run(cmd, cwd=staging, capture_output=True, text=True)
    if proc.returncode != 0:
        result["skipped"] = (
            f"打包命令失败（exit {proc.returncode}）：{' '.join(cmd)}。\n"
            f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
        )
        return result

    rpks = sorted((staging / "dist").glob("*.rpk")) if (staging / "dist").exists() else []
    if not rpks:
        result["skipped"] = f"打包命令已执行但 staging/dist 下没有 *.rpk：{' '.join(cmd)}"
        return result

    artifact_dir = ROOT / meta["artifacts"]
    artifact_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(meta["artifacts"]).name
    rpk_name = f"{stem}-v{meta['versionName']}.rpk"
    target = artifact_dir / rpk_name
    shutil.copy2(rpks[0], target)
    result["rpk"] = str(target.relative_to(ROOT))
    return result


def print_summary(staged_map: dict, pkg_results: list) -> None:
    print("\n========== 变体构建产物清单 ==========")
    for key, staged in staged_map.items():
        m = staged["manifest"]
        print(f"\n[{key}] staging: {staged['staging']}")
        print(
            "  manifest: package={package} name={name} versionName={versionName} "
            "versionCode={versionCode} icon={icon}".format(**m)
        )
        print(f"  description: {m['description']}")
        print(f"  VARIANT: {json.dumps(staged['variantConfig'], separators=(',', ':'), ensure_ascii=False)}")
        print(f"  素材（{len(staged['assets'])} 张）:")
        for a in staged["assets"]:
            print(f"    - {a['file']}  md5={a['md5']}  {a['size']}B  ({a['source']})")

    print("\n---------- 打包结果 ----------")
    for res in pkg_results:
        if res["rpk"]:
            print(f"[OK] {res['staging']} -> {res['rpk']}")
        else:
            print(f"[SKIP] {res['staging']}")
            print(f"       {res['skipped']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 2048N 多变体 RPK staging / 产物")
    parser.add_argument(
        "--stage-only",
        action="store_true",
        help="只做 staging，不调用 aiot 打包工具链",
    )
    args = parser.parse_args()

    variants = load_variants()
    staged_map: dict = {}
    for key, meta in variants.items():
        print(f"\n=== Stage 变体 [{key}] ===")
        staged_map[key] = stage_variant(meta)
        print(f"  staging 完成: {staged_map[key]['staging']}")

    pkg_results = []
    if args.stage_only:
        print("\n--stage-only：跳过打包步骤。")
        for meta in variants.values():
            pkg_results.append(
                {"staging": str(BUILD_ROOT / meta["key"]), "rpk": None,
                 "skipped": "stage-only 模式，未执行打包。"}
            )
    else:
        for meta in variants.values():
            print(f"\n=== 打包变体 [{meta['key']}] ===")
            pkg_results.append(package_variant(meta, staged_map[meta["key"]]))

    print_summary(staged_map, pkg_results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
