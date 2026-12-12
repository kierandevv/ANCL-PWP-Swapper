"""Install the source overlay into a dedicated Vapecord build checkout."""
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "plugin"
DEST = ROOT / "Vapecord"
REV = "31257966100051f3ae134f6dea3786f400d310d2"


def main():
    git = ["git", "-C", str(DEST)]
    if not (DEST / ".git").exists() or subprocess.check_output(
            git + ["rev-parse", "HEAD"], text=True).strip() != REV:
        sys.exit(f"Use the dedicated Vapecord checkout at {REV} (see README).")
    patch = str(SRC / "menu.patch")
    apply = git + ["apply", "--ignore-space-change"]
    if subprocess.run(apply + ["--reverse", "--check", patch], stderr=subprocess.PIPE).returncode:
        subprocess.run(apply + ["--check", patch], check=True)
        subprocess.run(apply + [patch], check=True)
    for name in ("PWPModel", "PWPSwapper"):
        for directory, suffix in (("src", ".cpp"), ("include", ".hpp")):
            source = SRC / (name + suffix)
            target = DEST / directory / "features" / source.name
            if not target.exists() or source.read_bytes() != target.read_bytes():
                shutil.copyfile(source, target)
    if not (DEST / "include/features/PWPSwapperData.hpp").exists():
        subprocess.run([sys.executable, str(ROOT / "tools/gen_tables.py")], check=True)


if __name__ == "__main__":
    main()
