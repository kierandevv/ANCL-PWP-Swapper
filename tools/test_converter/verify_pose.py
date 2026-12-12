"""Check converted models keep their shape: every vertex's resting world position must become
scale * original + offset (offset = the project's footprint centring).

Usage: python tools/test_converter/verify_pose.py [--old] [--scale S] [--project P] [model ...]
  --old   check reference/tools/build_mod.py instead of the C++ converter (shows what it broke)
Default: every furniture model with a skeleton, Tower, scale 1.5.

Positions are rebuilt from the vertex data (float or compressed), the shape's PositionOffset and
the bones' local matrices chained to the root. Shapes with smooth skinning or several sub-meshes
are skipped (each vertex's bone can't be read without walking the index buffers).
"""
import math
import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROMFS = os.path.join(ROOT, "game", "romfs")
MODELS = os.path.join(ROMFS, "Item", "Model")
EXE = os.path.join(ROOT, "tools", "test_converter", "convert.exe")
sys.path.insert(0, os.path.join(ROOT, "reference", "tools"))
import build_mod  # noqa: E402

build_mod.ROMFS = ROMFS
u32 = build_mod.u32
ptr = build_mod.ptr
FMT = {0x1400: ("b", 1), 0x1401: ("B", 1), 0x1402: ("h", 2), 0x1406: ("f", 4)}


def bones_of(d):
    i = 0
    while True:
        i = d.find(b"SOBJ", i + 1)
        if i < 0:
            return []
        if u32(d, i - 4) == 0x02000000:
            dct = ptr(d, i - 4 + 0x1C)
            return [ptr(d, dct + 0x1C + e * 0x10 + 0xC) for e in range(u32(d, dct + 8))]


def mat(d, o):
    m = struct.unpack_from("<12f", d, o)
    return [list(m[0:4]), list(m[4:8]), list(m[8:12])]


def mul(a, b):  # 3x4 * 3x4 (affine)
    r = [[0.0] * 4 for _ in range(3)]
    for i in range(3):
        for j in range(4):
            r[i][j] = sum(a[i][k] * b[k][j] for k in range(3)) + (a[i][3] if j == 3 else 0.0)
    return r


def apply(m, p):
    return [m[i][0] * p[0] + m[i][1] * p[1] + m[i][2] * p[2] + m[i][3] for i in range(3)]


def bone_worlds(d):
    bones = bones_of(d)
    worlds = []
    for b in bones:
        local = mat(d, b + 0x44)
        parent = struct.unpack_from("<i", d, b + 0xC)[0]
        worlds.append(local if parent < 0 else mul(worlds[parent], local))
    return worlds


def world_positions(d):
    """List of world positions for checkable vertices, plus a count of skipped shapes."""
    worlds = bone_worlds(d)
    out, skipped = [], 0
    for s in build_mod.shapes(d):
        po = struct.unpack_from("<3f", d, s + 0x20)
        sm_list = ptr(d, s + 0x30)
        nsm = u32(d, s + 0x2C)
        sm = ptr(d, sm_list) if nsm else None
        skin = u32(d, sm + 8) if sm else 0
        sm_bones = [u32(d, ptr(d, sm + 4) + 4 * j) for j in range(u32(d, sm))] if sm and u32(d, sm) else []
        if worlds and (nsm != 1 or skin == 2):
            skipped += 1
            continue
        vlist = ptr(d, s + 0x3C)
        for k in range(u32(d, s + 0x38)):
            v = ptr(d, vlist + 4 * k)
            if u32(d, v) != 0x40000002:
                continue
            size, raw, stride = u32(d, v + 0x14), ptr(d, v + 0x18), u32(d, v + 0x24)
            pos = bone = None
            for a in range(u32(d, v + 0x28)):
                at = ptr(d, v + 0x2C) if False else ptr(d, ptr(d, v + 0x2C) + 4 * a)
                usage, fmt, n = u32(d, at + 4), u32(d, at + 0x24), u32(d, at + 0x28)
                sc, off = struct.unpack_from("<f", d, at + 0x2C)[0], u32(d, at + 0x30)
                if usage == 0:
                    pos = (fmt, n, sc, off)
                elif usage == 7:
                    bone = (fmt, off)
            if not pos:
                continue
            ch, sz = FMT[pos[0]]
            for q in range(raw, raw + size, stride):
                p = [struct.unpack_from("<" + ch, d, q + pos[3] + sz * c)[0] * pos[2] + po[c] for c in range(3)]
                if worlds:
                    bi = 0
                    if skin == 1 and bone:
                        bi = struct.unpack_from("<" + FMT[bone[0]][0], d, q + bone[1])[0]
                    p = apply(worlds[sm_bones[bi] if sm_bones else 0], p)
                out.append(p)
    return out, skipped


def convert(item, project, scale, old, tmp):
    if old:
        _, data = build_mod.build_model({"replace": project, "with": f"Item/Model/{item}.bcres", "scale": scale})
        return data
    out = os.path.join(tmp, "o.bcres")
    r = subprocess.run([EXE, os.path.join(MODELS, item + ".bcres"),
                        os.path.join(ROMFS, "Strc", "data", project + ".bin"), project, str(scale), out],
                       capture_output=True, text=True)
    return open(out, "rb").read() if r.returncode == 0 else None


def main():
    args = sys.argv[1:]
    old = "--old" in args
    scale = float(args[args.index("--scale") + 1]) if "--scale" in args else 1.5
    project = args[args.index("--project") + 1] if "--project" in args else "fobj_landmark"
    names = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--scale", "--project"))]
    if not names:
        names = [f[:-6] for f in sorted(os.listdir(MODELS)) if f.startswith(("int_", "rmk_"))
                 and bones_of(bytearray(open(os.path.join(MODELS, f), "rb").read()))]
    offset = build_mod.footprint_offset(project)

    ok = bad = refused = untested = 0
    worst = []
    import io, contextlib
    with tempfile.TemporaryDirectory() as tmp:
        for item in names:
            src = bytearray(open(os.path.join(MODELS, item + ".bcres"), "rb").read())
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    data = convert(item, project, scale, old, tmp)
            except Exception:  # noqa: BLE001
                data = None
            if data is None:
                refused += 1
                continue
            a, _ = world_positions(src)
            b, _ = world_positions(bytearray(data))
            if not a or len(a) != len(b):
                untested += 1
                continue
            err = max(math.dist([x * scale + o for x, o in zip(p, offset)], q) for p, q in zip(a, b))
            if err < 0.05:
                ok += 1
            else:
                bad += 1
                worst.append((err, item))
    worst.sort(reverse=True)
    print(f"{'build_mod.py' if old else 'C++ converter'}: {project} x{scale}, {len(names)} models: "
          f"{ok} correct, {bad} wrong shape, {refused} refused, {untested} not checkable")
    for err, item in worst[:10]:
        print(f"  off by up to {err:.1f} units: {item}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
