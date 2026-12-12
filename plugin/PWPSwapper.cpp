#include "features/PWPSwapper.hpp"
#include "features/PWPModel.hpp"
#include "features/PWPSwapperData.hpp"
#include "core/game_api/Game.hpp"
#include "core/game_api/PlayerClass.hpp"
#include "core/game_api/Item.hpp"
#include "core/HUD.hpp"

#include <3ds.h>
#include <algorithm>
#include <cstring>
#include <cstdio>
#include <map>
#include <vector>

namespace CTRPluginFramework {
	namespace {
		using namespace PWPSwapperData;

		constexpr const char *LEGACY_CONFIG = "E:/Vapecord/PWPSwapper.txt";

		std::string ConfigPath() {
			return Utils::Format("E:/Vapecord/PWPSwapper-%016llX.txt", Process::GetTitleID());
		}
		constexpr const char *ROMFS_DEVICE = "pwprom";
		const float SCALES[] = { 0.25f, 0.5f, 0.75f, 1.0f, 1.25f, 1.5f, 1.75f, 2.0f, 2.25f, 2.5f, 2.75f, 3.0f };
		constexpr int DEFAULT_SCALE_INDEX = 3; // 1.0x

		struct Swap {
			u16 itemId;
			float scale;
			bool rebuild = false;
		};

		// buildingId -> swap
		std::map<u8, Swap> g_swaps;
		bool g_loaded = false;

		// ------------------------------------------------------------------ helpers

		const PWP *FindPWP(u8 buildingId) {
			for (const PWP &p : PWPs)
				if (p.buildingId == buildingId)
					return &p;
			return nullptr;
		}

		const char *ItemModel(u16 itemId) {
			// Earlier slots (wallpaper, flooring and clothing) only contain textures.
			if (itemId < 0x27E6 || itemId < ItemModelFirstId || itemId >= ItemModelFirstId + ItemModelCount)
				return nullptr;
			return ItemModels[itemId - ItemModelFirstId];
		}

		std::string ItemName(u16 itemId) {
			std::string name = Item(itemId, 0).GetName();
			return name.empty() ? Utils::Format("item %04X", itemId) : name;
		}

		// Clearing both screens stops the previous keyboard flickering behind the box.
		bool Prompt(const std::string &message, DialogType type = DialogType::DialogOk) {
			return MessageBox("PWP Swapper", message, type).SetClear(ClearScreen::Both)();
		}

		std::string ScaleText(float scale) {
			return Utils::Format("%.2fx", scale);
		}

		// Luma LayeredFS: luma/titles/<TID>/romfs/... replaces the game's own file.
		std::string LayeredDir(const PWP &p) {
			return Utils::Format("E:/luma/titles/%016llX/romfs/Strc/fobj/%s", Process::GetTitleID(), p.model);
		}

		std::string LayeredFile(const PWP &p) {
			return LayeredDir(p) + "/" + p.model + ".bcres";
		}

		// A project's textures come from Textures/season00.bcres (season09 in winter), not its
		// model file. Every project has both. Both receive the item's texture-only CGFX.
		const char *SEASONS[] = { "season00", "season09" };

		std::string LayeredSeasonFile(const PWP &p, const char *season) {
			return LayeredDir(p) + "/Textures/" + season + ".bcres";
		}

		void CreateDirs(const std::string &path) {
			for (size_t i = 3; i <= path.size(); i++) // skip "E:/"
				if (i == path.size() || path[i] == '/')
					Directory::Create(path.substr(0, i));
		}

		// ------------------------------------------------------------------ game files

		bool MountRomfs() {
			static bool mounted = false;
			if (!mounted)
				mounted = R_SUCCEEDED(romfsMountFromCurrentProcess(ROMFS_DEVICE));
			return mounted;
		}

