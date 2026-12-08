"""data.win から必要なコードを逆コンパイルし、英語の原文を work/en_strings.json に書き出す。

  python extract_text.py [--game "D:\\Amazon Games\\Library\\Mable and the Wood"]

work/ の中身（逆コンパイルしたコード・英語原文）は配布しない。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

from gmltext import (ALL_CODES, BLOCK_CODES, CODE_DIR, DEFAULT_GAME_DIR, GRAVE_CODE, JA_LANG, ROOT, SPRITES,
                     SPRITES_ORIG, UTMT, WORK, block_groups, block_strings, find_blocks, grave_lines, read_code)


def dump_code(data_win: str) -> None:
    tmp = os.path.join(WORK, "_dump")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(CODE_DIR, exist_ok=True)
    cmd = [UTMT, "dump", data_win, "-o", tmp]
    for name in ALL_CODES:
        cmd += ["-c", name]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
    for name in ALL_CODES:
        shutil.copy(os.path.join(tmp, "CodeEntries", name + ".gml"), os.path.join(CODE_DIR, name + ".gml"))
    shutil.rmtree(tmp, ignore_errors=True)


def dump_sprites(data_win: str) -> None:
    """日本語で描き直す画像の元のコマを work/sprites_orig に書き出す。"""
    shutil.rmtree(SPRITES_ORIG, ignore_errors=True)
    env = dict(os.environ, MABLE_OUT=SPRITES_ORIG, MABLE_SPRITES=",".join(SPRITES))
    csx = os.path.join(ROOT, "tools", "csx", "export_sprites.csx")
    subprocess.run([UTMT, "load", data_win, "-s", csx], check=True, stdin=subprocess.DEVNULL, env=env)


KEEP ={"Mable & The Wood", "Nintendo Switch", "Playstation", "XBOX"}
FORCE = {"Controls"}


def needs_translation(en: str, zh_values: set[str]) -> bool:
    if not en.strip():
        return False
    if en in KEEP:
        return False
    if en in zh_values and " " not in en.strip() and en not in FORCE:
        return False  # 中国語版でも英語のまま＝識別子やキー名（文になっているものは訳す）
    if re.fullmatch(r"[A-Za-z0-9_]+", en) and ("_" in en or re.search(r"[a-z][A-Z]", en)):
        return False  # obj_oldLady / cutsceneSign01 などの識別子
    if not re.search(r"[A-Za-z]", en):
        return False  # 数字や記号だけ
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default=DEFAULT_GAME_DIR)
    ap.add_argument("--no-dump", action="store_true", help="work/code を作り直さない")
    args = ap.parse_args()
    if not args.no_dump:
        orig = os.path.join(args.game, "data.win.orig")  # 日本語化済みなら元のファイルから読む
        src = orig if os.path.exists(orig) else os.path.join(args.game, "data.win")
        dump_code(src)
        dump_sprites(src)

    entries = []
    for code in BLOCK_CODES:
        groups = block_groups(find_blocks(read_code(code)))
        for gi, group in enumerate(groups):
            if 0 not in group or JA_LANG not in group:
                continue
            zh_values = {s for _, _, s in block_strings(group[JA_LANG])}
            for n, lvalue, en in block_strings(group[0]):
                entries.append({
                    "id": f"{code}#g{gi}#L{n}",
                    "lvalue": lvalue,
                    "en": en,
                    "translate": needs_translation(en, zh_values),
                })
    # 墓碑の文は後半（人名を含まない一文）だけを訳す。前半は build_patch.py が型で訳す
    for n, idx, en in grave_lines(read_code(GRAVE_CODE)):
        tail = en.split("#", 1)[1] if "#" in en else ""
        if tail:
            entries.append({"id": f"grave#{idx}", "lvalue": f"global.gravesText[{idx}]", "en": tail, "translate": True})
    os.makedirs(WORK, exist_ok=True)
    out = os.path.join(WORK, "en_strings.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=1)
    tr = [e for e in entries if e["translate"]]
    uniq = {e["en"] for e in tr}
    print(f"{len(entries)} 件（翻訳対象 {len(tr)} 件、重複を除くと {len(uniq)} 件）→ {out}")
    skipped = sorted({e["en"] for e in entries if not e["translate"] and re.search('[A-Za-z]', e['en'])})
    with open(os.path.join(WORK, "untranslated_keep.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(skipped))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
