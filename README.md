# Mable & The Wood 日本語化パッチ（非公式）

PC 版「Mable & The Wood」（Amazon Games 版）を日本語で表示する非公式パッチと、その翻訳・ビルド用のツールです。
ゲーム内の言語選択にある「中文」の枠を「日本語」に置き換えます。

- ダウンロード: [Releases](../../releases/latest) の `MableAndTheWood_JP_Patch_v*.zip`
- 利用者向けの説明: [docs/README_dist.txt](docs/README_dist.txt)（配布 zip の README.txt）

## 使い方（要約）

1. zip を好きな場所にすべて展開する
2. ゲームを終了した状態で `MableJP_Patch.exe` を実行し、「1」を入力して Enter（ゲームフォルダは自動で探す）
3. ゲームの Options → Language options で「日本語」を選ぶ

元に戻すときは `アンインストール.bat`（または `MableJP_Patch.exe` で「2」）。

このリポジトリにはゲームのデータや英語の原文は含めていません。訳文は行の id ごとの日本語だけで、
配布するパッチも元の `data.win` との差分（`patch_data/mable_ja.delta`）です。

## しくみ

| 項目 | 内容 |
|---|---|
| ゲームのデータ | GameMaker Studio 2.2.2（バイトコード 17）の `data.win`。読み書きには UndertaleModTool CLI 0.9.2.0 を使う |
| 文章 | `obj_dialogueArray` の Create イベントに、言語ごと（`global.language` 0〜7）の文字列がまとまっている。7 が中国語 |
| 日本語 | 英語のブロック（language 0）を写し、文字列を訳文に置き換えたものを中国語のブロック（language 7）の代わりに入れる |
| フォント | 中国語用の `chineseFontSmall` / `chineseFontMenu` / `chineseMediumFont` / `chineseBigFont`（全言語で共用）を PixelMplus12 で作り直す（12px と 24px。元フォントにあって PixelMplus12 に無い œ – — „ ć は元の字形を使う） |
| 吹き出し | 元の `add_line_breaks` は中国語（language 7）だと折り返さないので、日本語用に 1 文字単位・禁則つきで折り返す処理に書き換える。台詞の文字列に `#` を足すと行間が 2 行分になる（行の高さを元の文字列の高さで決めている）ため足さない |
| ボタン名をはさむ文 | `"Press " + global.fireText + " ..."` のような連結文は `gmltext.CONCAT_JA` で式ごと日本語に置き換える |
| 墓碑 | `global.gravesText`（全言語で英語）の後に language 7 用の日本語を足す。前半は型（Here lies 〜 など）で訳し人名は英語のまま、後半は訳文（`grave#N`） |
| 画像 | スキップ表示（`spr_skipCutscene*` などのコマ 7）と操作説明の中国語版の図（`spr_keyboardZH` / `spr_padZH`）を英語版から日本語で描き直して差し替える |
| 配布 | 元の `data.win` と日本語版の差分（`patch_data/mable_ja.delta`）とインストーラ。ゲームのデータや英語原文は含めない |

## フォルダ構成

```
tools/
  gmltext.py          共通処理（言語ブロックの読み書き・対象コード一覧）
  extract_text.py     data.win → work/code/*.gml と work/en_strings.json（英語原文。公開しない）
  ollama_translate.py Ollama（PLaMo 2 Translate）で翻訳 → translation/translation_ja.json
  build_font.py       PixelMplus12 でフォント画像を作る → work/fonts_ja/
  build_images.py     スキップ表示・操作説明の図を日本語で描き直す → work/images_ja/
  build_patch.py      GML の書き換え＋UTMT でビルド → work/data_ja.win（--install / --uninstall は開発用）
  make_delta.py       元の data.win との差分を作る
  make_release.py     配布 zip を作る
  ttfcmap.py          TTF の収録文字を読む
  csx/apply_ja.csx    UTMT 用: コード・フォント・画像の差し替え
  csx/export_fonts.csx UTMT 用: 元フォントの書き出し
  csx/export_sprites.csx UTMT 用: 元画像のコマの書き出し
installer/Installer.cs   配布用インストーラ（.NET Framework 4 の csc でビルド）
patch_data/mable_ja.delta 元の data.win との差分（make_release.py が作り直す。Actions ではこれを使う）
.github/workflows/release.yml  v* タグで配布 zip を作って Releases に載せる
translation/      訳文・用語集・手動訳・正規化ルール
fonts/            PixelMplus12-Regular.ttf と M+ FONT LICENSE
docs/             配布用 README・リリースノート
```

## ビルド手順

UndertaleModTool の CLI（`UTMT_CLI_v0.9.2.0-Windows.zip`）を `tools/UTMT_CLI/` に展開しておきます。

```powershell
cd tools
python extract_text.py                 # 英語原文の抽出（日本語化済みなら data.win.orig から読む）
python ollama_translate.py             # 機械翻訳（--limit 20 でお試し、--normalize-only で後処理だけ）
python build_font.py                   # フォント画像
python build_images.py                 # 日本語の画像
python build_patch.py --install        # ビルドして自分のゲームに入れる（--uninstall で解除）
python make_release.py --version 1.0.0 # 差分を作り直して配布 zip（patch_data/ の差分も更新される）
```

- 表記揺れ対策: `glossary_ja.tsv`（用語を保護トークンにしてから訳し、確定訳を入れる）、`manual_ja.json`（行の id → 手動訳。最優先）、`normalize_ja.tsv`（正規表現の後処理）、`consistency_report.txt`（揺れ候補・用語不一致・未訳）。
- 会話はコード上で連続する行をまとめて訳し、行数と長さの比が合わなければ 1 行ずつ訳し直す。

## ライセンス

- プログラムと訳文: MIT License（[LICENSE](LICENSE)）
- フォント: [PixelMplus](https://github.com/itouhiro/PixelMplus)（itouhiro 氏）、M+ FONT LICENSE（[fonts/LICENSE_E_mplus.txt](fonts/LICENSE_E_mplus.txt)）
