#pragma once

#include <CTRPluginFramework.hpp>

// PWP Swapper: shows a furniture item in place of a public works project.
//
// Apply converts the item's model and writes it where Luma's game patching (LayeredFS) loads
// it instead of the project's model. Refresh once when gameplay resumes.
// Swaps are listed in E:/Vapecord/PWPSwapper.txt and stay until reverted or replaced.
namespace CTRPluginFramework {
	void PWPSwapperMenu(MenuEntry *entry);
	void RefreshPWPSwaps();
}
