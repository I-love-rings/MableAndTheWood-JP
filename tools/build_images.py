"""文字の入った画像（スプライト）の日本語版を PixelMplus12 で描く。

  python build_images.py

入力: work/sprites_orig/<スプライト名>__<コマ>.png（extract_text.py が書き出す元画像）
出力: work/images_ja/<スプライト名>__<コマ>.png（apply_ja.csx がそのコマの画像と差し替える）

- ムービーのスキップ案内（4 種）の中国語のコマ（8 コマ目）→「[ボタン]長押しでスキップ」
- 操作説明のキーボード図・パッド図の中国語版（spr_keyboardZH / spr_padZH）→ 英語版の図から英語の文字を消して日本語のラベルを描く
"""
from __future__ import annotations

import os
import shutil
import sys

from PIL import Image, ImageDraw, ImageFont

from gmltext import ROOT, SKIP_SPRITES, SPRITES_ORIG, WORK

OUT = os.path.join(WORK, "images_ja")
TTF = os.path.join(ROOT, "fonts", "PixelMplus12-Regular.ttf")
FONT = ImageFont.truetype(TTF, 12)
WHITE, BLACK = (255, 255, 255, 255), (0, 0, 0, 255)

SKIP_TEXT = "長押しでスキップ"
SKIP_ZH_FRAME = 7
ICON_BOX = (139, 12, 152, 29)  # 英語版のコマ（Hold [ボタン] to skip）のボタン部分

# 操作説明の図: (消す範囲 x0, y0, x1, y1（両端を含む）, ラベル, 揃え方, 揃える x, 中心の y)
# 揃え方: "r" = 右端を x に、"l" = 左端を x に、"c" = 中心を x に
KEYBOARD_LABELS = [
    ((86, 19, 128, 29), "攻撃", "r", 127, 24),
    ((184, 18, 229, 38), "変身", "l", 185, 28),
    ((9, 41, 35, 51), "移動", "r", 34, 46),
    ((8, 84, 57, 93), "地図", "r", 41, 89),
]
PAD1_LABELS = [
    ((31, 0, 78, 10), "地図", "c", 54, 6),
    ((4, 18, 43, 38), "静止", "r", 42, 28),
    ((9, 46, 35, 56), "移動", "r", 35, 51),
    ((203, 55, 237, 65), "攻撃", "l", 204, 60),
    ((196, 71, 234, 91), "変身", "l", 197, 81),
]
PAD0_LABELS = [
    ((9, 41, 35, 51), "移動", "r", 34, 46),
    ((203, 50, 237, 60), "攻撃", "l", 204, 55),
]


def load(name: str, frame: int) -> Image.Image:
    return Image.open(os.path.join(SPRITES_ORIG, f"{name}__{frame}.png")).convert("RGBA")


def save(img: Image.Image, name: str, frame: int) -> None:
    img.save(os.path.join(OUT, f"{name}__{frame}.png"))


def text_width(s: str) -> int:
    return int(round(FONT.getlength(s)))


def draw_text(img: Image.Image, x: int, cy: int, s: str) -> None:
    """白い字に右下 1px の黒い影（元の画像と同じ書き方）。cy は字の縦の中心。"""
    top = cy - 6
    mask = Image.new("L", img.size, 0)
    d = ImageDraw.Draw(mask)
    d.fontmode = "1"
    d.text((x, top), s, font=FONT, fill=255, anchor="lt")
    shadow = Image.new("RGBA", img.size, BLACK)
    white = Image.new("RGBA", img.size, WHITE)
    img.paste(shadow, (1, 1), mask)
    img.paste(white, (0, 0), mask)


def erase_text(img: Image.Image, box: tuple[int, int, int, int]) -> None:
    """範囲の中の白と黒（文字と影）だけを透明にする。点線（灰色）や図は残す。"""
    px = img.load()
    x0, y0, x1, y1 = box
    for y in range(max(0, y0), min(img.height, y1 + 1)):
        for x in range(max(0, x0), min(img.width, x1 + 1)):
            if px[x, y][3] and px[x, y][:3] in ((255, 255, 255), (0, 0, 0)):
                px[x, y] = (0, 0, 0, 0)


def labeled(base: Image.Image, labels) -> Image.Image:
    img = base.copy()
    for box, *_ in labels:
        erase_text(img, box)
    for _, s, align, ax, cy in labels:
        w = text_width(s)
        x = {"r": ax - w + 1, "l": ax, "c": ax - w // 2}[align]
        draw_text(img, x, cy, s)
    return img


def build_skip(name: str) -> None:
    en = load(name, 0)
    zh = load(name, SKIP_ZH_FRAME)
    icon = en.crop(ICON_BOX)
    img = Image.new("RGBA", zh.size, (0, 0, 0, 0))
    gap = 2
    total = icon.width + gap + text_width(SKIP_TEXT)
    x = (zh.width - total) // 2
    img.alpha_composite(icon, (x, ICON_BOX[1]))
    draw_text(img, x + icon.width + gap, 20, SKIP_TEXT)
    save(img, name, SKIP_ZH_FRAME)


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    for name in SKIP_SPRITES:
        build_skip(name)
    save(labeled(load("spr_keyboardBinds", 0), KEYBOARD_LABELS), "spr_keyboardZH", 0)
    save(labeled(load("xboxPad", 0), PAD0_LABELS), "spr_padZH", 0)
    save(labeled(load("xboxPad", 1), PAD1_LABELS), "spr_padZH", 1)
    print("画像:", ", ".join(sorted(os.listdir(OUT))))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