		bool ReadRomfs(const std::string &path, std::vector<u8> &out) {
			if (!MountRomfs())
				return false;
			std::string full = std::string(ROMFS_DEVICE) + ":/" + path;
			FILE *f = std::fopen(full.c_str(), "rb");
			if (!f)
				return false;
			std::fseek(f, 0, SEEK_END);
			long size = std::ftell(f);
			std::fseek(f, 0, SEEK_SET);
			if (size <= 0 || size > 64 * 1024) { std::fclose(f); return false; }
			out.resize(size);
			bool ok = size > 0 && std::fread(out.data(), 1, size, f) == static_cast<size_t>(size);
			std::fclose(f);
			return ok;
		}

		bool WriteSD(const std::string &path, const std::vector<u8> &data) {
			File file;
			if (File::Open(file, path, File::CREATE | File::WRITE | File::TRUNCATE) != File::SUCCESS)
				return false;
			bool ok = file.Write(data.data(), data.size()) == File::SUCCESS && file.Tell() == data.size();
			return file.Close() == File::SUCCESS && ok;
		}

		// ------------------------------------------------------------------ saved swaps

		bool LoadSwaps() {
			if (g_loaded) return true;
			std::string path = ConfigPath();
			const std::string backup = path + ".bak";
			if (!File::Exists(path) && File::Exists(backup) &&
			    File::Rename(backup, path) != File::SUCCESS) return false;

			// v1.0.x used one list. Only EUR WA had an official Live installer.
			// Hardware can identify old replacements by their title-specific files.
			const bool legacy = !File::Exists(path);
			if (legacy) {
				if (System::IsCitra() && Process::GetTitleID() != 0x0004000000198F00ULL) {
					g_loaded = true;
					return true;
				}
				path = LEGACY_CONFIG;
				if (!File::Exists(path)) path += ".bak";
				if (!File::Exists(path)) {
					g_loaded = true;
					return true;
				}
			}
			File file;
			if (File::Open(file, path, File::READ) != File::SUCCESS)
				return false;
			if (!file.GetSize() || file.GetSize() > 8192) return false;
			std::string text(file.GetSize(), '\0');
			if (file.Read(&text[0], text.size()) != File::SUCCESS || file.Tell() != text.size()) return false;
			file.Close();

			size_t pos = 0;
			while (pos < text.size()) {
				size_t end = text.find('\n', pos);
				std::string line = text.substr(pos, end == std::string::npos ? std::string::npos : end - pos);
				pos = end == std::string::npos ? text.size() : end + 1;
				unsigned building, item;
				float scale;
				if (std::sscanf(line.c_str(), "%x %x %f", &building, &item, &scale) == 3 &&
				    building <= 0xFF && item <= 0xFFFF && ItemModel(item)) {
					const PWP *project = FindPWP(building);
					if (!project || (legacy && File::Exists(LayeredFile(*project)) != 1)) continue;
					for (float valid : SCALES)
						if (valid == scale) g_swaps[building] = { static_cast<u16>(item), scale };
				}
			}
			g_loaded = true;
			return true;
		}

		// Stage the entire list before moving the last good copy out of the way.
		bool CommitList(const std::string &text) {
			const std::string path = ConfigPath(), tmp = path + ".tmp", backup = path + ".bak";
			if (!WriteSD(tmp, std::vector<u8>(text.begin(), text.end()))) return false;
			if (File::Exists(path)) {
				if (File::Exists(backup) && File::Remove(backup) != File::SUCCESS) return false;
				if (File::Rename(path, backup) != File::SUCCESS) return false;
			}
			if (File::Rename(tmp, path) == File::SUCCESS) return true;
			if (File::Exists(backup)) File::Rename(backup, path);
			return false;
		}

		void SaveSwaps() {
			std::string text = "# PWP Swapper: <project building ID> <item ID> <scale>\n";
			for (const auto &s : g_swaps)
				text += Utils::Format("%02X %04X %.2f\n", s.first, s.second.itemId, s.second.scale);
			CreateDirs("E:/Vapecord");
			if (!CommitList(text))
				Prompt("The project files changed, but the swap list could not be saved.");
		}

		// ------------------------------------------------------------------ apply / revert

