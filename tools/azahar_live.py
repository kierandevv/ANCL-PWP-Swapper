"""Prepare or verify Azahar live slots for this EUR WA dump while emulation is stopped."""
import argparse
import os
import re
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TID = "0004000000198F00"
PACKAGED = (ROOT / "SD").is_dir()
AZ = Path(os.environ.get("APPDATA", ".")) / "Azahar"
SD = AZ / "sdmc"
ROM = SD / "luma/titles" / TID / "romfs"
LIVE = SD / "Vapecord/PWPLive" / TID
READY = LIVE / "ready-v1"
PLUGIN = SD / "luma/plugins" / TID / "Vapecord_Public.3gx"
BUILD = ROOT / (Path("SD") / PLUGIN.relative_to(SD) if PACKAGED else "Vapecord/Vapecord_Public.3gx")
BACKUP = ROOT / "local/backups/before-azahar-live"


def checked_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if path.read_bytes() != data:
        raise IOError(path)


def payload(data, capacity):
    if len(data) < 28 or data[:4] != b"CGFX" or len(data) > capacity:
        raise ValueError("Invalid or oversized slot")
    length = struct.unpack_from("<I", data, 12)[0]
    imag = 20 + struct.unpack_from("<I", data, 24)[0]
    if (imag + 8 > len(data) or length > len(data) or data[imag:imag+4] != b"IMAG" or
            imag + struct.unpack_from("<I", data, imag+4)[0] != length or any(data[length:])):
        raise ValueError("Invalid CGFX length or padding")
    return data[:length]


def project_names():
    if PACKAGED:
        names = Path(__file__).with_name("projects.txt").read_text().splitlines()
    else:
        table = (ROOT / "Vapecord/include/features/PWPSwapperData.hpp").read_text(encoding="utf8")
        names = re.findall(r'\{ 0x.., "[^"]+", "([^"]+)"', table)
    if len(names) != 106 or len(set(names)) != 106 or not all(
            re.fullmatch(r"fobj_[a-zA-Z0-9_]+", name) for name in names):
        raise ValueError("Unexpected project table")
    return names


def projects():
    for name in project_names():
        folder = Path("Strc/fobj") / name
        yield folder / (name + ".bcres"), 54 * 1024
        for season in ("season00", "season09"):
            yield folder / "Textures" / (season + ".bcres"), 44 * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--choose", action="store_true", help="Pick the RomFS folder in Windows")
    parser.add_argument("--romfs", type=Path, default=None if PACKAGED else ROOT / "game/romfs",
                        help="Your clean extracted EUR Welcome amiibo RomFS")
    parser.add_argument("--migrate", action="store_true", help="Keep existing PWP replacements")
    args = parser.parse_args()
    if args.choose:
        from tkinter import Tk, filedialog
        window = Tk()
        window.withdraw()
        folder = filedialog.askdirectory(title="Select clean EUR WA romfs containing Strc", mustexist=True)
        window.destroy()
        if not folder:
            parser.exit(1, "Setup cancelled.\n")
        args.romfs = Path(folder)
    if not args.romfs or not (args.romfs / "Strc/fobj").is_dir():
        parser.error("Choose your extracted romfs folder containing Strc/fobj")
    install = args.install
    mods = AZ / "load/mods" / TID / "romfs"
    link_needed = install and PACKAGED and not os.path.lexists(mods)
    if not link_needed and (not ROM.is_dir() or not mods.is_dir() or not ROM.samefile(mods)):
        raise RuntimeError("Azahar mod folder is not linked. See INSTALL.txt. No files changed.")
    if install:
        tasks = subprocess.check_output(["tasklist.exe", "/fo", "csv", "/nh"])
        if b'azahar' in tasks.lower():
            raise RuntimeError("Close Azahar before installing")
        if LIVE.exists() or BACKUP.exists():
            raise RuntimeError("Already prepared or backup present")
    if not install and not READY.is_file():
        raise RuntimeError("Live mode is not installed")
    if args.romfs.resolve() == ROM.resolve():
        raise RuntimeError("Use a clean dump, not the mod folder")
    slots = []
    for path, capacity in projects():
        original = payload((args.romfs / path).read_bytes(), capacity)
        target = ROM / path
        if install and target.exists() and not args.migrate:
            raise RuntimeError(f"Existing override at {target}. See migration instructions.")
        previous = target.read_bytes() if target.exists() else None
        current = previous if previous is not None else original
        padded = payload(current, capacity).ljust(capacity, b"\0")
        slots.append((path, original, padded, previous))
        if READY.exists() and (previous is None or current != padded or (LIVE / path).read_bytes() != original):
            raise RuntimeError(f"Invalid live files for {path}")
    print(len(slots), "slots checked,", sum(len(d) for _, _, d, _ in slots), "bytes")
    if install:
        build = BUILD.read_bytes()
        if not build:
            raise RuntimeError("Empty plugin build")
        if PACKAGED and (not PLUGIN.exists() or PLUGIN.read_bytes() != build):
            raise RuntimeError("Copy the contents of SD into Azahar's sdmc first")
        if link_needed:
            ROM.mkdir(parents=True, exist_ok=True)
            mods.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                            "New-Item -ItemType Junction -Path $env:PWP_LINK -Target $env:PWP_ROM "
                            "-ErrorAction Stop | Out-Null"], check=True,
                           env=dict(os.environ, PWP_LINK=str(mods), PWP_ROM=str(ROM)))
            if not ROM.samefile(mods):
                raise RuntimeError("Could not verify the Azahar mod link")
        BACKUP.mkdir(parents=True)
        for source in (PLUGIN, SD / "Vapecord/PWPSwapper.txt"):
            if source.exists():
                checked_write(BACKUP / source.name, source.read_bytes())
        for path, _, _, previous in slots:
            if previous is not None:
                checked_write(BACKUP / path, previous)
        for path, original, _, _ in slots:
            checked_write(LIVE / path, original)
        changed = []
        try:
            for path, _, padded, previous in slots:
                changed.append((ROM / path, previous))
                checked_write(ROM / path, padded)
            if not PACKAGED:
                changed.append((PLUGIN, PLUGIN.read_bytes() if PLUGIN.exists() else None))
                checked_write(PLUGIN, build)
            checked_write(READY.with_suffix(".tmp"), b"1\n")
            READY.with_suffix(".tmp").rename(READY)
        except Exception:
            for target, previous in reversed(changed):
                if previous is None:
                    target.unlink(missing_ok=True)
                else:
                    checked_write(target, previous)
            raise
    if READY.exists():
        if PLUGIN.read_bytes() != BUILD.read_bytes():
            raise RuntimeError("Installed plugin differs from local build")
        print("Live mode installed and plugin verified")


if __name__ == "__main__":
    main()
