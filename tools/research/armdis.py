"""Disassemble ARM code from the game's code.bin (loaded at 0x100000).

Usage: python tools/research/armdis.py <start_addr> [count]       e.g. python tools/research/armdis.py 0x2278a0 60
Annotates literal-pool loads and ADRs that point at strings.
"""
import struct
import sys
import os

import capstone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CODE = open(os.path.join(ROOT, "game", "exefs", "code.bin"), "rb").read()
BASE = 0x100000


def u32(a):
    o = a - BASE
    return struct.unpack_from("<I", CODE, o)[0] if 0 <= o <= len(CODE) - 4 else None


def cstr(a):
    o = a - BASE
    if not (0 <= o < len(CODE)):
        return None
    e = CODE.find(b"\0", o)
    s = CODE[o:e]
    if 2 <= len(s) < 80 and all(32 <= c < 127 for c in s):
        return s.decode()
    return None


def note(ins):
    if ins.mnemonic.startswith("ldr") and "[pc," in ins.op_str:
        off = int(ins.op_str.split("#")[-1].rstrip("]"), 0)
        lit = ins.address + 8 + off
        v = u32(lit)
        if v is None:
            return ""
        s = cstr(v)
        return f"  ; ={v:#x}" + (f' "{s}"' if s else "")
    if ins.mnemonic in ("adr", "add") and "pc" in ins.op_str and "#" in ins.op_str:
        off = int(ins.op_str.split("#")[-1], 0)
        t = ins.address + 8 + off
        s = cstr(t)
        return f"  ; {t:#x}" + (f' "{s}"' if s else "")
    return ""


def disasm(start, count=40):
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    o = start - BASE
    out = []
    for ins in md.disasm(CODE[o:o + count * 4], start):
        out.append(f"{ins.address:#08x}: {ins.mnemonic:8s} {ins.op_str}{note(ins)}")
    return out


if __name__ == "__main__":
    a = int(sys.argv[1], 0)
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    print("\n".join(disasm(a, n)))
