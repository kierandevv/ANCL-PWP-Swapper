"""Build Animal Crossing: New Leaf public-works-project model swap mods.

Each mod lives in mods/<Mod Name>/mod.json, for example:

    {
      "replace": "fobj_landmark",                     # the PWP to replace (folder under Strc/fobj)
      "with": "Item/Model/int_oth_Xmas_L.bcres",       # model to put there, relative to game/romfs
      "scale": 1.25                                    # optional, default 1.0
    }

For each mod this writes:
    build/<Mod Name>/<replace>/<replace>.bcres      the distributable folder
    releases/<Mod Name>.zip                          that folder, zipped for upload

Usage:
    python tools/build_mod.py                 build every mod in mods/
    python tools/build_mod.py "Mod Name" ...  build just those
"""
import json
import os
import shutil
import struct
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROMFS = os.path.join(ROOT, "game", "romfs")
MODS = os.path.join(ROOT, "mods")
BUILD = os.path.join(ROOT, "build")
RELEASES = os.path.join(ROOT, "releases")

TILE = 32.0           # model units per town tile
ORIGIN_TILE = (7, 7)  # a structure's model origin sits on the centre of this tile in its footprint grid

# Lighting tables registered outdoors (Strc/fobj/lut/Lut_fieldobj.bcres). Furniture uses
# 'Lut_furniture' / 'lu_int_*', which aren't available outside and crash the game.
FIELD_LUT_SET = b"Lut_fieldobj"
FIELD_LUTS = {b"lu_fieldobj_frn1", b"lu_fieldobj_rim1", b"lu_fieldobj_rim2", b"lu_fieldobj_spc1"}


def u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def ptr(d, o):
    return o + struct.unpack_from("<i", d, o)[0]


def cstr(d, o):
    return bytes(d[o:d.index(b"\0", o)])


# ---------------------------------------------------------------- CGFX helpers

def dict_names(d, section):
    """Names in one of the CGFX DATA dictionaries (0 = Models, 9 = Skeletal anims, 10 = Texture anims...)."""
    data = struct.unpack_from("<H", d, 6)[0]
    cnt = u32(d, data + 8 + section * 8)
    if not cnt:
        return []
    dct = ptr(d, data + 8 + section * 8 + 4)
    return [cstr(d, ptr(d, dct + 0x1C + e * 0x10 + 8)) for e in range(u32(d, dct + 8))]


def single_entry_dicts(d):
    i = 4
    while True:
        i = d.find(b"DICT", i + 1)
        if i < 0:
            return
        if u32(d, i + 8) == 1:
            yield i, cstr(d, ptr(d, i + 0x1C + 8))


def ref_bit(name):
    """Patricia-tree reference bit for a dictionary holding just `name`."""
    return (len(name) - 1) * 8 + name[-1].bit_length() - 1


def string_refs(d, target):
    return [q for q in range(0, len(d) - 3, 4) if q + struct.unpack_from("<i", d, q)[0] == target]


def find_string(d, s):
    """Offset of null-terminated string `s` that the file actually points at (so not just the
    tail of a longer string)."""
    pos = 0
    while True:
        pos = d.find(s + b"\0", pos)
        if pos < 0 or string_refs(d, pos):
            return pos
        pos += 1


def free_space(d, need):
    """Offset of `need` zero bytes in the padding just before the IMAG block, or None."""
    imag = d.find(b"IMAG")
    end = imag if imag > 0 else len(d)
    start = end
    while start > 0 and d[start - 1] == 0:
        start -= 1
    start += 1  # keep the previous string's terminator
    return start if end - start >= need else None


def set_string(d, old, new):
    """Change every reference to string `old` so it reads `new`. Rewrites in place when it fits,
    otherwise writes `new` into free padding and repoints the references."""
    at = find_string(d, old)
    if at < 0:
        raise ValueError(f"string {old!r} not found")
    if len(new) <= len(old):
        d[at:at + len(old) + 1] = new + b"\0" * (len(old) - len(new) + 1)
        return
    refs = string_refs(d, at)
    dst = free_space(d, len(new) + 1)
    if dst is None:
        raise ValueError(f"no free space for {new!r}")
    d[dst:dst + len(new) + 1] = new + b"\0"
    for q in refs:
        struct.pack_into("<i", d, q, dst - q)


def shapes(d):
    i = 0
    while True:
        i = d.find(b"SOBJ", i + 1)
        if i < 0:
            return
        if u32(d, i - 4) == 0x10000001:  # separate-data shape
            yield i - 4


