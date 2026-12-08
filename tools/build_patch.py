"""訳文とフォントから日本語版の data.win（work/data_ja.win）を作る。

  python build_patch.py            # work/data_ja.win を作る
  python build_patch.py --install  # 作ったものをゲームに入れる（開発用。元の data.win は data.win.orig に退避）
  python build_patch.py --uninstall

日本語は「中文」の枠（language 7）に入れる。日本語ブロックは英語ブロックの写しで、文字列だけを訳文に置き換える。
吹き出しの台詞は表示のときにゲームが折り返す（add_line_breaks を日本語用に 1 文字単位・禁則つきで書き換える）。
台詞の文字列に '#' を足すと行間が崩れる（行の高さを元の文字列の高さで決めている）ので、訳文には足さない。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

from gmltext import (ASSIGN, BLOCK_CODES, CONCAT_JA, DEFAULT_GAME_DIR, EXTRA_CODES, EXTRA_JA, GRAVE_CODE,
                     GRAVE_HEADS, JA_LANG, ROOT, TRANSLATION, UTMT, WORK, block_groups, find_blocks, gml_escape,
                     grave_lines, read_code)

BUILD = os.path.join(WORK, "build")
OUT_WIN = os.path.join(WORK, "data_ja.win")
CSX = os.path.join(ROOT, "tools", "csx", "apply_ja.csx")

# 中国語の文字列を直接差し替える（日本語ブロック以外）
DIRECT = {
    '"鼠标左键"': '"%s"' % EXTRA_JA["lmb"],
    '"中文"': '"%s"' % EXTRA_JA["language_name"],
    '"小时 "': '"%s"' % EXTRA_JA["hours"],
    '"分 "': '"%s"' % EXTRA_JA["minutes"],
    '"秒"': '"%s"' % EXTRA_JA["seconds"],
}

# 吹き出しの自動改行。元は language 7（中文）だと何もしない
LINE_BREAKS_OLD = """else
{
    scr_allText = scr_startString;
}"""
LINE_BREAKS_NEW = """else
{
    scr_allText = "";
    var _line = "";
    var _len = string_length(scr_startString);
    var _limit = scr_maxWidth - 12;
    var _noStart = "、。，．・：；？！ー…‥」』）〕］｝〉》ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ～!?,.)";
    var _breakAfter = "、。！？」』）…";
    for (var i = 1; i <= _len; i++)
    {
        var _ch = string_char_at(scr_startString, i);
        if (_ch == "#")
        {
            scr_allText += (_line + "#");
            _line = "";
            continue;
        }
        if (_line != "" && string_width(_line + _ch) > _limit && string_pos(_ch, _noStart) == 0)
        {
            var _cut = 0;
            var _n = string_length(_line);
            for (var k = _n - 1; k > (_n - 8) && k > 1; k--)
            {
                if (string_pos(string_char_at(_line, k), _breakAfter) > 0)
                {
                    _cut = k;
                    break;
                }
            }
            if (_cut == 0 && _n > 1 && string_pos(string_char_at(_line, _n), "「『（") > 0)
            {
                _cut = _n - 1;
            }
            if (_cut > 0)
            {
                scr_allText += (string_copy(_line, 1, _cut) + "#");
                _line = string_delete(_line, 1, _cut);
            }
            else
            {
                scr_allText += (_line + "#");
                _line = "";
            }
            if (_ch == " ")
            {
                continue;
            }
        }
        _line += _ch;
    }
    scr_allText += _line;
}"""
CODE_REPLACE = {"gml_Script_add_line_breaks": [(LINE_BREAKS_OLD, LINE_BREAKS_NEW)]}

RHS = re.compile(r"^(\s*)(.+?) = (.+);\s*$")


def load_translation() -> dict[str, str]:
    p = os.path.join(TRANSLATION, "translation_ja.json")
    if not os.path.exists(p):
        return {}
    return {it["id"]: it["ja"] for it in json.load(open(p, encoding="utf-8"))}


def grave_block(lines: list[str], tr: dict[str, str]) -> list[str]:
    """墓碑の日本語（language 7 のときだけ上書きする）。"""
    out = [f"if (global.language == {JA_LANG})", "{"]
    for _, idx, en in grave_lines(lines):
        head, _, tail = en.partition("#")
        for pat, tmpl in GRAVE_HEADS:
            m = pat.match(head)
            if m:
                head_ja = tmpl.format(m.group(1))
                break
        else:
            raise SystemExit("墓碑の型が不明: " + head)
        tail_ja = tr.get(f"grave#{idx}")
        if not tail_ja:
            raise SystemExit(f"墓碑 {idx} の訳がありません")
        out.append(f'    global.gravesText[{idx}] = "{gml_escape(head_ja + "#" + tail_ja)}";')
    out.append("}")
    return out


def build_block_code(name: str, tr: dict[str, str], stats: dict) -> str:
    lines = read_code(name)
    groups = block_groups(find_blocks(lines))
    edits = []
    for gi, group in enumerate(groups):
        if 0 not in group or JA_LANG not in group:
            continue
        new_block = []
        for n, line in enumerate(group[0].lines):
            m = ASSIGN.match(line)
            key = f"{name}#g{gi}#L{n}"
            if m and key in tr:
                line = f'{m.group(1)}{m.group(2)} = "{gml_escape(tr[key])}";'
                stats["ja"] += 1
            elif m:
                if m.group(3).strip():
                    stats["en"] += 1
            elif '"' in line:
                r = RHS.match(line)
                if r and r.group(2) in CONCAT_JA and "global.fireText" in r.group(3):
                    line = f"{r.group(1)}{r.group(2)} = {CONCAT_JA[r.group(2)]};"
                    stats["ja"] += 1
                elif re.search(r'"[^"]*[A-Za-z]{2}[^"]*"', line):
                    stats["en"] += 1
                    stats["unhandled"].append(f"{key}: {line.strip()}")
            new_block.append(line)
        edits.append((group[JA_LANG], new_block))
    for block, new_block in sorted(edits, key=lambda e: -e[0].start):
        lines[block.start + 2 : block.end] = new_block
    if name == GRAVE_CODE:
        graves = grave_lines(lines)
        last = max(n for n, _, _ in graves)
        lines[last + 1 : last + 1] = grave_block(lines, tr)
        stats["ja"] += len(graves)
    text = "\n".join(lines)
    for a, b in DIRECT.items():
        text = text.replace(a, b)
    return text


def build_extra_code(name: str) -> str:
    text = "\n".join(read_code(name))
    for a, b in DIRECT.items():
        text = text.replace(a, b)
    for a, b in CODE_REPLACE.get(name, []):
        if a not in text:
            raise SystemExit(f"{name}: 置き換え元が見つかりません")
        text = text.replace(a, b)
    return text


def build() -> None:
    tr = load_translation()
    shutil.rmtree(BUILD, ignore_errors=True)
    os.makedirs(os.path.join(BUILD, "code"))
    shutil.copytree(os.path.join(WORK, "fonts_ja"), os.path.join(BUILD, "fonts"))
    shutil.copytree(os.path.join(WORK, "images_ja"), os.path.join(BUILD, "sprites"))
    stats = {"ja": 0, "en": 0, "unhandled": []}
    for name in BLOCK_CODES:
        text = build_block_code(name, tr, stats)
        open(os.path.join(BUILD, "code", name + ".gml"), "w", encoding="utf-8").write(text)
    for name in EXTRA_CODES:
        open(os.path.join(BUILD, "code", name + ".gml"), "w", encoding="utf-8").write(build_extra_code(name))
    print(f"日本語ブロック: 訳あり {stats['ja']} 行 / 英語のまま {stats['en']} 行")
    for u in stats["unhandled"]:
        print("  未対応の行:", u)


def run_utmt(game_dir: str) -> None:
    env = dict(os.environ, MABLE_BUILD=BUILD)
    src = os.path.join(game_dir, "data.win.orig")
    if not os.path.exists(src):
        src = os.path.join(game_dir, "data.win")
    cmd = [UTMT, "load", src, "-s", CSX, "-o", OUT_WIN, "-f"]
    r = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout[-3000:])
    if r.returncode != 0 or not os.path.exists(OUT_WIN):
        print(r.stderr[-3000:], file=sys.stderr)
        raise SystemExit("UTMT の処理に失敗しました")


def install(game_dir: str) -> None:
    win = os.path.join(game_dir, "data.win")
    orig = os.path.join(game_dir, "data.win.orig")
    if not os.path.exists(orig):
        os.replace(win, orig)
    shutil.copyfile(OUT_WIN, win)
    print("インストールしました:", win)


def uninstall(game_dir: str) -> None:
    win = os.path.join(game_dir, "data.win")
    orig = os.path.join(game_dir, "data.win.orig")
    if os.path.exists(orig):
        os.replace(orig, win)
        print("元に戻しました")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default=DEFAULT_GAME_DIR)
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--no-build", action="store_true", help="work/data_ja.win を作り直さない")
    args = ap.parse_args()
    if args.uninstall:
        uninstall(args.game)
        return
    if not args.no_build:
        build()
        run_utmt(args.game)
    if args.install:
        install(args.game)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
