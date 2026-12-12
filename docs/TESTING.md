# Testing the swapper

After preparing the build checkout, use a Visual Studio developer PowerShell with the C++ tools installed.

```powershell
.\tools\test_converter\build.ps1
python tools/test_converter/audit.py
python tools/test_converter/compare.py --all
python tools/test_converter/verify_pose.py --scale 3
python tools/test_converter/verify_pose.py --scale 0.25 --project fobj_bridge_00_n_s
```

The audit checks all 3,456 menu table entries against the local dump. It expects 1,178 texture-only IDs and 2,278 entries with a single 3D model. Each selectable ID is tested at one scale and one project, rotating through all 12 sizes and 106 projects. It checks file sizes, material links, lookup-tree traversal, texture descriptors and encoded image bytes.

The audit also reconstructs every resting vertex, including rigid and weighted bone transforms. Items extending more than 0.05 model units below ground receive a single lift before display. This preserves the relative positions of parts and keeps deliberately airborne items at their existing height. The check compares every transformed vertex with its expected position within 0.001 model units.

The older comparison checks a different set of 2,519 files named `int_*` or `rmk_*`, including files outside the menu table. The separate pose test covers skeletal models at the scale and project requested. Animation playback, lighting, terrain and GPU rendering require in-game checks.

## In-game regression checks

1. Swap Tower to each example in the README. Look for missing textures and detached parts, especially at 0.25× and 3×.
2. Resize the tree to 2× and change it to the Master Sword without leaving the project list. Press B to keep 2×, then B to apply. Close Vapecord. Check the sword appears and persists after restarting.
3. Change two projects, cancel a third edit, and revert one. Verify both season files and the saved list.
4. Check shared glass, water, flame, mirror and art textures on `2C58`, `2EE1`, `302E`, `305D` and `30CA`. The two missing reflection maps on `301C` and `3099` use the convenience store coffee machine's glass resources. The disk writer uses its first display frame in place of a missing vending-machine texture. These are visual fallbacks.
5. Repeat on hardware with Luma game patching enabled. Test in single player outdoors. Check that Revert restores the original project.
6. Check the clock face and hands on `3099` and `2D81` at 0.25×, 1× and 3×. The bottom edge should rest at ground level. Check that `2B08` still floats.
7. Spin the moon (`2B08`) and red shell (`2C90`) on the Tower. Their pivots should stay on the project centre. The audit samples twelve yaw angles and verifies the root position.
8. Check the crown (`285C`), red cap (`280B`), glasses (`28F5`) and umbrella (`27E6`) on the Tower at different sizes. The lowest point should touch the ground and the centre of the horizontal bounds should match the project centre.
9. Choose **Refresh swap** and apply without changing size. Confirm that the same item and scale survive restarting. On a separate unprepared emulator profile, check that the menu refuses edits.

## Release installer

Close Azahar, build the ZIP and run `python tools/test_release.py` on Windows. It extracts the ZIP to a temporary folder and points the installer at a disposable profile. It checks the nine title IDs against Vapecord’s Address.hpp, all nine plugin folders, per-title swap lists, automatic junction creation and conflicting overrides, migrates one file, verifies all 318 slots, rejects repeated installation and checks detection of a missing slot. It reuses the developer's EUR WA dump for every title ID to test installation paths and isolation. This does not verify other regions' assets. It reads the developer's clean dump and leaves the normal emulator profile alone.