		// Azahar fixes paths and lengths at boot but reopens the backing file on reads.
		// tools/azahar_live.py prepares these slots before boot. Never truncate a live slot.
		bool IsEmulator() {
			return System::IsCitra();
		}

		std::string LiveRoot() {
			return Utils::Format("E:/Vapecord/PWPLive/%016llX/", Process::GetTitleID());
		}

		bool LiveMode() {
			return IsEmulator() && File::Exists(LiveRoot() + "ready-v1") == 1;
		}

		// Keep the pending refresh across exits from the PWP submenu.
		std::string pendingChange;
		void QueueRefresh(const std::string &done) {
			pendingChange = done;
		}

		// The files a swap replaces: the model and both season texture files.
		std::vector<std::pair<std::string, std::string>> SwapFiles(const PWP &p) {
			std::string dir = std::string("Strc/fobj/") + p.model;
			std::vector<std::pair<std::string, std::string>> files = { { LayeredFile(p), dir + "/" + p.model + ".bcres" } };
			for (const char *season : SEASONS)
				files.push_back({ LayeredSeasonFile(p, season), dir + "/Textures/" + season + ".bcres" });
			return files; // { SD path, game path }
		}

		using Bytes = std::vector<u8>;

		// A full set of before/after buffers exhausts the plugin heap. Stream
		// backups and zero padding with a single buffer outside the menu stack.
		bool CopyLiveFile(const std::string &source, const Bytes *memory,
		                  const std::string &target, size_t capacity, bool backup) {
			alignas(32) static u8 chunk[4096];
			File input, output;
			if (!memory && File::Open(input, source, File::READ) != File::SUCCESS) return false;
			const auto length = memory ? memory->size() : input.GetSize();
			if (length < 28 || length > capacity || (backup && length != capacity)) return false;
			int flags = File::WRITE | File::SYNC;
			if (backup) flags |= File::CREATE | File::TRUNCATE;
			if (File::Open(output, target, flags) != File::SUCCESS ||
			    (!backup && output.GetSize() != capacity)) return false;
			for (size_t pos = 0; pos < capacity; ) {
				size_t n = std::min(sizeof(chunk), capacity - pos);
				size_t used = pos < length ? std::min(n, static_cast<size_t>(length - pos)) : 0;
				if (used) {
					if (memory) std::memcpy(chunk, memory->data() + pos, used);
					else if (input.Read(chunk, used) != File::SUCCESS || input.Tell() != pos + used)
						return false;
				}
				std::memset(chunk + used, 0, n - used);
				if (output.Write(chunk, n) != File::SUCCESS || output.Tell() != pos + n)
					return false;
				pos += n;
			}
			return output.GetSize() == capacity && output.Close() == File::SUCCESS;
		}

		bool UpdateLive(const PWP &p, const Bytes *model, const Bytes *season) {
			const auto paths = SwapFiles(p);
			const size_t capacity[] = {54 * 1024, 44 * 1024, 44 * 1024};
			const Bytes *payload[] = {model, season, season};
			const auto root = LiveRoot();
			std::string backup[3];
			for (size_t i = 0; i < 3; ++i) {
				if (payload[i] && payload[i]->size() > capacity[i]) return false;
				backup[i] = root + Utils::Format("rollback-%u.bin", static_cast<unsigned>(i));
				if (!CopyLiveFile(paths[i].first, nullptr, backup[i], capacity[i], true)) return false;
			}
			for (size_t i = 0; i < 3; ++i) {
				// Revert uses clean copies because the emulator's RomFS may be layered.
				if (CopyLiveFile(root + paths[i].second, payload[i], paths[i].first, capacity[i], false))
					continue;
				bool restored = true;
				for (size_t j = 0; j <= i; ++j)
					if (!CopyLiveFile(backup[j], nullptr, paths[j].first, capacity[j], false))
						restored = false;
				if (!restored) Prompt("Couldn't restore a live file. Stop emulation and repair the slots.");
				return false;
			}
			return true;
		}

