"""Exercise the packaged Windows installer using a disposable Azahar directory."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from package_release import DIST, ROOT, TITLES, VERSION, BUILD


def main():
    header = (ROOT / "Vapecord/include/core/infrastructure/Address.hpp").read_text()
    assert set(TITLES) == set(re.findall(r"#define TID_\w+\s+0x([0-9A-F]{16})", header))
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder)
        with ZipFile(DIST / f"PWP-Swapper-{VERSION}.zip") as archive:
            archive.extractall(base)
        for title in TITLES:
            plugins = base / "SD/luma/plugins" / title
            assert (plugins / "Vapecord_Public.3gx").read_bytes() == BUILD.read_bytes()
            assert len(list((plugins / "snd").glob("*.bcwav"))) == 5
        assert (base / "Setup Azahar.cmd").is_file()
        az = base / "Azahar"
        sd = az / "sdmc"
        shutil.copytree(base / "SD", sd)
        clean = ROOT / "game/romfs"

        def run(*args, error=None, title=None):
            if title:
                args = ("--title", title, *args)
            proc = subprocess.run([sys.executable, "Azahar/azahar_live.py", "--romfs",
                                   str(clean), *args], cwd=base, capture_output=True,
                                  text=True, env=dict(os.environ, APPDATA=str(base)))
            if error:
                if not proc.returncode or error not in proc.stderr:
                    raise RuntimeError(proc.stdout + proc.stderr)
            elif proc.returncode:
                raise RuntimeError(proc.stderr)

        project = (base / "Azahar/projects.txt").read_text().splitlines()[0]
        path = Path("Strc/fobj") / project / (project + ".bcres")
        run("--install", error="Specify --title")
        run("--install", title="ABCD", error="invalid choice")
        legacy = sd / "Vapecord/PWPSwapper.txt"
        legacy.write_bytes(b"90 3094 1.00\n")
        first = next(iter(TITLES))
        for title in TITLES:
            rom = sd / "luma/titles" / title / "romfs"
            link = az / "load/mods" / title / "romfs"
            target = rom / path
            config = sd / "Vapecord" / f"PWPSwapper-{title}.txt"
            if title == first:
                target.parent.mkdir(parents=True)
                original = (clean / path).read_bytes()
                target.write_bytes(original)
                link.mkdir(parents=True)
                run("--install", title=title, error="not linked")
                link.rmdir()
                run("--install", title=title, error="Existing override")
                assert not link.exists() and target.read_bytes() == original
                run("--install", "--migrate", title=title)
                assert (base / "local/backups/before-azahar-live" / title / path).read_bytes() == original
                assert config.read_bytes() == legacy.read_bytes()
            else:
                run("--install", title=title.lower())
                assert config.read_bytes() == b"# PWP Swapper\n"
            assert link.samefile(rom)
            assert len(list(rom.rglob("*.bcres"))) == 318
            run(title=title)
            print(title, "318 slots verified")
        run("--install", title=first, error="Already prepared")
        target.unlink()
        run(title=title, error="Invalid live files")
        run(title=first)
        print("Verified title selection, isolation, migration, conflicts and missing files")


if __name__ == "__main__":
    main()
