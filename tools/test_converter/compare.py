"""Check the plugin's C++ converter produces the same files as reference/tools/build_mod.py.

Usage: python tools/test_converter/compare.py [convert.exe] [--all]
Default runs a spread of items x projects x scales; --all converts every furniture model once.
"""
import builtins
import os
import random
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "reference", "tools"))
import build_mod  # noqa: E402

build_mod.ROMFS = os.path.join(ROOT, "game", "romfs")
# build_mod walks a set() of strings, whose order varies between runs. The C++ port walks
# them sorted, so make Python do the same for a byte-exact comparison.
build_mod.set = lambda x=None: builtins.set() if x is None else sorted(x)

EXE = next((a for a in sys.argv[1:] if not a.startswith("--")),
           os.path.join(ROOT, "tools", "test_converter", "convert.exe"))
MODELS = os.path.join(build_mod.ROMFS, "Item", "Model")


def needs_bone_transform(item):
    """Same rule as PWPModel.cpp: skinned models (several bones, or one moved bone) are
    deliberately converted differently from build_mod.py, which pulls their parts apart."""
    from verify_pose import bones_of
    d = bytearray(open(os.path.join(MODELS, item + ".bcres"), "rb").read())
    bones = bones_of(d)
    return bool(bones) and (len(bones) > 1 or not (build_mod.u32(d, bones[0] + 4) & 1))


def textures(d):
    """Check each lookup, image format, dimensions, mip count and exact encoded bytes."""
    u, p = build_mod.u32, build_mod.ptr
    imag = 20 + u(d, 24)
    assert d[imag:imag+4] == b"IMAG" and u(d, 12) == len(d) == imag + u(d, imag+4)
    dt = p(d, 40)
    results = []
    for i, name in enumerate(build_mod.dict_names(d, 1)):
        entry = dt + 28 + 16*i
        t = p(d, entry + 12)
        assert build_mod.cstr(d, p(d, t+12)) == name
        desc = p(d, t+56)
        raw, n = p(d, desc+12), u(d, desc+8)
        assert raw >= imag + 8 and raw % 128 == 0 and raw+n <= len(d)
        # Walk the lookup tree just like a name-based material binding.
        parent = dt + 12
        for _ in range(u(d, 36) + 1):
            bit = u(d, parent)
            right = bit // 8 < len(name) and name[bit // 8] & (1 << (bit % 8))
            child = dt + 12 + 16 * struct.unpack_from("<H", d, parent + (6 if right else 4))[0]
            if u(d, child) >= bit:
                break
            parent = child
        assert child == entry, name
        results.append((name, d[t:t+12], d[t+16:desc+12], d[desc+16:desc+32], d[raw:raw+n]))
    return results


def texture_problem(item, project, data, season):
    src = open(os.path.join(MODELS, item + ".bcres"), "rb").read()
    if build_mod.dict_names(data, 0) != [project.encode()] or build_mod.dict_names(data, 1):
        return "unexpected model dictionary"
    import re
    def refs(d):
        return [build_mod.cstr(d, build_mod.ptr(d, m.start()+24))
                for m in re.finditer(rb"\x04\x00\x00\x20TXOB", d[:20+build_mod.u32(d, 24)])]
    original = refs(src)
    if item == "int_oth_diskwriter":
        original = [b"int_oth_diskwriter_1.0" if k == b"rmk_oth_drinkmachine.2" else k for k in original]
    if original != refs(data):
        return "material texture links changed"
    expected = textures(src)
    missing = set(original) - {x[0] for x in expected}
    if missing:
        common = os.path.join(build_mod.ROMFS, "Ftr", "Common", "FtrCommon.bcres")
        if b"ge" in missing:
            common = os.path.join(MODELS, "int_cvn_coffee.bcres")
        expected.extend(x for x in textures(open(common, "rb").read()) if x[0] in missing)
    if build_mod.dict_names(season, 0) or sorted(expected) != sorted(textures(season)):
        return "season resources differ"


def python_build(item, project, scale):
    try:
        _, data = build_mod.build_model({"replace": project, "with": f"Item/Model/{item}.bcres", "scale": scale})
        return data, None
    except Exception as e:  # noqa: BLE001
        return None, str(e)