def transform_shapes(d, scale, offset):
    """Scale vertex positions (about the model origin) and bounding boxes, then add `offset`
    to each shape's PositionOffset so the model sits over the target's footprint."""
    nverts = 0
    for s in shapes(d):
        vlist = ptr(d, s + 0x3C)
        for b in range(u32(d, s + 0x38)):
            v = ptr(d, vlist + 4 * b)
            if u32(d, v) != 0x40000002:
                raise ValueError(f"unsupported vertex buffer type at {v:#x}")
            size, raw, stride = u32(d, v + 0x14), ptr(d, v + 0x18), u32(d, v + 0x24)
            alist, off, pos_off = ptr(d, v + 0x2C), 0, None
            for a in range(u32(d, v + 0x28)):
                at = ptr(d, alist + 4 * a)
                usage, fmt, n = u32(d, at + 4), u32(d, at + 0x24), u32(d, at + 0x28)
                if usage == 0:
                    if (fmt, n) != (0x1406, 3):
                        raise ValueError("position attribute isn't float3")
                    pos_off = off
                off += ({0x1400: 1, 0x1401: 1, 0x1402: 2, 0x1406: 4}[fmt] * n + 3) & ~3
            if pos_off is None or off != stride:
                raise ValueError(f"couldn't work out vertex layout at {v:#x}")
            if scale != 1.0:
                for q in range(raw + pos_off, raw + size, stride):
                    struct.pack_into("<3f", d, q, *(c * scale for c in struct.unpack_from("<3f", d, q)))
                    nverts += 1
        po = struct.unpack_from("<3f", d, s + 0x20)
        struct.pack_into("<3f", d, s + 0x20, *(p * scale + o for p, o in zip(po, offset)))
        if struct.unpack_from("<i", d, s + 0x1C)[0]:
            obb = ptr(d, s + 0x1C)
            c = struct.unpack_from("<3f", d, obb + 4)
            struct.pack_into("<3f", d, obb + 4, *(x * scale + o for x, o in zip(c, offset)))
            sz = struct.unpack_from("<3f", d, obb + 0x34)
            struct.pack_into("<3f", d, obb + 0x34, *(x * scale for x in sz))
    return nverts


def footprint_offset(target):
    """Model offset that centres a origin-centred model on the target's tile footprint."""
    data = open(os.path.join(ROMFS, "Strc", "data", f"{target}.bin"), "rb").read()
    tiles = [(u % 16, u // 16) for u in range(256) if any(struct.unpack_from("<4H", data, u * 10))]
    if not tiles:
        return (0.0, 0.0, 0.0)
    cx = sum(x for x, _ in tiles) / len(tiles)
    cz = sum(z for _, z in tiles) / len(tiles)
    return ((cx - ORIGIN_TILE[0]) * TILE, 0.0, (cz - ORIGIN_TILE[1]) * TILE)


def lut_replacement(name):
    if b"rim2" in name:
        return b"lu_fieldobj_rim2"
    if b"rim" in name:
        return b"lu_fieldobj_rim1"
    if b"frn" in name:
        return b"lu_fieldobj_frn1"
    return b"lu_fieldobj_spc1"


# ---------------------------------------------------------------- build

def build_model(cfg):
    target = cfg["replace"]
    src = os.path.join(ROMFS, *cfg["with"].split("/"))
    d = bytearray(open(src, "rb").read())
    if not os.path.exists(os.path.join(ROMFS, "Strc", "fobj", target, f"{target}.bcres")):
        raise ValueError(f"no public works project called {target}")

    models = dict_names(d, 0)
    if len(models) != 1:
        raise ValueError(f"expected 1 model in {cfg['with']}, found {models}")
    old, new = models[0], target.encode()

    # 1) Model + animation name -> target name, and fix the dictionary lookup bits.
    set_string(d, old, new)
    fixed = 0
    for off, name in list(single_entry_dicts(d)):
        if name == new:
            struct.pack_into("<I", d, off + 0x1C, ref_bit(new))
            fixed += 1
    print(f"  renamed {old.decode()} -> {target} ({fixed} dictionaries)")

    # 2) Lighting tables -> outdoor ones.
    luts = set()
    for m in set(_all_strings(d)):
        if m.startswith(b"Lut_") and m != FIELD_LUT_SET:
            set_string(d, m, FIELD_LUT_SET)
            luts.add((m, FIELD_LUT_SET))
        elif m.startswith(b"lu_") and m not in FIELD_LUTS:
            rep = lut_replacement(m)
            set_string(d, m, rep)
            luts.add((m, rep))
    for a, b in sorted(luts):
        print(f"  lighting {a.decode()} -> {b.decode()}")

    # 3) Scale, then centre on the target's footprint.
    scale = float(cfg.get("scale", 1.0))
    offset = footprint_offset(target)
    n = transform_shapes(d, scale, offset)
    print(f"  scale {scale} ({n} vertices), offset {offset}")
    return target, bytes(d)


def _all_strings(d):
    """Null-terminated printable strings that something in the file points at."""
    out = set()
    for q in range(0, len(d) - 3, 4):
        t = q + struct.unpack_from("<i", d, q)[0]
        if 0 <= t < len(d) and d[t]:
            j = d.find(b"\0", t)
            if j < 0:
                continue
            s = bytes(d[t:j])
            if 3 <= len(s) <= 64 and all(32 <= c < 127 for c in s):
                out.add(s)
    return out


def build(name):
    cfg = json.load(open(os.path.join(MODS, name, "mod.json"), encoding="utf-8"))
    print(f"== {name}")
    target, data = build_model(cfg)

    out = os.path.join(BUILD, name)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(os.path.join(out, target))
    with open(os.path.join(out, target, f"{target}.bcres"), "wb") as f:
        f.write(data)

    os.makedirs(RELEASES, exist_ok=True)
    zpath = os.path.join(RELEASES, f"{name}.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(out, target, f"{target}.bcres"), f"{target}/{target}.bcres")
    print(f"  -> build/{name}/{target}/{target}.bcres")
    print(f"  -> releases/{name}.zip")


if __name__ == "__main__":
    names = sys.argv[1:] or sorted(n for n in os.listdir(MODS) if os.path.isfile(os.path.join(MODS, n, "mod.json")))
    for n in names:
        build(n)
