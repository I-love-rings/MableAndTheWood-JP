"""Mable & The Wood の逆コンパイル済み GML から言語ブロックを読み書きする共通処理。

GML は UndertaleModTool CLI で書き出したもの（work/code/*.gml）。
`if (global.language == N)` で始まるトップレベルのブロックを言語ブロックとみなす。
日本語は「中文」の枠（language 7）に入れる。日本語ブロックは英語ブロック（language 0）を
そのまま写し、文字列だけを訳文に置き換えて作る。
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "work")
CODE_DIR = os.path.join(WORK, "code")
TRANSLATION = os.path.join(ROOT, "translation")
DEFAULT_GAME_DIR = r"D:\Amazon Games\Library\Mable and the Wood"
UTMT = os.path.join(ROOT, "tools", "UTMT_CLI", "UndertaleModCli.exe")

JA_LANG = 7

# 言語ブロックを持つコード（英語ブロックを写して日本語ブロックを作る）
BLOCK_CODES = [
    "gml_Object_obj_dialogueArray_Create_0",
    "gml_RoomCC_levelTest01_8_Create",
]
# 個別に置き換えるコード（中国語の文字列を直接差し替える）
EXTRA_CODES = [
    "gml_Object_obj_cutscene01_Create_0",
    "gml_Object_obj_keybinds_Create_0",
    "gml_Object_obj_languageOptions_Draw_0",
    "gml_Object_obj_saveGameSelect_Create_0",
    "gml_Object_obj_pause_Draw_64",
    "gml_Object_obj_controlOptions_Draw_0",
    "gml_Script_add_line_breaks",  # 吹き出しの自動改行（日本語は 1 文字ずつ折り返す）
]
ALL_CODES = BLOCK_CODES + EXTRA_CODES

# 言語ブロック以外で差し替える日本語（build_patch.py で使う。フォントの収録文字にも入れる）
EXTRA_JA = {
    "lmb": "左クリック",
    "language_name": "日本語",
    "hours": "時間 ",
    "minutes": "分 ",
    "seconds": "秒",
}

BLOCK_START =re.compile(r"^if \(global\.language == (\d+)\)\s*$")
STRING_LIT = re.compile(r'"((?:[^"\\]|\\.)*)"')
ASSIGN = re.compile(r'^(\s*)(.+?) = "((?:[^"\\]|\\.)*)";\s*$')


def gml_unescape(s: str) -> str:
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(n, "\\" + n))
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def gml_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


@dataclass
class Block:
    lang: int
    start: int  # 行番号（0 始まり、if の行）
    end: int  # 閉じ括弧の行（含む）
    lines: list[str] = field(default_factory=list)


def read_code(name: str) -> list[str]:
    with open(os.path.join(CODE_DIR, name + ".gml"), encoding="utf-8") as f:
        return f.read().split("\n")


def find_blocks(lines: list[str]) -> list[Block]:
    """トップレベル（インデントなし）の言語ブロックを順に返す。"""
    blocks = []
    i = 0
    while i < len(lines):
        m = BLOCK_START.match(lines[i])
        if m and i + 1 < len(lines) and lines[i + 1] == "{":
            j = i + 2
            while j < len(lines) and lines[j] != "}":
                j += 1
            blocks.append(Block(int(m.group(1)), i, j, lines[i + 2 : j]))
            i = j + 1
            continue
        i += 1
    return blocks


def block_groups(blocks: list[Block]) -> list[dict[int, Block]]:
    """language 0 から始まる言語ブロックの並びを 1 グループにまとめる。"""
    groups: list[dict[int, Block]] = []
    for b in blocks:
        if b.lang == 0 or not groups:
            groups.append({})
        groups[-1][b.lang] = b
    return groups


def block_strings(block: Block) -> list[tuple[int, str, str]]:
    """(ブロック内の行番号, 左辺, 文字列) の一覧。"""
    out = []
    for n, line in enumerate(block.lines):
        m = ASSIGN.match(line)
        if m:
            out.append((n, m.group(2), gml_unescape(m.group(3))))
    return out


# ---- 画像（スプライト）: 中国語のコマ・中国語版の図を日本語で描き直す（build_images.py）
SKIP_SPRITES = ["spr_skipCutsceneKeys", "spr_skipCutscenePad", "spr_ps4HoldToSkip", "spr_switchHoldToSkip"]
SPRITES = SKIP_SPRITES + ["spr_keyboardBinds", "xboxPad", "spr_keyboardZH", "spr_padZH"]
SPRITES_ORIG = os.path.join(WORK, "sprites_orig")

# ---- 文字列をつないだ行（ボタン名をはさむ文）は語順が変わるので行ごと手で訳す
#      英語ブロックの左辺 → 日本語ブロックの右辺（GML の式）。英語原文は載せない
CONCAT_JA = {
    "global.signText[1]": 'global.fireText + "で剣を手放して飛ぶ。"',
    "global.signText[3]": '"もう一度" + global.fireText + "で剣を呼び戻す。"',
    "global.signText[9]": '"線が赤くなったら" + global.fireText + "で#剣を引き戻して敵を貫く。"',
    "global.signText[35]": 'global.fireText + "でフォームを変える。"',
    "global.signText[37]": 'global.fireText + "を押す"',
}

# ---- 墓碑の文（global.gravesText。元は全言語で英語）。日本語のときだけ訳を入れる
GRAVE_CODE = "gml_Object_obj_dialogueArray_Create_0"
GRAVE_RE = re.compile(r'^global\.gravesText\[(\d+)\] = "((?:[^"\\]|\\.)*)";$')
GRAVE_HEADS = [  # 前半（人名を含む）の型 → 日本語
    (re.compile(r"^Here lies (.+)\.$"), "{}、ここに眠る。"),
    (re.compile(r"^In memory of (.+)\.$"), "{}を偲んで。"),
    (re.compile(r"^Rest in peace (.+)\.$"), "{}よ、安らかに。"),
    (re.compile(r"^May we never forget (.+)\.$"), "{}を忘れない。"),
]


def grave_lines(lines: list[str]) -> list[tuple[int, int, str]]:
    """(行番号, 添字, 英文) の一覧。"""
    out = []
    for n, line in enumerate(lines):
        m = GRAVE_RE.match(line)
        if m:
            out.append((n, int(m.group(1)), gml_unescape(m.group(2))))
    return out
