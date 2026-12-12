"""Package a built EUR WA plugin without collecting anything from a player's SD."""
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from subprocess import check_output, run
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from azahar_live import ROOT, BUILD, TID, project_names
from prepare import REV

DIST = ROOT / "dist"
RELEASE = ROOT / "release"
UPSTREAM = ROOT / "Vapecord"
PLUGIN = f"SD/luma/plugins/{TID}"
VERSION = "v1.0.0"


def files():
    git = ["git", "-C", str(UPSTREAM)]
    if check_output(git + ["rev-parse", "HEAD"], text=True).strip() != REV:
        raise RuntimeError("Unexpected Vapecord version")
    run(git + ["diff", "--exit-code", "HEAD", "--", "assets"], check=True)
    entries = {
        "INSTALL.txt": RELEASE / "INSTALL.txt",
        "licenses/Vapecord.md": ROOT / "LICENSE.md",
        "licenses/CTRPluginFramework.txt": ROOT / "ctrpf/LICENSE.txt",
        "licenses/libncsnd.md": ROOT / "ctrpf/Library/libcwav/libncsnd/LICENSE.md",
        "Azahar/azahar_live.py": ROOT / "tools/azahar_live.py",
        f"{PLUGIN}/Vapecord_Public.3gx": BUILD,
        "SD/Vapecord/Data/language.bin": UPSTREAM / "tools/localization/language.bin",
    }
    assets = check_output(git + ["ls-files", "-z", "assets/Vapecord/Data", "assets/snd"]
                          ).decode("utf8").rstrip("\0").split("\0")
    if len(assets) != 312:
        raise ValueError("Unexpected Vapecord assets")
    for path in assets:
        prefix = PLUGIN if path.startswith("assets/snd/") else "SD"
        entries[prefix + "/" + path.removeprefix("assets/")] = UPSTREAM / path
    for name, path in entries.items():
        if path.is_symlink() or not path.stat().st_size:
            raise ValueError(path)
        yield name, path.read_bytes()
    yield "Azahar/projects.txt", ("\n".join(project_names()) + "\n").encode("ascii")


def main():
    banana = DIST / "GameBanana"
    banana.mkdir(parents=True, exist_ok=True)
    archive = DIST / f"PWP-Swapper-{VERSION}.zip"
    with ZipFile(archive, "w") as out:
        for name, data in files():
            out.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    with ZipFile(archive) as check:
        if check.testzip() or len(set(check.namelist())) != 320:
            raise RuntimeError("Package check failed")
    digest = sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    copyfile(archive, banana / archive.name)
    for name in ("Listing.md", "Checklist.md"):
        copyfile(RELEASE / "gamebanana" / name, banana / name)
    print(archive.name, digest)


if __name__ == "__main__":
    main()