		bool ApplySwap(const PWP &p, u16 itemId, float scale) {
			const char *model = ItemModel(itemId);
			std::vector<u8> data, footprint, season;
			if (!model || !ReadRomfs(std::string("Item/Model/") + model + ".bcres", data)) {
				Prompt(Utils::Format("Couldn't read the model for %s.", ItemName(itemId).c_str()));
				return false;
			}
			ReadRomfs(std::string("Strc/data/") + p.model + ".bin", footprint); // optional: centring only

			std::string error;
			if (!PWPModel::Convert(data, footprint, p.model, scale, season, error, ReadRomfs)) {
				Prompt(Utils::Format("%s can't be used as a project:\n%s", ItemName(itemId).c_str(), error.c_str()));
				return false;
			}

			bool written;
			if (IsEmulator()) written = UpdateLive(p, &data, &season);
			else {
				CreateDirs(LayeredDir(p) + "/Textures");
				written = WriteSD(LayeredFile(p), data);
				for (const char *name : SEASONS)
					written = written && WriteSD(LayeredSeasonFile(p, name), season);
			}
			if (!written) {
				Prompt("Couldn't write the model to the SD card.");
				return false;
			}

			g_swaps[p.buildingId] = { itemId, scale };
			SaveSwaps();
			QueueRefresh(Utils::Format("%s is now %s (%s)", p.name, ItemName(itemId).c_str(), ScaleText(scale).c_str()));
			return true;
		}

		void RevertSwap(const PWP &p) {
			if (IsEmulator()) {
				if (!UpdateLive(p, nullptr, nullptr)) {
					Prompt("Couldn't restore the original live files.");
					return;
				}
			}
			else for (const auto &f : SwapFiles(p)) {
				if (!File::Exists(f.first))
					continue;
				if (File::Remove(f.first) != File::SUCCESS) {
					Prompt("Couldn't restore all project files. Please retry Revert.");
					return;
				}
			}
			g_swaps.erase(p.buildingId);
			SaveSwaps();
			QueueRefresh(Utils::Format("%s reverted", p.name));
		}

		// ------------------------------------------------------------------ menu steps

		bool ValidItemId(const void *input, std::string &error) {
			u16 id = *static_cast<const u16 *>(input);
			if (!ItemModel(id)) {
				error = "Use a 3D item ID (27E6-30CB). Texture-only items cannot be swapped.";
				return false;
			}
			return true;
		}

		bool AskItem(const PWP &p, u16 &itemId) {
			Keyboard kb(Utils::Format("%s\n\nEnter the item ID to show instead,\ne.g. 2C94 = Master Sword, 2C9D = big festive tree.", p.name));
			kb.IsHexadecimal(true);
			kb.SetMaxLength(4);
			kb.SetCompareCallback(ValidItemId);
			// Empty for a new swap; "Change item" starts from the item shown now.
			u16 id = itemId;
			if ((itemId ? kb.Open(id, itemId) : kb.Open(id)) < 0)
				return false;
			if (!Prompt(Utils::Format("Use %s (%04X)?", ItemName(id).c_str(), id), DialogType::DialogYesNo))
				return false;
			itemId = id;
			return true;
		}

		bool AskScale(const PWP &p, u16 itemId, float &scale, bool confirmedItem = false) {
			std::vector<std::string> options;
			int current = DEFAULT_SCALE_INDEX;
			for (int i = 0; i < static_cast<int>(sizeof(SCALES) / sizeof(SCALES[0])); i++) {
				options.push_back(ScaleText(SCALES[i]));
				if (SCALES[i] == scale)
					current = i;
			}
			std::string title = Utils::Format("%s -> %s\n\nChoose a size.", p.name, ItemName(itemId).c_str());
			if (confirmedItem) title += " B keeps " + ScaleText(scale) + ".";
			Keyboard kb(title, options);
			kb.ChangeSelectedEntry(current);
			int choice = kb.Open();
			if (choice < 0)
				return false;
			scale = SCALES[choice];
			return true;
		}

		using Choices = std::map<u8, Swap>;

