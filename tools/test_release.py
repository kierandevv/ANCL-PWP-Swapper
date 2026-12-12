"""Exercise the packaged Windows installer using a disposable Azahar directory."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from package_release import DIST, ROOT, TID, TITLES, VERSION, BUILD


def main():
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
        rom = sd / "luma/titles" / TID / "romfs"
        link = az / "load/mods" / TID / "romfs"
        rom.mkdir(parents=True)
        clean = ROOT / "game/romfs"

        def run(*args, error=None):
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
        target = rom / path
        target.parent.mkdir(parents=True)
        original = (clean / path).read_bytes()
        target.write_bytes(original)
        link.mkdir(parents=True)
        run("--install", error="not linked")
        link.rmdir()
        run("--install", error="Existing override")
        assert not link.exists()
        assert target.read_bytes() == original
        run("--install", "--migrate")
        assert link.samefile(rom)
        assert (base / "local/backups/before-azahar-live" / path).read_bytes() == original
        assert len(list(rom.rglob("*.bcres"))) == 318
        run()
        run("--install", error="Already prepared")
        target.unlink()
        run(error="Invalid live files")
        print("Release verified: conflicts, migration, 318 slots, repeat install and missing file")


if __name__ == "__main__":
    main()
