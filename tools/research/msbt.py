"""Read ACNL .umsbt files (several MSBT files glued together, one per language).

Usage: python tools/research/msbt.py <file.umsbt> [lang_index] [search text]
Prints `index  label  text` for every message (or just the matching ones).
"""
import struct
import sys


def split_umsbt(d):
    """uMSBT starts with a table of (offset, size) pairs, ended by an entry with size 0."""
    parts = []
    i = 0
    while i + 8 <= len(d):
        off, size = struct.unpack_from("<II", d, i)
        if size == 0 or off + size > len(d) or d[off:off + 8] != b"MsgStdBn":
            break
        parts.append(d[off:off + size])
        i += 8
    if not parts and d[:8] == b"MsgStdBn":
        parts = [d]
    return parts


def parse_msbt(d):
    assert d[:8] == b"MsgStdBn"
    nsec = struct.unpack_from("<H", d, 0x0E)[0]
    o = 0x20
    labels, texts = {}, []
    for _ in range(nsec):
        magic = d[o:o + 4]
        size = struct.unpack_from("<I", d, o + 4)[0]
        body = o + 0x10
        if magic == b"LBL1":
            n = struct.unpack_from("<I", d, body)[0]
            for g in range(n):
                cnt, off = struct.unpack_from("<II", d, body + 4 + g * 8)
                p = body + off
                for _ in range(cnt):
                    ln = d[p]
                    name = d[p + 1:p + 1 + ln].decode("ascii")
                    idx = struct.unpack_from("<I", d, p + 1 + ln)[0]
                    labels[idx] = name
                    p += 1 + ln + 4
        elif magic == b"TXT2":
            n = struct.unpack_from("<I", d, body)[0]
            offs = [struct.unpack_from("<I", d, body + 4 + 4 * k)[0] for k in range(n)] + [size]
            for k in range(n):
                raw = d[body + offs[k]:body + offs[k + 1]]
                texts.append(decode_text(raw))
        o = body + ((size + 15) & ~15)
    return [(i, labels.get(i, ""), t) for i, t in enumerate(texts)]


def decode_text(raw):
    out, i = [], 0
    while i + 1 < len(raw):
        c = struct.unpack_from("<H", raw, i)[0]
        i += 2
        if c == 0:
            break
        if c == 0x0E:  # control tag: group, type, param size, params
            _g, _t, ps = struct.unpack_from("<HHH", raw, i)
            i += 6 + ps
            continue
        out.append(chr(c))
    return "".join(out)


if __name__ == "__main__":
    data = open(sys.argv[1], "rb").read()
    parts = split_umsbt(data)
    lang = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    find = sys.argv[3].lower() if len(sys.argv) > 3 else None
    print(f"{len(parts)} languages", file=sys.stderr)
    for i, label, text in parse_msbt(parts[lang]):
        if find is None or find in text.lower():
            print(f"{i:5d}  {label:24s}  {text}")
