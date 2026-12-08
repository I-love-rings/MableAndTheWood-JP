"""PixelMplus12 で中国語フォント（chinese*）の代わりになるビットマップフォントを作る。

  python build_font.py

入力: fonts/PixelMplus12-Regular.ttf、work/fonts_orig/*.json|png（csx/export_fonts.csx が書き出す元フォント）、
      translation/translation_ja.json と manual_ja.json（日本語で使う文字）
出力: work/fonts_ja/<フォント名>.png / .json

収録する文字は「元フォントの漢字以外の文字（欧文・キリル文字など、他言語用）」と「日本語訳で使う文字」。
PixelMplus12 に無い文字は元フォントの字形をそのまま写す。
"""
from __future__ import annotations

import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

from gmltext import CONCAT_JA, EXTRA_JA, GRAVE_HEADS, ROOT, TRANSLATION, WORK
from ttfcmap import codepoints

FONT_NAME = "PixelMplus12"
TTF = os.path.join(ROOT, "fonts", "PixelMplus12-Regular.ttf")
ORIG = os.path.join(WORK, "fonts_orig")
OUT = os.path.join(WORK, "fonts_ja")

# フォント名 → PixelMplus12 のピクセルサイズ（元: Source Han Serif SC 8/11/12/20pt）。
# ドットがにじまないよう 12px の整数倍だけを使う
FONTS = {
    "chineseFontSmall": 12,
    "chineseFontMenu": 12,
    "chineseMediumFont": 12,
    "chineseBigFont": 24,
}
PAD = 1


def is_han(c: int) -> bool:
    return 0x3400 <= c <= 0x9FFF or 0xF900 <= c <= 0xFAFF


def japanese_chars() -> set[int]:
    texts = list(EXTRA_JA.values()) + list(CONCAT_JA.values()) + [t for _, t in GRAVE_HEADS]
    p = os.path.join(TRANSLATION, "translation_ja.json")
    if os.path.exists(p):
        texts += [it["ja"] for it in json.load(open(p, encoding="utf-8"))]
    p = os.path.join(TRANSLATION, "manual_ja.json")
    if os.path.exists(p):
        texts += [v for k, v in json.load(open(p, encoding="utf-8-sig")).items() if not k.startswith("_")]
    chars = {ord(c) for t in texts for c in t if c not in "#\n"}
    # かな・全角記号は全部入れておく（訳を直したときにフォントを作り直さなくて済むように）
    chars |= set(range(0x3041, 0x3095)) | set(range(0x30A1, 0x30F7)) | {0x30FC, 0x3001, 0x3002, 0x300C, 0x300D,
                                                                     0x300E, 0x300F, 0xFF01, 0xFF1F, 0x2026, 0x2015,
                                                                     0xFF5E, 0xFF08, 0xFF09, 0x30FB}
    return chars


def pack(sizes: list[tuple[int, int]], width: int) -> tuple[list[tuple[int, int]], int]:
    """棚詰め。各要素の (x, y) と全体の高さを返す。"""
    pos, x, y, row_h = [], 0, 0, 0
    for w, h in sizes:
        if x + w + PAD > width:
            x, y, row_h = 0, y + row_h + PAD, 0
        pos.append((x, y))
        x += w + PAD
        row_h = max(row_h, h)
    return pos, y + row_h


def build_one(name: str, px: int, ja: set[int], have: set[int]) -> dict:
    meta = json.load(open(os.path.join(ORIG, name + ".json"), encoding="utf-8"))
    orig_img = Image.open(os.path.join(ORIG, name + ".png")).convert("RGBA")
    orig = {g[0]: g for g in meta["glyphs"]}
    chars = sorted({c for c in orig if not is_han(c)} | ja | {32})

    font = ImageFont.truetype(TTF, px)
    ascent, descent = font.getmetrics()
    # 一番上まで描かれる字に合わせて上の余白を詰める
    top = min((font.getbbox(chr(c), anchor="ls")[1] + ascent for c in chars
               if c in have and c != 32 and font.getbbox(chr(c), anchor="ls")[3] > font.getbbox(chr(c), anchor="ls")[1]),
              default=0)
    top = max(0, top)
    line_h = ascent + descent - top
    orig_base = orig[ord("A")][4] if ord("A") in orig else line_h  # 元フォントの基準線（'A' の下端）

    tiles = []  # (char, image, offset, shift)
    missing = []
    for c in chars:
        if c in have:
            ch = chr(c)
            adv = int(round(font.getlength(ch)))
            l, t, r, b = font.getbbox(ch, anchor="ls")
            if r <= l or b <= t:  # 空白など
                tiles.append((c, Image.new("RGBA", (1, line_h), (0, 0, 0, 0)), 0, adv))
                continue
            img = Image.new("L", (r - l + 2, line_h), 0)
            d = ImageDraw.Draw(img)
            d.fontmode = "1"
            d.text((-l, ascent - top), ch, font=font, fill=255, anchor="ls")
            bbox = img.getbbox()
            x0, x1 = (bbox[0], bbox[2]) if bbox else (0, 1)
            img = img.crop((x0, 0, x1, line_h))
            rgba = Image.new("RGBA", img.size, (255, 255, 255, 0))
            rgba.putalpha(img)
            tiles.append((c, rgba, l + x0, adv))
        elif c in orig:
            _, sx, sy, sw, sh, shift, off = orig[c]
            g = orig_img.crop((sx, sy, sx + sw, sy + sh))
            img = Image.new("RGBA", (max(1, sw), line_h), (0, 0, 0, 0))
            img.paste(g, (0, (ascent - top) - orig_base))
            tiles.append((c, img, off, shift))
        else:
            missing.append(chr(c))

    width = 2048 if px >= 24 else 1024
    pos, height = pack([t[1].size for t in tiles], width)
    h2 = 1
    while h2 < height:
        h2 *= 2
    atlas = Image.new("RGBA", (width, h2), (255, 255, 255, 0))
    glyphs = []
    for (c, img, off, shift), (x, y) in zip(tiles, pos):
        atlas.paste(img, (x, y))
        glyphs.append([c, x, y, img.size[0], img.size[1], shift, off])
    atlas.save(os.path.join(OUT, name + ".png"))
    with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8") as f:
        json.dump({"name": name, "font": FONT_NAME, "px": px, "line_height": line_h, "glyphs": glyphs}, f)
    return {"glyphs": len(glyphs), "size": (width, h2), "line_h": line_h, "missing": missing}


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    have = codepoints(TTF)
    ja = japanese_chars()
    lacking = sorted(chr(c) for c in ja if c not in have)
    for name, px in FONTS.items():
        info = build_one(name, px, ja, have)
        print(f"{name}: {px}px, {info['glyphs']} 文字, {info['size'][0]}x{info['size'][1]}, 行の高さ {info['line_h']}")
    if lacking:
        print("PixelMplus12 に無い日本語の文字（normalize_ja.tsv などで言い換えてください）: " + "".join(lacking))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
