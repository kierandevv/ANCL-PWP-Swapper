# PWP Swapper

A [Vapecord](https://github.com/RedShyGuy/Vapecord-ACNL-Plugin) add-on for Animal Crossing: New Leaf – Welcome amiibo. Replace the appearance of a public works project with a 3D item, scaled from 0.25× to 3×. The project keeps its original footprint and gameplay behaviour.

## Using the swapper

Open **Misc → PWP Swapper**, choose a project, enter a hexadecimal item ID and confirm the item. Choose a size or press B to keep the current size. New swaps default to 1×.

| Item | ID |
| --- | --- |
| GameCube drawer | `3094` |
| Throne | `2C80` |
| Master Sword | `2C94` |
| Big festive tree | `2C9D` |

An asterisk marks an edited project. Edit it again to change your choice or choose **Revert to the project**. **Press B on the project list to apply** the final choice for each project. Close Vapecord to refresh the town. The plugin skips immediate refresh indoors and in multiplayer.

The accepted range is `27E6–30CB`. Earlier entries in the item table have textures only. Models that would sink below the ground are lifted as a unit. Items that already float retain their clearance. Existing replacements made with an older plugin can be regenerated with **Refresh swap**.

Headwear, face accessories and umbrellas stand upright and centred. At 1× the longest dimension is limited to 20–32 model units (one tile is 32 units). The size menu scales from that display size. Umbrellas use a fixed upright pose instead of the player's grip animation.

## Installation

Download the [release ZIP](https://github.com/kierandevv/ANCL-PWP-Swapper/releases/latest) and follow [INSTALL.txt](release/INSTALL.txt). Back up saves, plugins and mods first. This modified Vapecord package includes all nine [title IDs](release/INSTALL.txt) for EUR, USA, JPN and KOR (original with the Welcome amiibo update or Welcome amiibo edition), plus Welcome Luxury.

- **Azahar on Windows** — Copy the contents of SD to sdmc. Prepare Live mode with **Setup Azahar.cmd**, Python 3.10+ and a clean extracted RomFS matching the title ID you select. Repeat for each game. Existing Live users can update just the plugin. The swapper blocks edits on unprepared emulators to protect originals.
- **Nintendo 3DS** — Enable Luma game patching and plugin loading. Copy the contents of SD to the card root. Keep the emulator's padded replacement files off the console.

For development see [Build and installation](docs/SETUP.md). The swap list lives at `sdmc:/Vapecord/PWPSwapper-<TitleID>.txt`. The plugin writes model and seasonal texture replacements under `sdmc:/luma/titles/<TitleID>/romfs/Strc/fobj/`. Avoid other mods that replace those same files.

## Verification

The four examples above and multiple edits before closing the menu were tested in Azahar 2126.2 on EUR Welcome amiibo. Standard EUR with the Welcome amiibo update was tested on real 3DS. The installer was exercised for all nine IDs with one EUR WA dump. The lookup tables still use EUR WA model names. Other editions and regions need gameplay verification. See [tests and limitations](docs/TESTING.md).

## Credits and licence

PWP Swapper by [@kierandevv](https://github.com/kierandevv). Built on RedShyGuy's Vapecord ACNL Plugin and its CTRPluginFramework fork. Vapecord integration is subject to the [PolyForm Noncommercial 1.0.0 terms](LICENSE.md). This project is unaffiliated with Nintendo.
