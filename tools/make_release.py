#!/usr/bin/env python3
"""配布用パッチを作る。

  python make_release.py [--version 1.0.0]

差分（patch_data/mable_ja.delta）はリポジトリに入れておく。
  - work/data_ja.win とゲームの data.win があれば差分を作り直して patch_data/ に保存する（手元でのビルド）
  - 無ければ patch_data/ の差分をそのまま使う（GitHub Actions。ゲームのデータが無いため）
出力: 配布用/MableAndTheWood_JP_Patch_v<版>/ と 同名の .zip
  MableJP_Patch.exe            インストーラ（installer/Installer.cs を .NET Framework 4 の csc でビルド）
  アンインストール.bat
  patch_data/mable_ja.delta    元の data.win との差分（訳文・フォント・書き換えたコードなど。英語原文やゲームのデータは含まない）
  README.txt / LICENSE.txt / fonts/（PixelMplus のライセンス）
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import make_delta  # noqa: E402
from gmltext import DEFAULT_GAME_DIR, WORK  # noqa: E402

CSC = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
EXE = "MableJP_Patch.exe"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="1.0.0")
    ap.add_argument("--game", default=DEFAULT_GAME_DIR)
    ap.add_argument("--use-saved-delta", action="store_true", help="差分を作り直さず patch_data/ のものを使う")
    a = ap.parse_args()

    name = f"MableAndTheWood_JP_Patch_v{a.version}"
    out = os.path.join(ROOT, "配布用", name)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(os.path.join(out, "patch_data"))
    os.makedirs(os.path.join(out, "fonts"))

    delta = os.path.join(ROOT, "patch_data", "mable_ja.delta")
    new_win = os.path.join(WORK, "data_ja.win")
    orig = os.path.join(a.game, "data.win.orig")
    if not os.path.exists(orig):
        orig = os.path.join(a.game, "data.win")
    if os.path.exists(new_win) and os.path.exists(orig) and not a.use_saved_delta:
        orig_b = open(orig, "rb").read()
        new_b = open(new_win, "rb").read()
        ops = make_delta.make_delta(orig_b, new_b)
        blob = make_delta.encode(orig_b, new_b, ops)
        if make_delta.apply(orig_b, blob) != new_b:
            sys.exit("差分の検証に失敗しました")
        os.makedirs(os.path.dirname(delta), exist_ok=True)
        open(delta, "wb").write(blob)
        print(f"差分を作り直しました: {len(blob):,} バイト")
    elif not os.path.exists(delta):
        sys.exit("patch_data/mable_ja.delta がありません")
    else:
        print("保存済みの差分を使います: " + delta)
    shutil.copy(delta, os.path.join(out, "patch_data", "mable_ja.delta"))

    exe = os.path.join(out, EXE)
    r = subprocess.run([CSC, "/nologo", "/codepage:65001", "/optimize+", "/target:exe", "/out:" + exe,
                        os.path.join(ROOT, "installer", "Installer.cs")], capture_output=True)
    if r.returncode != 0:
        sys.exit(r.stdout.decode("cp932", "replace") + r.stderr.decode("cp932", "replace"))

    with open(os.path.join(out, "アンインストール.bat"), "w", encoding="cp932", newline="\r\n") as f:
        f.write('@echo off\r\n"%~dp0' + EXE + '" /u\r\n')
    shutil.copy(os.path.join(ROOT, "docs", "README_dist.txt"), os.path.join(out, "README.txt"))
    shutil.copy(os.path.join(ROOT, "LICENSE"), os.path.join(out, "LICENSE.txt"))
    for fn in ("LICENSE_E_mplus.txt", "LICENSE_J_mplus.txt", "PixelMplus_README.md"):
        shutil.copy(os.path.join(ROOT, "fonts", fn), os.path.join(out, "fonts", fn))

    zp = out + ".zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for base, _, names in os.walk(out):
            for nm in names:
                full = os.path.join(base, nm)
                z.write(full, os.path.join(name, os.path.relpath(full, out)))
    print("作成しました: " + zp)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
