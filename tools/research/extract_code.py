"""Extract the game's decompressed code.bin and exheader from a *decrypted* .3ds dump.

Usage: python tools/research/extract_code.py <file.3ds> <out_dir>

Writes code.bin (loaded at 0x00100000) and exheader.bin, and prints the segment layout.
"""
import os
import struct
import sys


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def blz_decompress(data):
    """Nintendo 'bottom LZ' (reverse LZ77) used for 3DS ExeFS .code."""
    data = bytearray(data)
    footer = u32(data, len(data) - 8)
    extra = u32(data, len(data) - 4)
    enc_len = footer & 0xFFFFFF
    hdr_len = footer >> 24
    out_len = len(data) + extra
    out = bytearray(out_len)
    out[:len(data)] = data
    src = len(data) - hdr_len
    dst = out_len
    stop = len(data) - enc_len
    while src > stop:
        src -= 1
        flags = data[src]
        for _ in range(8):
            if src <= stop:
                break
            if flags & 0x80:
                src -= 2
                pair = data[src] | (data[src + 1] << 8)
                size = (pair >> 12) + 3
                disp = (pair & 0xFFF) + 3
                for _ in range(size):
                    dst -= 1
                    out[dst] = out[dst + disp]
            else:
                src -= 1
                dst -= 1
                out[dst] = data[src]
            flags = (flags << 1) & 0xFF
    return bytes(out)


def main(path, out):
    os.makedirs(out, exist_ok=True)
    with open(path, "rb") as f:
        f.seek(0)
        h = f.read(0x200)
        if h[0x100:0x104] != b"NCSD":
            sys.exit("Not an NCSD (.3ds) image")
        ncch = u32(h, 0x120) * 0x200
        f.seek(ncch)
        nh = f.read(0x200)
        if nh[0x100:0x104] != b"NCCH":
            sys.exit("No NCCH in partition 0")
        f.seek(ncch + 0x200)
        exh = f.read(0x800)
        exefs = ncch + u32(nh, 0x1A0) * 0x200
        f.seek(exefs)
        eh = f.read(0x200)
        code = None
        for i in range(10):
            name = eh[i * 16:i * 16 + 8].rstrip(b"\0")
            off, size = u32(eh, i * 16 + 8), u32(eh, i * 16 + 12)
            if name == b".code":
                f.seek(exefs + 0x200 + off)
                code = f.read(size)
        if code is None:
            sys.exit("No .code in ExeFS (still encrypted?)")

    if exh[0xD] & 1:
        code = blz_decompress(code)

    text_addr, text_pages, text_size = struct.unpack_from("<III", exh, 0x10)
    ro_addr, ro_pages, ro_size = struct.unpack_from("<III", exh, 0x20)
    data_addr, data_pages, data_size = struct.unpack_from("<III", exh, 0x30)
    bss = u32(exh, 0x3C)
    print(f"title {struct.unpack_from('<Q', nh, 0x118)[0]:016X}  code.bin {len(code):#x} bytes")
    print(f".text   {text_addr:#010x} size {text_size:#x} ({text_pages} pages)")
    print(f".rodata {ro_addr:#010x} size {ro_size:#x} ({ro_pages} pages)")
    print(f".data   {data_addr:#010x} size {data_size:#x} ({data_pages} pages)  bss {bss:#x}")
    open(os.path.join(out, "code.bin"), "wb").write(code)
    open(os.path.join(out, "exheader.bin"), "wb").write(exh)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
