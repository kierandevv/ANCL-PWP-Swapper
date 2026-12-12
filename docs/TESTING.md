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

The older comparison checks a different set of 2,519 files named `int_*` or `rmk_*`, including files outside the menu table. The pose test checks resting world coordinates. It skips unsupported shapes such as smooth skinning. Animation playback, lighting, placement and GPU rendering require in-game checks.

## In-game regression checks

1. Swap Tower to each example in the README. Look for missing textures and detached parts, especially at 0.25× and 3×.
2. Resize the tree to 2× and change it to the Master Sword without leaving the project list. Press B to keep 2×, then B to apply. Close Vapecord. Check the sword appears and persists after restarting.
3. Change two projects, cancel a third edit, and revert one. Verify both season files and the saved list.
4. Check shared glass, water, flame, mirror and art textures on `2C58`, `2EE1`, `302E`, `305D` and `30CA`. The two missing reflection maps on `301C` and `3099` use the convenience store coffee machine's glass resources. The disk writer uses its first display frame in place of a missing vending-machine texture. These are visual fallbacks.
5. Repeat on hardware with Luma game patching enabled. Test in single player outdoors. Check that Revert restores the original project.
