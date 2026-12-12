# Build and installation

For a prebuilt download follow [the player instructions](../release/INSTALL.txt). The steps below are for developers.

## Windows build

Install Git for Windows, Python 3.10 or newer, devkitPro at `C:\devkitPro` with devkitARM and libctru, and the Windows version of 3gxtool in `C:\devkitPro\tools\bin`. Run these commands from the project root in a fresh checkout.

```powershell
git clone https://github.com/RedShyGuy/Vapecord-ACNL-Plugin.git Vapecord
git -C Vapecord checkout 31257966100051f3ae134f6dea3786f400d310d2
git clone --recursive https://gitlab.com/RedShyGuy/ctr-plugin-framework-for-vapecord.git ctrpf
git -C ctrpf checkout f334d52844912c13c02790095d8c9d41ff34a129
git -C ctrpf submodule update --init --recursive
```

Use devkitPro MSYS2 to run `make -C Library install` from the ctrpf checkout. Use a path without spaces or map a drive first. This installs the fork at `$DEVKITPRO/libctrpfforvapecord`.

Place your own extracted EUR Welcome amiibo RomFS at `game/romfs/` and decompressed executable at `game/exefs/code.bin`. The table generator depends on this specific executable layout.

```powershell
.\build.ps1
```

The script uses P: for paths with spaces. It runs `tools/prepare.py`, applies the integration patch, copies the four files from `plugin/` to the dedicated Vapecord build checkout and generates the missing item table locally. Edit sources in `plugin/` because the build replaces those copies in Vapecord. Regenerate tables explicitly with `python tools/gen_tables.py` if the dump changes.

The output is `Vapecord/Vapecord_Public.3gx`. The `-Install` switch also copies the plugin into the default Azahar EUR WA plugin directory. Pass `-TitleId 0004000000086300` for USA, for example. It does not prepare Live mode.

## Azahar Live

Close Azahar. The Windows helper targets the default Azahar data folder and defaults to EUR WA for development. For another edition substitute the matching title ID throughout the example and use `python tools/azahar_live.py --install --title 0004000000086300 --romfs "D:\USA\romfs"` with your matching dump. Use the same arguments without `--install` to verify. The following folders must point to the same directory.

- `%APPDATA%\Azahar\load\mods\0004000000198F00\romfs`
- `%APPDATA%\Azahar\sdmc\luma\titles\0004000000198F00\romfs`

If the first path is absent, create the junction from PowerShell. Preserve existing mods if either path already contains data.

```powershell
$az = "$env:APPDATA\Azahar"
$sd = "$az\sdmc\luma\titles\0004000000198F00\romfs"
$mods = "$az\load\mods\0004000000198F00"
New-Item -ItemType Directory -Force -Path $sd,$mods
New-Item -ItemType Junction -Path "$mods\romfs" -Target $sd
python tools/azahar_live.py --install
```

Run the installer only once. To import known older PWP swaps, add `--migrate` after checking for conflicts. It backs up existing replacements and the plugin under `local/backups/before-azahar-live/<TitleID>/`, stores clean originals for Revert under `sdmc:/Vapecord/PWPLive/`, and prepares 318 fixed-size files. Run `python tools/azahar_live.py` without arguments to check the installation. For plugin updates use `.\build.ps1 -Install`.

[Azahar's LayeredFS](https://github.com/azahar-emu/azahar/blob/219d743/src/core/file_sys/layered_fs.cpp) indexes file sizes at startup and reopens the files on reads. Live mode rewrites each slot in place, padding outside the CGFX length. Do not delete these files during emulation.

## Packaging

After building, run `python tools/package_release.py` with Git for Windows on PATH. This checks the pinned Vapecord assets, builds the player ZIP and checksum under `dist/` and prepares a local `dist/GameBanana/<version>/` folder. Edit public copy in `release/`. Keep screenshots, archives and backups out of Git. Optional dump inspection tools live in `tools/research/`.
