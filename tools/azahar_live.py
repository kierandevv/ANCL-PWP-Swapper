"""Prepare or verify Azahar live slots for this EUR WA dump while emulation is stopped."""
import argparse
import os
import re
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TID = "0004000000198F00"
AZ = Path(os.environ["APPDATA"]) / "Azahar"
SD = AZ / "sdmc"
ROM = SD / "luma/titles" / TID / "romfs"
LIVE = SD / "Vapecord/PWPLive" / TID
READY = LIVE / "ready-v1"
PLUGIN = SD / "luma/plugins" / TID / "Vapecord_Public.3gx"
BUILD = ROOT / "Vapecord/Vapecord_Public.3gx"
BACKUP = ROOT / "local/backups/before-azahar-live"


def checked_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if path.read_bytes() != data:
        raise IOError(path)


def payload(data, capacity):
    if data[:4] != b"CGFX" or len(data) > capacity:
        raise ValueError("Invalid or oversized slot")
    length = struct.unpack_from("<I", data, 12)[0]
    imag = 20 + struct.unpack_from("<I", data, 24)[0]
    if (length > len(data) or data[imag:imag+4] != b"IMAG" or
            imag + struct.unpack_from("<I", data, imag+4)[0] != length or any(data[length:])):
        raise ValueError("Invalid CGFX length or padding")
    return data[:length]


def projects():
    table = (ROOT / "Vapecord/include/features/PWPSwapperData.hpp").read_text(encoding="utf8")
    names = re.findall(r'\{ 0x.., "[^"]+", "([^"]+)"', table)
    if len(set(names)) != 106:
        raise ValueError("Unexpected project table")
    for name in names:
        folder = Path("Strc/fobj") / name
        yield folder / (name + ".bcres"), 54 * 1024
        for season in ("season00", "season09"):
            yield folder / "Textures" / (season + ".bcres"), 44 * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true")
    install = parser.parse_args().install
    if not ROM.samefile(AZ / "load/mods" / TID / "romfs"):
        raise RuntimeError("Expected linked Azahar and SD folders")
    if install:
        tasks = subprocess.check_output(["tasklist.exe", "/fo", "csv", "/nh"])
        if b'azahar' in tasks.lower():
            raise RuntimeError("Close Azahar before installing")
        if READY.exists() or BACKUP.exists():
            raise RuntimeError("Already prepared or backup present")
    slots = []
    for path, capacity in projects():
        original = payload((ROOT / "game/romfs" / path).read_bytes(), capacity)
        target = ROM / path
        current = target.read_bytes() if target.exists() else original
        padded = payload(current, capacity).ljust(capacity, b"\0")
        slots.append((path, original, padded))
        if READY.exists() and (current != padded or (LIVE / path).read_bytes() != original):
            raise RuntimeError(f"Invalid live files for {path}")
    print(len(slots), "slots checked,", sum(len(d) for _, _, d in slots), "bytes")
    if install:
        build = BUILD.read_bytes()
        if not build:
            raise RuntimeError("Empty plugin build")
        for source in (PLUGIN, SD / "Vapecord/PWPSwapper.txt"):
            if source.exists():
                checked_write(BACKUP / source.name, source.read_bytes())
        for path, original, _ in slots:
            if (ROM / path).exists():
                checked_write(BACKUP / path, (ROM / path).read_bytes())
            checked_write(LIVE / path, original)
        for path, _, padded in slots:
            checked_write(ROM / path, padded)
        checked_write(PLUGIN, build)
        checked_write(READY, b"1\n")
    if READY.exists():
        if PLUGIN.read_bytes() != BUILD.read_bytes():
            raise RuntimeError("Installed plugin differs from local build")
        print("Live mode installed and plugin verified")


if __name__ == "__main__":
    main()