		void EditProject(const PWP &p, Choices &choices) {
			auto it = choices.find(p.buildingId);
			bool swapped = it != choices.end();
			u16 itemId = swapped ? it->second.itemId : 0;
			float scale = swapped ? it->second.scale : SCALES[DEFAULT_SCALE_INDEX];

			if (swapped) {
				Keyboard kb(Utils::Format("%s -> %s (%s)", p.name, ItemName(itemId).c_str(), ScaleText(scale).c_str()),
				            { "Change item", "Change size", "Revert to the project", "Refresh swap" });
				switch (kb.Open()) {
					case 0:
						if (!AskItem(p, itemId)) return;
						// The item is already confirmed. B declines only the size change.
						AskScale(p, itemId, scale, true);
						break;
					case 1:
						if (!AskScale(p, itemId, scale)) return;
						break;
					case 2:
						choices.erase(it);
						return;
					case 3:
						it->second.rebuild = true;
						return;
					default:
						return;
				}
			}
			else {
				if (!AskItem(p, itemId)) return;
				AskScale(p, itemId, scale, true);
			}
			choices[p.buildingId] = {itemId, scale};
		}

		bool Changed(const Choices &choices, u8 id) {
			auto before = g_swaps.find(id);
			auto after = choices.find(id);
			if (after == choices.end()) return before != g_swaps.end();
			return after->second.rebuild || before == g_swaps.end() || before->second.itemId != after->second.itemId ||
			       before->second.scale != after->second.scale;
		}
	}

	// CTRPF runs menu callbacks only while the full plugin menu is closed.
	// Unlike OnClosing, this also covers backing out with B.
	void RefreshPWPSwaps() {
		if (pendingChange.empty()) return;
		if (!PlayerClass::GetInstance()->IsLoaded() || Game::GetRoom() != 0 ||
		    Game::GetOnlinePlayerCount()) {
			pendingChange.clear();
			HUD::Notify("PWP changes saved. Return to town to see them.", Color::Green);
			return;
		}
		if (Game::IsRoomLoading() || Game::IsGameSaving()) return;
		std::string done;
		done.swap(pendingChange);
		Game::ReloadRoom();
		HUD::Notify(done, Color::Green);
	}

	void PWPSwapperMenu(MenuEntry *entry) {
		if (IsEmulator() && !LiveMode()) {
			Prompt("Close Azahar and run the Live setup in INSTALL.txt first. No files changed.");
			return;
		}
		if (!LoadSwaps()) {
			Prompt("Couldn't read the swap list for this title. Check the SD card before editing.");
			return;
		}
		// Keep only IDs and scales while editing. No intermediate model is installed.
		Choices choices = g_swaps;
		int selected = 0;
		while (true) {
			std::vector<std::string> options;
			bool edited = false;
			for (const PWP &p : PWPs) {
				auto it = choices.find(p.buildingId);
				bool changed = Changed(choices, p.buildingId);
				edited |= changed;
				std::string row = changed ? "* " : "";
				row += p.name;
				if (it != choices.end())
					row += Utils::Format(" -> %s %s", ItemName(it->second.itemId).c_str(), ScaleText(it->second.scale).c_str());
				else if (changed) row += " -> Original";
				options.push_back(row);
			}
			std::string title = LiveMode() ? "PWP Swapper - Live" : "PWP Swapper";
			Keyboard kb(title + (edited ? "\n\nB applies starred changes and exits." :
			                     "\n\nChoose a project."), options);
			kb.ChangeSelectedEntry(selected);
			int choice = kb.Open();
			if (choice == -1) break;
			if (choice < 0) return;
			selected = choice;
			EditProject(PWPs[choice], choices);
		}
		// The list keyboard has been destroyed, leaving room for conversion.
		for (const PWP &p : PWPs) {
			if (!Changed(choices, p.buildingId)) continue;
			if (IsEmulator() && !LiveMode()) {
				Prompt("Live files unavailable. Check the SD card.");
				return;
			}
			auto it = choices.find(p.buildingId);
			if (it == choices.end()) RevertSwap(p);
			else ApplySwap(p, it->second.itemId, it->second.scale);
		}
	}
}
