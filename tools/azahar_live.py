"""Prepare or verify Azahar live slots for a selected New Leaf edition while emulation is stopped."""
import argparse
import os
import re
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TITLES = {
    "0004000000086400": "EUR - Original + update",
    "0004000000198F00": "EUR - Welcome amiibo",
    "0004000000086300": "USA - Original + update",
    "0004000000198E00": "USA - Welcome amiibo",
    "0004000000086200": "JPN - Original + update",
    "0004000000198D00": "JPN - Welcome amiibo",
    "0004000000086500": "KOR - Original + update",
    "0004000000199000": "KOR - Welcome amiibo",
    "00040000004C5700": "EUR - Welcome Luxury",
}
DEV_TITLE = "0004000000198F00"
PACKAGED = (ROOT / "SD").is_dir()
AZ = Path(os.environ.get("APPDATA", ".")) / "Azahar"
SD = AZ / "sdmc"
BUILD = ROOT / "Vapecord/Vapecord_Public.3gx"


def choose_title(window):
    from tkinter import ttk
    selected = []
    window.title("PWP Swapper - Choose game")
    ttk.Label(window, text="Match the title ID shown in Azahar. Use the game's own clean RomFS.",
              padding=12).pack()

    def select(title):
        selected.append(title)
        window.quit()

    for title, name in TITLES.items():
        ttk.Button(window, text=f"{name}     ({title})", command=lambda t=title: select(t)
                   ).pack(fill="x", padx=12, pady=3)
    window.protocol("WM_DELETE_WINDOW", window.quit)
    window.mainloop()
    return selected[0] if selected else None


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
    parser.add_argument("--title", choices=TITLES, type=str.upper, help="16-digit game title ID")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--choose", action="store_true", help="Pick the RomFS folder in Windows")
    parser.add_argument("--romfs", type=Path,
                        help="Clean extracted RomFS matching the selected title")
    parser.add_argument("--migrate", action="store_true", help="Keep existing PWP replacements")
    args = parser.parse_args()
    if args.choose:
        from tkinter import Tk, filedialog
        window = Tk()
        args.title = args.title or choose_title(window)
        if not args.title:
            window.destroy()
            parser.exit(1, "Setup cancelled.\n")
        window.withdraw()
        folder = filedialog.askdirectory(title=f"{TITLES[args.title]} - choose clean romfs containing Strc",
                                         mustexist=True)
        window.destroy()
        if not folder:
            parser.exit(1, "Setup cancelled.\n")
        args.romfs = Path(folder)
    if PACKAGED and not args.title:
        parser.error("Specify --title or use --choose to select a game")
    title = args.title or DEV_TITLE
    if not PACKAGED and title == DEV_TITLE and not args.romfs:
        args.romfs = ROOT / "game/romfs"
    print(f"{TITLES[title]} ({title})")
    if not args.romfs or not (args.romfs / "Strc/fobj").is_dir():
        parser.error("Choose your extracted romfs folder containing Strc/fobj")
    rom = SD / "luma/titles" / title / "romfs"
    live = SD / "Vapecord/PWPLive" / title
    ready = live / "ready-v1"
    plugin = SD / "luma/plugins" / title / "Vapecord_Public.3gx"
    build_file = ROOT / "SD" / plugin.relative_to(SD) if PACKAGED else BUILD
    backup = ROOT / "local/backups/before-azahar-live" / title
    config = SD / "Vapecord" / f"PWPSwapper-{title}.txt"
    install = args.install
    mods = AZ / "load/mods" / title / "romfs"
    link_needed = install and PACKAGED and not os.path.lexists(mods)
    if not link_needed and (not rom.is_dir() or not mods.is_dir() or not rom.samefile(mods)):
        raise RuntimeError("Azahar mod folder is not linked. See INSTALL.txt. No files changed.")
    if install:
        tasks = subprocess.check_output(["tasklist.exe", "/fo", "csv", "/nh"])
        if b'azahar' in tasks.lower():
            raise RuntimeError("Close Azahar before installing")
        if live.exists() or backup.exists():
            raise RuntimeError("Already prepared or backup present")
    if not install and not ready.is_file():
        raise RuntimeError("Live mode is not installed")
    if args.romfs.resolve() == rom.resolve():
        raise RuntimeError("Use a clean dump, not the mod folder")
    slots = []
    for path, capacity in projects():
        try:
            original = payload((args.romfs / path).read_bytes(), capacity)
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"Missing or incompatible {path} for {title}. "
                               "Check your clean, updated RomFS. No files changed.") from exc
        target = rom / path
        if install and target.exists() and not args.migrate:
            raise RuntimeError(f"Existing override at {target}. See migration instructions.")
        previous = target.read_bytes() if target.exists() else None
        current = previous if previous is not None else original
        padded = payload(current, capacity).ljust(capacity, b"\0")
        slots.append((path, original, padded, previous))
        if ready.exists() and (previous is None or current != padded or (live / path).read_bytes() != original):
            raise RuntimeError(f"Invalid live files for {path}")
    print(len(slots), "slots checked,", sum(len(d) for _, _, d, _ in slots), "bytes")
    if install:
        build = build_file.read_bytes()
        if not build:
            raise RuntimeError("Empty plugin build")
        if PACKAGED and (not plugin.exists() or plugin.read_bytes() != build):
            raise RuntimeError("Copy the contents of SD into Azahar's sdmc first")
        if link_needed:
            rom.mkdir(parents=True, exist_ok=True)
            mods.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                            "New-Item -ItemType Junction -Path $env:PWP_LINK -Target $env:PWP_ROM "
                            "-ErrorAction Stop | Out-Null"], check=True,
                           env=dict(os.environ, PWP_LINK=str(mods), PWP_ROM=str(rom)))
            if not rom.samefile(mods):
                raise RuntimeError("Could not verify the Azahar mod link")
        backup.mkdir(parents=True)
        for source in (plugin, config, SD / "Vapecord/PWPSwapper.txt"):
            if source.exists():
                checked_write(backup / source.name, source.read_bytes())
        for path, _, _, previous in slots:
            if previous is not None:
                checked_write(backup / path, previous)
        for path, original, _, _ in slots:
            checked_write(live / path, original)
        changed = []
        try:
            for path, _, padded, previous in slots:
                changed.append((rom / path, previous))
                checked_write(rom / path, padded)
            if not PACKAGED:
                changed.append((plugin, plugin.read_bytes() if plugin.exists() else None))
                checked_write(plugin, build)
            # A fresh Live install contains only originals. Do not inherit an old shared list.
            if not config.exists() and not config.with_suffix(".txt.bak").exists():
                legacy = SD / "Vapecord/PWPSwapper.txt"
                initial = legacy.read_bytes() if args.migrate and legacy.is_file() else b"# PWP Swapper\n"
                changed.append((config, None))
                checked_write(config, initial)
            checked_write(ready.with_suffix(".tmp"), b"1\n")
            ready.with_suffix(".tmp").rename(ready)
        except Exception:
            for target, previous in reversed(changed):
                if previous is None:
                    target.unlink(missing_ok=True)
                else:
                    checked_write(target, previous)
            raise
    if ready.exists():
        if plugin.read_bytes() != build_file.read_bytes():
            raise RuntimeError("Installed plugin differs from local build")
        print("Live mode installed and plugin verified")


if __name__ == "__main__":
    main()
