#!/usr/bin/env python3
"""Mable & The Wood 日本語化 - Ollama 翻訳スクリプト（PLaMo 2 Translate 用）

work/en_strings.json（extract_text.py が作る英語原文）を Ollama の翻訳専用モデル
mitmul/plamo-2-translate:Q4_K_M で日本語に訳し、translation/translation_ja.json を作成・更新する。
translation_ja.json には英語原文を入れない（キー・原文ハッシュ・訳文のみ）。

- 会話のまとまり（コード上で連続する台詞）を複数行のまま訳し、行数が合えば行ごとに分ける。
  合わなければ 1 行ずつ訳し直す。
- glossary_ja.tsv の用語は保護トークンに置き換えてから訳し、訳語を入れる（表記揺れ対策）。
- manual_ja.json（行の id → 訳）は常に最優先。英文そのものをキーにしても動くが、公開リポジトリには英語原文を載せないため id で書く。
- normalize_ja.tsv（正規表現<TAB>置換）を全訳文にかける。
- '#'（ゲーム内の改行）は保護して残す。
- consistency_report.txt に表記揺れ候補・用語不一致・失敗・未訳を出す。

  python ollama_translate.py --limit 20     # お試し
  python ollama_translate.py                # 全件
  python ollama_translate.py --normalize-only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TR = os.path.join(ROOT, "translation")
DEFAULT_MODEL = "mitmul/plamo-2-translate:Q4_K_M"

TOKEN_STYLES = [("<%d>", re.compile(r"<(\d+)>")), ("{%d}", re.compile(r"\{(\d+)\}"))]
PROTECT_RE = re.compile(r"#")


def src_hash(en: str) -> str:
    return hashlib.sha1(en.encode("utf-8")).hexdigest()[:10]


# ---------------------------------------------------------------- 用語集・保護
def load_tsv(path):
    rows = []
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.rstrip("\r\n")
                if not line or line.startswith("#") or "\t" not in line:
                    continue
                a, b = line.split("\t", 1)
                if a.strip():
                    rows.append((a.strip(), b.strip()))
    return rows


def build_glossary(rows):
    g = dict(rows)
    if not g:
        return None, {}
    keys = sorted(g, key=len, reverse=True)
    rx = re.compile(r"(?<![A-Za-z0-9])(?:%s)(?![A-Za-z0-9])" % "|".join(re.escape(k) for k in keys))
    return rx, g


def mask(text, style, grx, gmap):
    fmt = TOKEN_STYLES[style][0]
    spans = [(m.start(), m.end(), None) for m in PROTECT_RE.finditer(text)]
    if grx is not None:
        for m in grx.finditer(text):
            if not any(m.start() < e and m.end() > s for s, e, _ in spans):
                spans.append((m.start(), m.end(), gmap[m.group(0)]))
    spans.sort()
    tokens, out, last = [], [], 0
    for s, e, repl in spans:
        out.append(text[last:s])
        out.append(fmt % len(tokens))
        tokens.append(text[s:e] if repl is None else repl)
        last = e
    out.append(text[last:])
    return "".join(out), tokens


def unmask(text, tokens, style):
    rx = TOKEN_STYLES[style][1]
    found = [int(x) for x in rx.findall(text)]
    if sorted(found) != list(range(len(tokens))):
        return None
    return rx.sub(lambda m: tokens[int(m.group(1))], text)


# ---------------------------------------------------------------- Ollama
def plamo(args, text):
    prompt = ("<|plamo:op|>dataset\ntranslation\n"
              "<|plamo:op|>input lang=English\n%s\n"
              "<|plamo:op|>output lang=Japanese\n" % text)
    body = {"model": args.model, "prompt": prompt, "raw": True, "stream": False,
            "options": {"temperature": 0, "repeat_penalty": 1, "seed": 0, "num_ctx": args.num_ctx,
                        "num_predict": 1024, "stop": ["<|plamo:op|>"]}}
    req = urllib.request.Request(args.host.rstrip("/") + "/api/generate",
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=args.timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    return data.get("response", "").strip("\n").strip()


def translate_text(args, en, grx, gmap):
    """1 行（または改行区切りの複数行）を訳す。失敗時は (None, 理由)。"""
    err = None
    for style in range(len(TOKEN_STYLES)):
        masked, tokens = mask(en, style, grx, gmap)
        if not re.search(r"[A-Za-z]{2,}", TOKEN_STYLES[style][1].sub("", masked)):
            return unmask(masked, tokens, style), None
        try:
            out = plamo(args, masked)
        except (urllib.error.URLError, OSError, ValueError) as ex:
            err = str(ex)
            print("  ! Ollama エラー: %s" % ex, file=sys.stderr)
            time.sleep(1)
            continue
        res = unmask(out, tokens, style) if out else None
        if res is not None:
            return res, None
        err = "トークン不一致"
    return None, err


# ---------------------------------------------------------------- 後処理
def normalize(s, rules):
    if not s:
        return s
    s = re.sub(r"[｡-ﾟ]+", lambda m: unicodedata.normalize("NFKC", m.group(0)), s)
    s = re.sub(r"[０-９Ａ-Ｚａ-ｚ]", lambda m: chr(ord(m.group(0)) - 0xFEE0), s)
    for pat, rep in rules:
        s = pat.sub(rep, s)
    return s


def finish_punct(en, ja):
    """文末の句読点をそろえる（手動訳にもかける）。
    - 「...」「…」は日本語の「……」にする
    - 英語が「.」で終わり、訳の文末に句読点が無ければ「。」を付ける
    """
    if not ja:
        return ja
    ja = re.sub(r"(?:\.{2,}|[…‥]+)", "……", ja)
    e = en.rstrip()
    if e.endswith(".") and not e.endswith("..") and not ja.endswith(("。", "！", "？", "……", "」", "』", "）", "#")):
        ja += "。"
    return ja


def load_rules(path):
    rules = []
    for pat, rep in load_tsv(path):
        try:
            rules.append((re.compile(pat), "" if rep == "<削除>" else rep))
        except re.error as ex:
            print("normalize_ja.tsv の正規表現エラー: %s (%s)" % (pat, ex), file=sys.stderr)
    return rules


KATA_RE = re.compile(r"[ァ-ヺー・]{3,}")


def kata_key(w):
    w = re.sub("[・ー]", "", w)
    for a, b in (("ヴァ", "バ"), ("ヴィ", "ビ"), ("ヴェ", "ベ"), ("ヴォ", "ボ"), ("ヴ", "ブ"),
                 ("ティ", "テ"), ("ディ", "デ"), ("ウィ", "ウイ"), ("ウェ", "ウエ"), ("ッ", "")):
        w = w.replace(a, b)
    return w


def report(data, grx, gmap, failed, path):
    lines, groups = [], {}
    for r in data:
        for w in KATA_RE.findall(r.get("ja") or ""):
            groups.setdefault(kata_key(w), {}).setdefault(w, []).append(r["id"])
    var = [v for v in groups.values() if len(v) > 1]
    lines.append("■ カタカナ語の表記揺れ候補（%d 組）※ normalize_ja.tsv で統一できます" % len(var))
    for v in var:
        lines.append("  " + " / ".join("%s(%d件)" % (w, len(k)) for w, k in v.items()))
    miss = []
    if grx is not None:
        for r in data:
            ja = r.get("ja") or ""
            if ja and not r.get("manual"):
                for m in grx.finditer(r["en"]):
                    if gmap[m.group(0)] not in ja:
                        miss.append("  %s : 「%s」→「%s」がない : %s" % (r["id"], m.group(0), gmap[m.group(0)], ja))
                        break
    lines += ["", "■ 用語集の訳語が使われていない訳文（%d 件）" % len(miss)] + miss
    lines += ["", "■ 翻訳に失敗した項目（%d 件）※ manual_ja.json に手動訳を書いてください" % len(failed)]
    lines += ["  %s : %s : %s" % (r["id"], e, r["en"]) for r, e in failed]
    untr = [r for r in data if r["translate"] and not r.get("ja")]
    lines += ["", "■ 未訳（%d 件）" % len(untr)] + ["  %s : %s" % (r["id"], r["en"]) for r in untr]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return len(var), len(miss), len(untr)


def save_translation(path, data):
    out = []
    for r in data:
        if r.get("ja"):
            it = {"id": r["id"], "src": src_hash(r["en"]), "ja": r["ja"]}
            if r.get("manual"):
                it["manual"] = True
            out.append(it)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def plausible(en: str, ja: str) -> bool:
    """複数行をまとめて訳したときに行がずれていないかの目安（長さの比）。"""
    if not ja:
        return False
    if len(en) <= 12:
        return len(ja) <= 16
    return 0.12 <= len(ja) / len(en) <= 1.5


def make_units(rows):
    """コード上で連続する翻訳対象の行を 1 つの会話のまとまりにする（最大 12 行）。"""
    units, cur, prev = [], [], None
    for r in rows:
        parts = r["id"].split("#")
        if len(parts) == 3:  # code#gN#LN
            key = (parts[0], parts[1], int(parts[2][1:]))
        else:  # grave#N（墓碑は 1 つずつ別のまとまりにする）
            key = (r["id"], "", 0)
        if cur and prev and (key[:2] != prev[:2] or key[2] != prev[2] + 1 or len(cur) >= 12):
            units.append(cur)
            cur = []
        cur.append(r)
        prev = key
    if cur:
        units.append(cur)
    return units


def main():
    ap = argparse.ArgumentParser(description="Ollama (PLaMo 2 Translate) で Mable & The Wood を日本語化")
    ap.add_argument("--src", default=os.path.join(ROOT, "work", "en_strings.json"))
    ap.add_argument("--out", default=os.path.join(TR, "translation_ja.json"))
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--host", default=os.environ.get("OLLAMA_HOST", "http://localhost:11434"))
    ap.add_argument("--num-ctx", type=int, default=2048)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--grep", default=None, help="英文がこの正規表現に一致する項目だけ処理")
    ap.add_argument("--force", action="store_true", help="訳済み項目も再翻訳")
    ap.add_argument("--limit", type=int, default=0, help="訳すまとまりの最大数（お試し用）")
    ap.add_argument("--normalize-only", action="store_true")
    args = ap.parse_args()
    if not args.host.startswith("http"):
        args.host = "http://" + args.host

    src = json.load(open(args.src, encoding="utf-8"))
    existing = {}
    if os.path.exists(args.out):
        existing = {it["id"]: it for it in json.load(open(args.out, encoding="utf-8"))}
    manual_path = os.path.join(TR, "manual_ja.json")
    manual = {}
    if os.path.exists(manual_path):
        manual = {k: v for k, v in json.load(open(manual_path, encoding="utf-8-sig")).items()
                  if not k.startswith("_") and v}
    grx, gmap = build_glossary(load_tsv(os.path.join(TR, "glossary_ja.tsv")))
    rules = load_rules(os.path.join(TR, "normalize_ja.tsv"))
    grep = re.compile(args.grep) if args.grep else None

    data = []
    for it in src:
        r = dict(it)
        ex = existing.get(it["id"])
        r["ja"] = ex["ja"] if ex and ex.get("src") == src_hash(it["en"]) and not ex.get("manual") else ""
        m = manual.get(it["id"], manual.get(it["en"]))
        if it["translate"] and m:
            r["ja"], r["manual"] = m, True
        elif it["translate"] and it["en"] in gmap:
            r["ja"], r["manual"] = gmap[it["en"]], True  # 用語集そのものの項目（地名など）
        data.append(r)

    failed = []
    if not args.normalize_only:
        todo = [r for r in data if r["translate"] and not r.get("manual") and (args.force or not r["ja"])
                and (grep is None or grep.search(r["en"]))]
        units = make_units(todo)
        if args.limit:
            units = units[: args.limit]
        print("モデル: %s / 翻訳対象 %d 項目（%d まとまり）" % (args.model, sum(len(u) for u in units), len(units)))
        cache: dict[str, str] = {}
        t0 = time.time()
        for i, unit in enumerate(units, 1):
            if len(unit) > 1:
                joined = "\n".join(r["en"] for r in unit)
                ja, err = translate_text(args, joined, grx, gmap)
                parts = ja.split("\n") if ja else []
                if len(parts) == len(unit) and all(plausible(r["en"], p.strip()) for r, p in zip(unit, parts)):
                    for r, p in zip(unit, parts):
                        r["ja"] = normalize(p.strip(), rules)
                    unit = []
            for r in unit:  # 1 行ずつ
                if r["en"] in cache:
                    r["ja"] = cache[r["en"]]
                    continue
                ja, err = translate_text(args, r["en"], grx, gmap)
                if ja is None:
                    failed.append((r, err))
                else:
                    r["ja"] = cache[r["en"]] = normalize(ja.strip(), rules)
            if i % 10 == 0 or i == len(units):
                save_translation(args.out, data)
                el = time.time() - t0
                print("  [%d/%d] 失敗 %d / 経過 %ds / 残り約 %ds" % (i, len(units), len(failed), el, el / i * (len(units) - i)), flush=True)
    for r in data:
        if r.get("ja") and not r.get("manual"):
            r["ja"] = normalize(r["ja"], rules)
        if r.get("ja"):
            r["ja"] = finish_punct(r["en"], r["ja"])
    save_translation(args.out, data)
    v, m, u = report(data, grx, gmap, failed, os.path.join(TR, "consistency_report.txt"))
    print("完了: 表記揺れ候補 %d 組 / 用語不一致 %d 件 / 未訳 %d 件" % (v, m, u))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
