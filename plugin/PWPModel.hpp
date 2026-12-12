#pragma once

// Converts a furniture model (.bcres / CGFX) so the game will load it in place of a public
// works project. A C++ port of reference/tools/build_mod.py; it has no 3DS dependencies so
// it can also be built and tested on a PC (tools/test_converter).

#include <cstdint>
#include <string>
#include <vector>

namespace PWPModel {
	using TextureLoader = bool (*)(const std::string &, std::vector<uint8_t> &);
	// model:     the item's Item/Model/<name>.bcres, converted in place
	// footprint: the project's Strc/data/<project>.bin (may be empty: no centring)
	// project:   the project's model name, e.g. "fobj_landmark"
	// Returns false and sets `error` if the model can't be converted.
	bool Convert(std::vector<uint8_t> &model, const std::vector<uint8_t> &footprint,
	             const std::string &project, float scale, std::vector<uint8_t> &season,
	             std::string &error, TextureLoader load = nullptr);
}
