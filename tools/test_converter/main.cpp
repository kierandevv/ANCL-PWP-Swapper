// PC build of the plugin's model converter, for checking it against build_mod.py.
// Usage: convert <item.bcres> <footprint.bin> <project> <scale> <out.bcres> [season.bcres]
#include "features/PWPModel.hpp"

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <filesystem>
#include <iterator>

static std::vector<uint8_t> readAll(const char *path) {
	std::ifstream f(path, std::ios::binary);
	return std::vector<uint8_t>(std::istreambuf_iterator<char>(f), {});
}

static std::filesystem::path romfs;

static bool loadTexture(const std::string &path, std::vector<uint8_t> &bytes) {
	bytes = readAll((romfs / path).string().c_str());
	return !bytes.empty();
}

int main(int argc, char **argv) {
	if (argc != 6 && argc != 7) {
		std::fprintf(stderr, "usage: convert <item.bcres> <footprint.bin> <project> <scale> <out.bcres> [season.bcres]\n");
		return 2;
	}
	std::vector<uint8_t> model = readAll(argv[1]);
	std::vector<uint8_t> footprint = readAll(argv[2]);
	std::vector<uint8_t> season;
	std::string error;
	romfs = std::filesystem::absolute(argv[1]).parent_path().parent_path().parent_path();
	if (!PWPModel::Convert(model, footprint, argv[3], static_cast<float>(std::atof(argv[4])), season, error, loadTexture)) {
		std::fprintf(stderr, "error: %s\n", error.c_str());
		return 1;
	}
	std::ofstream(argv[5], std::ios::binary).write(reinterpret_cast<const char *>(model.data()), model.size());
	if (argc == 7) std::ofstream(argv[6], std::ios::binary).write(reinterpret_cast<const char *>(season.data()), season.size());
	return 0;
}
