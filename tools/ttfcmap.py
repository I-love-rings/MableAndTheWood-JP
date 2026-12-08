"""TrueType/OpenType の cmap（format 4 / 12）から収録文字の一覧を読む最小限の実装。"""
from __future__ import annotations

import struct


def codepoints(path: str) -> set[int]:
    data = open(path, "rb").read()
    num_tables = struct.unpack_from(">H", data, 4)[0]
    cmap_off = None
    for i in range(num_tables):
        tag, _, off, _ = struct.unpack_from(">4sIII", data, 12 + 16 * i)
        if tag == b"cmap":
            cmap_off = off
    if cmap_off is None:
        raise ValueError("cmap がありません")
    n = struct.unpack_from(">H", data, cmap_off + 2)[0]
    subs = []
    for i in range(n):
        pid, eid, off = struct.unpack_from(">HHI", data, cmap_off + 4 + 8 * i)
        subs.append((pid, eid, cmap_off + off))
    out: set[int] = set()
    for pid, eid, off in subs:
        fmt = struct.unpack_from(">H", data, off)[0]
        if fmt == 12:
            ngroups = struct.unpack_from(">I", data, off + 12)[0]
            for g in range(ngroups):
                s, e, _ = struct.unpack_from(">III", data, off + 16 + 12 * g)
                out.update(range(s, e + 1))
        elif fmt == 4:
            segx2 = struct.unpack_from(">H", data, off + 6)[0]
            ends = struct.unpack_from(">%dH" % (segx2 // 2), data, off + 14)
            starts = struct.unpack_from(">%dH" % (segx2 // 2), data, off + 16 + segx2)
            deltas = struct.unpack_from(">%dh" % (segx2 // 2), data, off + 16 + 2 * segx2)
            ro_off = off + 16 + 3 * segx2
            ros = struct.unpack_from(">%dH" % (segx2 // 2), data, ro_off)
            for k, (s, e) in enumerate(zip(starts, ends)):
                if s == 0xFFFF:
                    continue
                for c in range(s, e + 1):
                    if ros[k] == 0:
                        gid = (c + deltas[k]) & 0xFFFF
                    else:
                        p = ro_off + 2 * k + ros[k] + 2 * (c - s)
                        gid = struct.unpack_from(">H", data, p)[0]
                        if gid:
                            gid = (gid + deltas[k]) & 0xFFFF
                    if gid:
                        out.add(c)
    return out
