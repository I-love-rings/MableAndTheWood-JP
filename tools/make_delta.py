"""元の data.win と日本語版 data.win（work/data_ja.win）の差分を作る。

  python make_delta.py [--orig 元のdata.win] [--new work/data_ja.win] [--out work/mable_ja.delta]

差分の形式（全体を raw deflate で圧縮）:
  "MABLEJA1"  orig_size(u64) orig_sha256(32)  new_size(u64) new_sha256(32)
  命令の並び:  1 off(u64) len(u32)  … 元ファイルの off から len バイトを写す
               2 len(u32) bytes     … 新しいバイト列
               0                    … 終わり
差分には元ファイルにない部分（訳文・フォント画像・再コンパイルしたコードなど）だけが入る。
"""
from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys
import zlib

from gmltext import DEFAULT_GAME_DIR, WORK

MAGIC = b"MABLEJA1"
BLOCK = 32
MIN_COPY = 24


def chunks(data: bytes) -> dict[str, tuple[int, int]]:
    out, p = {}, 8
    while p < len(data):
        name = data[p:p + 4].decode("ascii")
        size = struct.unpack_from("<I", data, p + 4)[0]
        out[name] = (p, size + 8)
        p += 8 + size
    return out


def match_len(a: memoryview, ai: int, b: memoryview, bi: int) -> int:
    """a[ai:] と b[bi:] が先頭から何バイト一致するか。"""
    n, step = 0, 1 << 16
    lim = min(len(a) - ai, len(b) - bi)
    while step >= 1:
        while n + step <= lim and a[ai + n:ai + n + step] == b[bi + n:bi + n + step]:
            n += step
        step >>= 2 if step > 64 else 1
    return n


def make_delta(orig: bytes, new: bytes) -> list[tuple]:
    oc, nc = chunks(orig), chunks(new)
    big = {k for k, (_, s) in oc.items() if s > 64 << 20}  # AUDO など巨大なチャンクは索引に入れない
    index: dict[bytes, int] = {}
    for name, (start, size) in oc.items():
        if name in big:
            continue
        for p in range(start, start + size - BLOCK, BLOCK):
            index.setdefault(orig[p:p + BLOCK], p)
    # 新ファイルの位置 → 同じ名前のチャンクの先頭どうしをそろえた元ファイルでの位置
    shifts = sorted((ns, oc[k][0] - ns) for k, (ns, _) in nc.items() if k in oc)

    def chunk_shift(p: int) -> int:
        d = 0
        for ns, s in shifts:
            if ns <= p:
                d = s
        return d

    mo, mn = memoryview(orig), memoryview(new)
    ops: list[tuple] = []
    add = bytearray()
    p, last_delta = 0, 0
    while p < len(new):
        best_o, best_n = -1, 0
        for delta in (last_delta, chunk_shift(p)):
            o = p + delta
            if 0 <= o < len(orig):
                n = match_len(mo, o, mn, p)
                if n > best_n:
                    best_o, best_n = o, n
        if best_n < MIN_COPY:
            o = index.get(new[p:p + BLOCK])
            if o is not None:
                n = match_len(mo, o, mn, p)
                if n > best_n:
                    best_o, best_n = o, n
        if best_n >= MIN_COPY:
            if add:
                ops.append(("add", bytes(add)))
                add.clear()
            ops.append(("copy", best_o, best_n))
            last_delta = best_o - p
            p += best_n
        else:
            add.append(new[p])
            p += 1
    if add:
        ops.append(("add", bytes(add)))
    return ops


def encode(orig: bytes, new: bytes, ops: list[tuple]) -> bytes:
    out = bytearray(MAGIC)
    out += struct.pack("<Q", len(orig)) + hashlib.sha256(orig).digest()
    out += struct.pack("<Q", len(new)) + hashlib.sha256(new).digest()
    for op in ops:
        if op[0] == "copy":
            out += struct.pack("<BQI", 1, op[1], op[2])
        else:
            out += struct.pack("<BI", 2, len(op[1])) + op[1]
    out += b"\0"
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return c.compress(bytes(out)) + c.flush()


def apply(orig: bytes, delta: bytes) -> bytes:
    """検証用（インストーラと同じ処理）。"""
    d = zlib.decompress(delta, -15)
    assert d[:8] == MAGIC
    p = 8 + 8 + 32 + 8 + 32
    out = bytearray()
    while True:
        t = d[p]
        p += 1
        if t == 0:
            break
        if t == 1:
            off, n = struct.unpack_from("<QI", d, p)
            p += 12
            out += orig[off:off + n]
        else:
            n = struct.unpack_from("<I", d, p)[0]
            p += 4
            out += d[p:p + n]
            p += n
    return bytes(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    game_orig = os.path.join(DEFAULT_GAME_DIR, "data.win.orig")
    ap.add_argument("--orig", default=game_orig if os.path.exists(game_orig) else os.path.join(DEFAULT_GAME_DIR, "data.win"))
    ap.add_argument("--new", default=os.path.join(WORK, "data_ja.win"))
    ap.add_argument("--out", default=os.path.join(WORK, "mable_ja.delta"))
    args = ap.parse_args()
    orig = open(args.orig, "rb").read()
    new = open(args.new, "rb").read()
    ops = make_delta(orig, new)
    added = sum(len(o[1]) for o in ops if o[0] == "add")
    blob = encode(orig, new, ops)
    assert apply(orig, blob) == new, "差分の検証に失敗"
    open(args.out, "wb").write(blob)
    print(f"命令 {len(ops)} 個 / 追加バイト {added:,} / 差分ファイル {len(blob):,} バイト → {args.out}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
