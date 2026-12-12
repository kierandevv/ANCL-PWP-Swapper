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

The accepted range is `27E6–30CB`. Earlier entries in the item table have textures only. Some hats, flowers and accessories rely on their usual in-game placement and may look misplaced outdoors.

## Installation

This repository contains source and tests. Build instructions are in [Setup](docs/SETUP.md). Use your own EUR Welcome amiibo dump for the generated tables. No game assets are included.

- **Azahar on Windows** — [Prepare Live mode](docs/SETUP.md#azahar-live) once before starting the game. Without this setup, restart the game after changing replacements.
- **3DS** — Enable Luma game patching and plugin loading. Copy the built `Vapecord_Public.3gx` into the game's `sdmc:/luma/plugins/<TitleID>/` folder. Back up an existing plugin first. Keep the emulator's padded replacement files off the console.

The swap list lives at `sdmc:/Vapecord/PWPSwapper.txt`. The plugin writes model and seasonal texture replacements under `sdmc:/luma/titles/<TitleID>/romfs/Strc/fobj/`. Avoid other mods that replace those same files.

## Verification

The four examples above and multiple edits before closing the menu were tested in Azahar 2126.2 on EUR Welcome amiibo. Real hardware, other regions and the latest shared-texture changes still need visual verification. See [tests and limitations](docs/TESTING.md).

## Credits and licence

Built on RedShyGuy's Vapecord ACNL Plugin and its CTRPluginFramework fork. Vapecord integration is subject to the [PolyForm Noncommercial 1.0.0 terms](LICENSE.md). This project is unaffiliated with Nintendo.