def cpp_build(item, project, scale, tmp):
    out = os.path.join(tmp, "out.bcres")
    fp = os.path.join(build_mod.ROMFS, "Strc", "data", f"{project}.bin")
    r = subprocess.run([EXE, os.path.join(MODELS, item + ".bcres"), fp, project, str(scale), out, out + ".season"],
                       capture_output=True, text=True)
    if r.returncode:
        return None, r.stderr.strip()
    return open(out, "rb").read(), None


def legacy_overwrite(item, py, cc):
    src = open(os.path.join(MODELS, item+".bcres"), "rb").read()
    return all(cc[i] == src[i] for i in range(20+build_mod.u32(src, 24), len(src)) if py[i] != cc[i])


def main():
    furniture = sorted(f[:-6] for f in os.listdir(MODELS) if f.startswith(("int_", "rmk_")) and f.endswith(".bcres"))
    projects = ["fobj_landmark", "fobj_pyramid", "fobj_fountain", "fobj_lamp", "fobj_bench2x1", "fobj_bridge_00_n_s"]
    scales = [0.25, 0.75, 1.0, 1.25, 2.0, 3.0]
    if "--all" in sys.argv:
        cases = [(m, "fobj_landmark", 1.25) for m in furniture]
    else:
        random.seed(1)
        picks = ["int_oth_Xmas_L", "int_nin_sword", "rmk_oth_king_chairS"] + random.sample(furniture, 37)
        cases = [(m, random.choice(projects), random.choice(scales)) for m in picks]

    same = differ = both_fail = mismatch_fail = cpp_only = skinned = textured = bad_textures = relocated = grown = 0
    refusals = {}
    import io, contextlib
    with tempfile.TemporaryDirectory() as tmp:
        for item, project, scale in cases:
            with contextlib.redirect_stdout(io.StringIO()):
                py, py_err = python_build(item, project, scale)
            cc, cc_err = cpp_build(item, project, scale, tmp)
            if item == "int_clear" and cc_err == "error: no embedded textures":
                print("Skipped textureless placeholder int_clear")
                continue
            if cc is not None:
                if len(cc) > os.path.getsize(os.path.join(MODELS, item + ".bcres")):
                    grown += 1
                problem = texture_problem(item, project, cc, open(os.path.join(tmp, "out.bcres.season"), "rb").read())
                if problem:
                    bad_textures += 1
                    print(f"TEXTURES  {item}: {problem}")
            if py is not None and cc is not None:
                if py == cc:
                    same += 1
                elif py[20+build_mod.u32(cc, 24):len(cc)] == cc[20+build_mod.u32(cc, 24):]:
                    textured += 1  # metadata changes, identical IMAG
                elif item in ("int_uvs_spacesuit", "int_mym_bedS") and legacy_overwrite(item, py, cc):
                    relocated += 1  # legacy converter overwrites a vertex
                elif needs_bone_transform(item):
                    skinned += 1  # checked by verify_pose.py instead
                else:
                    differ += 1
                    first = next(i for i in range(min(len(py), len(cc))) if py[i] != cc[i]) if len(py) == len(cc) else -1
                    print(f"DIFFER  {item} -> {project} x{scale}  (first diff at {first:#x})")
            elif py is None and cc is None:
                both_fail += 1
                refusals[cc_err] = refusals.get(cc_err, 0) + 1
            elif py is None:
                cpp_only += 1  # a model build_mod.py can't handle; the C++ port's fallbacks did
            else:
                mismatch_fail += 1
                print(f"ONE FAILED  {item}: py={py_err!r} c++={cc_err!r}")
    print(f"\n{len(cases)} cases: {same} identical, {differ} differ, {textured} split textures (same IMAG), {relocated} legacy vertex fix, {skinned} skinned fix, "
          f"{cpp_only} only C++ converts, {both_fail} both refuse, {mismatch_fail} only C++ refuses, "
          f"{bad_textures} with texture problems")
    for err, n in sorted(refusals.items(), key=lambda x: -x[1]):
        print(f"  refused x{n}: {err}")
    print(f"  {grown} converted files had to grow (strings added after the texture data)")
    sys.exit(1 if differ or mismatch_fail or bad_textures or grown else 0)


if __name__ == "__main__":
    main()
