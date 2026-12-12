#include "features/PWPModel.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <map>

// Based on reference/tools/build_mod.py, with separate seasonal textures and bone transforms.

namespace PWPModel {
	namespace {
		using Bytes = std::vector<uint8_t>;

		constexpr double TILE = 32.0;     // model units per town tile
		constexpr int ORIGIN_TILE = 7;    // a structure's origin sits on tile (7, 7) of its 16x16 grid
		const std::string FIELD_LUT_SET = "Lut_fieldobj";
		std::string lutReplacement(const std::string &name);

		// The plugin is built without C++ exceptions, so errors are recorded here instead: the
		// first failure keeps its message, out-of-range reads return 0, writes are dropped, and
		// every loop stops once `bad` is set.
		struct Cgfx {
			Bytes &d;
			bool bad = false;
			std::string err;


			size_t imagStart = 0;

			void findDataAreas() {
				if (size() < 0x9C || u16(6) != 20 || u32(12) != size() ||
				    std::memcmp(&d[20], "DATA", 4) || u32(24) > size() - 28) {
					fail("invalid CGFX header"); return;
				}
				imagStart = 20 + u32(24);
				if (std::memcmp(&d[imagStart], "IMAG", 4) || u32(imagStart + 4) != size() - imagStart)
					fail("invalid IMAG block");
			}

			void fail(const std::string &msg) {
				if (!bad) { bad = true; err = msg; }
			}

			size_t size() const { return d.size(); }

			bool need(size_t o, size_t n) {
				if (o > d.size() || n > d.size() - o) {
					fail("model file is truncated or not CGFX");
					return false;
				}
				return true;
			}
			uint32_t u32(size_t o) { uint32_t v = 0; if (need(o, 4)) std::memcpy(&v, &d[o], 4); return v; }
			int32_t i32(size_t o) { return static_cast<int32_t>(u32(o)); }
			uint16_t u16(size_t o) { uint16_t v = 0; if (need(o, 2)) std::memcpy(&v, &d[o], 2); return v; }
			float f32(size_t o) { float v = 0; if (need(o, 4)) std::memcpy(&v, &d[o], 4); return v; }
			void put32(size_t o, uint32_t v) { if (need(o, 4)) std::memcpy(&d[o], &v, 4); }
			void putf(size_t o, float v) { if (need(o, 4)) std::memcpy(&d[o], &v, 4); }

			// Self-relative pointer stored at `o`.
			size_t ptr(size_t o) { return static_cast<size_t>(static_cast<int64_t>(o) + i32(o)); }

			std::string cstr(size_t o) {
				if (!need(o, 1)) return "";
				size_t e = o;
				while (e < d.size() && d[e]) e++;
				return std::string(reinterpret_cast<const char *>(&d[o]), e - o);
			}

			// Like Python bytes.find: first index >= from, or -1.
			long find(const std::string &s, size_t from) const {
				if (from > d.size()) return -1;
				auto end = d.begin() + (imagStart ? imagStart : d.size());
				if (d.begin() + from >= end) return -1;
				auto it = std::search(d.begin() + from, end, s.begin(), s.end());
				return it == end ? -1 : static_cast<long>(it - d.begin());
			}

			// The retired texture dictionary and descriptors provide two separate
			// ranges for names. No vertex, index or image offsets need to change.
			std::vector<std::pair<size_t, size_t>> pool;
			std::map<std::string, size_t> placed;

			long takeFromPool(size_t n) {
				for (auto &r : pool) {
					if (r.second - r.first >= n) {
						long at = static_cast<long>(r.first);
						r.first += n;
						return at;
					}
				}
				return -1;
			}

			void writeName(long dst, const std::string &now) {
				std::memcpy(&d[dst], now.data(), now.size());
				d[dst + now.size()] = 0;
				placed[now] = dst;
			}

			void linkName(size_t field, const std::string &name) {
				if (!placed.count(name)) {
					long at = takeFromPool(name.size() + 1);
					if (at < 0) { fail("no space for lighting names"); return; }
					writeName(at, name);
				}
				put32(field, placed[name] - field);
			}

			// A LUT binding has a type word followed by the table and sampler names.
			// Arbitrary words can also point at those names by coincidence, including
			// vertex attribute formats. Only update the two fields as a pair.
			void outdoorLighting() {
				for (size_t q = 4; !bad && q + 8 <= imagStart; q += 4) {
					if (u32(q - 4) != 0x40000000) continue;
					size_t table = ptr(q), sampler = ptr(q + 4);
					if (table >= imagStart || sampler >= imagStart ||
					    imagStart - table < 4 || imagStart - sampler < 3 ||
					    std::memcmp(&d[table], "Lut_", 4) || std::memcmp(&d[sampler], "lu_", 3)) continue;
					linkName(q, FIELD_LUT_SET);
					linkName(q + 4, lutReplacement(cstr(sampler)));
				}
			}

			// Split the texture resources out like a native field object. Keep the Patricia
			// nodes and image descriptors intact, rebuilding only their relative pointers.
			// The source IMAG never moves, including vertex and index buffers.
			// Insert a leaf into the CGFX Patricia tree without reordering existing
			// entries (material animations can use their numeric indices).
			void insertTexture(size_t dict, const std::vector<std::string> &names, size_t index) {
				auto node = [&](size_t id) { return dict + 12 + id * 16; };
				auto bit = [](const std::string &key, uint32_t b) {
					return b / 8 < key.size() && ((key[b / 8] >> (b % 8)) & 1);
				};
				const auto &key = names[index];
				auto branch = [&](size_t id) {
					return node(id) + 4 + (id && bit(key, u32(node(id))) ? 2 : 0);
				};
				auto parentOf = [&](int64_t limit) {
					size_t parent = 0;
					for (size_t step = 0; step <= index; ++step) {
						size_t child = u16(branch(parent));
						if (child > index) break;
						uint32_t b = u32(node(child));
						if (b >= u32(node(parent)) || b <= limit) return parent;
						parent = child;
					}
					fail("invalid texture lookup tree"); return size_t(0);
				};
				size_t leaf = u16(branch(parentOf(-1)));
				if (bad) return;
				const std::string other = leaf ? names[leaf - 1] : "";
				uint32_t b = 8 * std::max(key.size(), other.size());
				while (b && bit(key, b - 1) == bit(other, b - 1)) --b;
				if (!b) { fail("duplicate texture"); return; }
				--b;
				size_t link = branch(parentOf(b));
				if (bad) return;
				uint16_t child = u16(link), id = index + 1;
				put32(node(id), b);
				put32(node(id) + 4, bit(key, b) ? child | (uint32_t(id) << 16)
				                                : id | (uint32_t(child) << 16));
				std::memcpy(&d[link], &id, 2);
			}

			void splitTextures(Bytes &season, TextureLoader load) {
				const size_t header = 0x9C, record = 0x5C;
				const size_t count = u32(0x24), dict = ptr(0x28);
				if (!count) { fail("no embedded textures"); return; }
				if (u16(6) != 20 || u32(16) != 2 || imagStart != 20 + u32(24) ||
				    count > size() / record || dict < header || !need(dict, 28 + count * 16) ||
				    u32(dict + 8) != count || u32(dict + 4) != 28 + count * 16) {
					fail("unsupported texture dictionary"); return;
				}
				const size_t dictSize = u32(dict + 4);
				const size_t first = ptr(dict + 40);
				if (first < dict + dictSize || !need(first, count * record) ||
				    first + count * record > imagStart) { fail("invalid texture table"); return; }
				size_t strings = header + dictSize + count * record;
				size_t pixels = 0;
				std::vector<std::string> names;
				for (size_t i = 0; i < count; ++i) {
					size_t t = first + i * record;
					size_t raw = ptr(t + 72), n = u32(t + 68);
					if (ptr(dict + 40 + i * 16) != t || u32(t) != 0x20000011 ||
					    u32(t + 16) || ptr(t + 56) != t + 60 || raw < imagStart + 8 ||
					    !n || !need(raw, n) || pixels > size() || strings > size()) {
						fail("unsupported texture layout"); return;
					}
					names.push_back(cstr(ptr(t + 12)));
					if (bad || names.back().empty() || names.back() != cstr(ptr(dict + 36 + i * 16))) {
						fail("invalid texture name"); return;
					}
					strings += names.back().size() + 1;
					pixels += (n + 127) & ~size_t(127);
				}
				// Indoor objects can borrow e.g. glass and flames from FtrCommon.
				// Load that file only for models actually missing a material texture.
				// Both missing reflection maps occur alongside gl. The convenience
				// store coffee machine embeds the same gl as FtrCommon plus ge.
				bool needsReflection = false;
				long ref = 0;
				while ((ref = find("TXOB", ref + 1)) >= 0) {
					if (ref < 4 || u32(ref - 4) != 0x20000004) continue;
					auto key = cstr(ptr(ref + 20));
					if (bad) return;
					if (key == "ge" && std::find(names.begin(), names.end(), key) == names.end())
						needsReflection = true;
					// The disk writer's inactive screen links to an absent vending
					// machine texture. Use its own first display frame at rest.
					if (key == "rmk_oth_drinkmachine.2") {
						auto frame = std::find(names.begin(), names.end(), "int_oth_diskwriter_1.0");
						if (frame != names.end()) {
							size_t str = ptr(dict + 36 + 16 * (frame - names.begin()));
							put32(ref + 20, str - (ref + 20));
						}
					}
				}
				Bytes common;
				Cgfx shared{common};
				std::vector<size_t> extra;
				long magic = 0;
				while (load && (magic = find("TXOB", magic + 1)) >= 0) {
					if (magic < 4 || u32(magic - 4) != 0x20000004) continue;
					auto wanted = cstr(ptr(magic + 20));
					if (bad) return;
					if (std::find(names.begin(), names.end(), wanted) != names.end()) continue;
					if (common.empty()) {
						const char *path = needsReflection ? "Item/Model/int_cvn_coffee.bcres" : "Ftr/Common/FtrCommon.bcres";
						if (!load(path, common)) { fail("missing shared furniture textures"); return; }
						shared.findDataAreas();
						if (shared.bad || shared.u32(36) > 256) { fail("invalid shared textures"); return; }
					}
					for (size_t j = 0; j < shared.u32(36) && !shared.bad; ++j) {
						size_t t = shared.ptr(shared.ptr(40) + 40 + 16 * j);
						if (!shared.need(t, record) || shared.cstr(shared.ptr(t + 12)) != wanted) continue;
						size_t n = shared.u32(t + 68), image = shared.ptr(t + 72);
						if (shared.u32(t) != 0x20000011 || shared.u32(t + 16) ||
						    shared.ptr(t + 56) != t + 60 || !n || image < shared.imagStart + 8 ||
						    !shared.need(image, n)) { fail("unsupported shared texture"); return; }
						extra.push_back(t);
						names.push_back(wanted);
						strings += 16 + record + wanted.size() + 1;
						pixels += (n + 127) & ~size_t(127);
						break;
					}
					if (shared.bad) { fail("invalid shared texture"); return; }
				}
				size_t raw = (strings + 8 + 127) & ~size_t(127);
				season.assign(raw + pixels, 0);
				Cgfx out{season};
				std::memcpy(season.data(), d.data(), 28);
				out.put32(12, season.size());
				out.put32(24, raw - 8 - 20);
				out.put32(36, names.size());
				out.put32(40, header - 40);
				std::memcpy(&season[header], &d[dict], dictSize);
				std::memcpy(&season[raw - 8], "IMAG", 4);
				out.put32(raw - 4, pixels + 8);
				size_t tableSize = dictSize + 16 * extra.size();
				out.put32(header + 4, tableSize);
				out.put32(header + 8, names.size());
				size_t name = header + tableSize + names.size() * record;
				for (size_t i = 0; i < names.size(); ++i) {
					if (i >= count) out.insertTexture(header, names, i);
					if (out.bad) { fail(out.err); return; }
					size_t entry = header + 36 + i * 16;
					Cgfx &source = i < count ? *this : shared;
					size_t src = i < count ? first + record * i : extra[i - count];
					size_t dst = header + tableSize + record * i;
					size_t n = source.u32(src + 68);
					std::memcpy(&season[dst], &source.d[src], record);
					std::memcpy(&season[name], names[i].c_str(), names[i].size() + 1);
					std::memcpy(&season[raw], &source.d[source.ptr(src + 72)], n);
					out.put32(entry, name - entry);
					out.put32(entry + 4, dst - entry - 4);
					out.put32(dst + 12, name - dst - 12);
					out.put32(dst + 72, raw - dst - 72);
					raw += (n + 127) & ~size_t(127);
					name += names[i].size() + 1;
				}
				put32(36, 0);
				put32(40, 0);
				for (auto range : {std::make_pair(dict, dictSize), std::make_pair(first, count * record)}) {
					std::memset(&d[range.first], 0, range.second);
					pool.push_back({range.first, range.first + range.second});
				}
			}

			// Only rename the model and matching animation resources. A material can
			// reference the very same string and must still resolve in the season file.
			void renameModel(const std::string &old, const std::string &now) {
				long dst = takeFromPool(now.size() + 1);
				if (dst < 0) { fail("project name too long"); return; }
				writeName(dst, now);
				for (int section : {0, 9, 10}) {
					size_t slot = 28 + section * 8;
					if (u32(slot) != 1) continue;
					size_t entry = ptr(slot + 4) + 36;
					if (cstr(ptr(entry)) != old) continue;
					size_t field = ptr(entry + 4) + (section == 0 ? 12 : 8);
					put32(entry, dst - entry);
					put32(field, dst - field);
				}
			}

			// Names in a CGFX DATA dictionary (0 = models, 1 = textures).
			std::vector<std::string> dictNames(int section) {
				size_t data = u16(6);
				size_t slot = data + 8 + section * 8;
				if (!u32(slot)) return {};
				if (u32(slot) != 1) { fail("expected exactly 1 model in the file"); return {}; }
				size_t dct = ptr(slot + 4);
				if (!need(dct, 44) || u32(dct + 8) != 1 || !need(ptr(dct + 40), 16)) {
					fail("invalid model dictionary"); return {};
				}
				std::vector<std::string> out;
				for (uint32_t e = 0; e < u32(dct + 8) && !bad; e++)
					out.push_back(cstr(ptr(dct + 0x1C + e * 0x10 + 8)));
				return out;
			}

		};

		uint32_t refBit(const std::string &name) {
			uint8_t last = static_cast<uint8_t>(name.back());
			int bits = 0;
			while (last) { bits++; last >>= 1; }
			return static_cast<uint32_t>((name.size() - 1) * 8 + bits - 1);
		}

		std::string lutReplacement(const std::string &name) {
			if (name.find("rim2") != std::string::npos) return "lu_fieldobj_rim2";
			if (name.find("rim") != std::string::npos) return "lu_fieldobj_rim1";
			if (name.find("frn") != std::string::npos) return "lu_fieldobj_frn1";
			return "lu_fieldobj_spc1";
		}

		// Model offset that centres an origin-centred model on the project's tile footprint.
		void footprintOffset(const Bytes &fp, double out[3]) {
			out[0] = out[1] = out[2] = 0.0;
			double sx = 0, sz = 0;
			int n = 0;
			for (int u = 0; u < 256; u++) {
				size_t o = u * 10;
				if (o + 8 > fp.size()) break;
				bool used = false;
				for (int k = 0; k < 8; k += 2)
					used |= (fp[o + k] | (fp[o + k + 1] << 8)) != 0;
				if (used) { sx += u % 16; sz += u / 16; n++; }
			}
			if (!n) return;
			out[0] = (sx / n - ORIGIN_TILE) * TILE;
			out[2] = (sz / n - ORIGIN_TILE) * TILE;
		}

		bool knownFormat(uint32_t fmt) {
			return fmt == 0x1400 || fmt == 0x1401 || fmt == 0x1402 || fmt == 0x1406; // byte, ubyte, short, float
		}

		// ---------------------------------------------------------------- skeletons
		// Beyond build_mod.py. In a model with a skeleton each vertex sits in its bone's own
		// space (rigid skinning) or is mapped through the bones (smooth skinning). Adding the
		// centring offset to a shape's PositionOffset then moves each part along its own bone's
		// axes, so multi-part furniture (e.g. the GameCube drawer) falls apart. For those models
		// the offset goes on the root bones instead, and the scale is applied to vertices *and*
		// every bone's translation, which gives world' = scale * world + offset for every bone
		// whatever its rotation, parent scale or segment-scale-compensate setting.

		constexpr uint32_t SKELETON_TYPE = 0x02000000;
		constexpr uint32_t BONE_IS_IDENTITY = 1 << 0;
		constexpr uint32_t BONE_IS_TRANSLATE_ZERO = 1 << 1;

		// Bone layout: +0x04 flags, +0x0C parent index (-1 = root), +0x38 translation,
		// +0x44 local 3x4, +0x74 world 3x4, +0xA4 inverse world 3x4 (row-major, translation in
		// elements 3, 7 and 11).
		std::vector<size_t> skeletonBones(Cgfx &g) {
			long i = 0;
			while ((i = g.find("SOBJ", i + 1)) >= 0) {
				if (i < 4 || g.u32(i - 4) != SKELETON_TYPE) continue;
				size_t sk = i - 4;
				size_t dct = g.ptr(sk + 0x1C);
				std::vector<size_t> bones;
				for (uint32_t e = 0; e < g.u32(dct + 8) && !g.bad; e++)
					bones.push_back(g.ptr(dct + 0x1C + e * 0x10 + 0xC));
				return bones;
			}
			return {};
		}

		// Even an identity root can rotate at runtime (moon, red shell, etc.).
		// Translating the vertices instead of the pivot makes them orbit it.
		bool needsBoneTransform(Cgfx &g, const std::vector<size_t> &bones) {
			if (bones.empty()) return false;
			return bones.size() > 1 || g.u32(28 + 9 * 8) || !(g.u32(bones[0] + 4) & BONE_IS_IDENTITY);
		}

		enum class Mount { Default, Head, Umbrella };

		Mount mountFor(const std::string &model) {
			if (model.rfind("umb_", 0) == 0) return Mount::Umbrella;
			if (model.rfind("cap_", 0) == 0 || model.rfind("hlmt_", 0) == 0 ||
			    model.rfind("acc_", 0) == 0) return Mount::Head;
			return Mount::Default;
		}

		struct Bounds {
			double low[3] = { 1e30, 1e30, 1e30 };
			double high[3] = { -1e30, -1e30, -1e30 };
			void add(const double point[3]) {
				for (int i = 0; i < 3; ++i) {
					low[i] = std::min(low[i], point[i]);
					high[i] = std::max(high[i], point[i]);
				}
			}
		};

		// Head attachments use X up, umbrellas Z up. Rotate the entire rigid
		// hierarchy once so child translations and normals keep their relationship.
		void standSkeleton(Cgfx &g, const std::vector<size_t> &bones, Mount mount) {
			if (mount == Mount::Umbrella) {
				// A one-frame player grip pose would overwrite the upright root.
				g.put32(28 + 9 * 8, 0);
				g.put32(32 + 9 * 8, 0);
			}
			const bool head = mount == Mount::Head;
			const float halfPi = 1.57079632679f;
			for (size_t b : bones) {
				if (!g.need(b, 0xD4)) return;
				if (g.i32(b + 12) < 0) {
					if (!(g.u32(b + 4) & BONE_IS_IDENTITY)) {
						g.fail("unsupported attachment root"); return;
					}
					g.put32(b + 4, g.u32(b + 4) & ~(BONE_IS_IDENTITY | (1u << 2)));
					g.putf(b + (head ? 0x34 : 0x2C), head ? halfPi : -halfPi);
				}
				for (size_t matrix : {size_t(0x44), size_t(0x74)}) {
					if (matrix == 0x44 && g.i32(b + 12) >= 0) continue;
					for (size_t col = 0; col < 4; ++col) {
						size_t a = b + matrix + 4 * col + (head ? 0 : 16);
						float first = g.f32(a), second = g.f32(a + 16);
						g.putf(a, head ? -second : second);
						g.putf(a + 16, head ? first : -first);
					}
				}
			}
		}

		// Unrigged headwear stores positions as floats or signed packed values.
		// Rotate normals too, preserving their scales and the original winding.
		void standAttribute(Cgfx &g, size_t attr, size_t raw, size_t size, size_t stride) {
			uint32_t fmt = g.u32(attr + 0x24);
			size_t width = fmt == 0x1406 ? 4 : fmt == 0x1402 ? 2 : 1;
			size_t off = g.u32(attr + 0x30);
			if ((fmt != 0x1406 && fmt != 0x1402 && fmt != 0x1400) ||
			    g.u32(attr + 0x28) != 3 || stride < 3 * width || off > stride - 3 * width ||
			    size % stride || raw < g.imagStart + 8 || !g.need(raw, size)) {
				g.fail("invalid attachment attribute"); return;
			}
			for (size_t q = raw + off; q < raw + size; q += stride) {
				if (width == 4) {
					float x = g.f32(q);
					g.putf(q, -g.f32(q + 4));
					g.putf(q + 4, x);
				} else if (width == 2) {
					int16_t x = static_cast<int16_t>(g.u16(q));
					int16_t y = static_cast<int16_t>(g.u16(q + 2));
					int16_t neg = y == INT16_MIN ? INT16_MAX : -y;
					std::memcpy(&g.d[q], &neg, 2);
					std::memcpy(&g.d[q + 2], &x, 2);
				} else {
					uint8_t x = g.d[q];
					int8_t y = static_cast<int8_t>(g.d[q + 1]);
					g.d[q] = y == INT8_MIN ? INT8_MAX : -y;
					g.d[q + 1] = x;
				}
			}
		}

		void transformBones(Cgfx &g, const std::vector<size_t> &bones, double scale, const double offset[3]) {
			for (size_t b : bones) {
				if (g.bad) return;
				bool root = g.i32(b + 0x0C) < 0;
				bool moved = false;
				for (int c = 0; c < 3; c++) {
					double add = root ? offset[c] : 0.0;
					double t = g.f32(b + 0x38 + 4 * c) * scale + add;
					g.putf(b + 0x38 + 4 * c, static_cast<float>(t));
					moved |= t != 0.0;
					size_t row = 4 * (4 * c + 3); // translation element of row c
					g.putf(b + 0x44 + row, static_cast<float>(g.f32(b + 0x44 + row) * scale + add));
					g.putf(b + 0x74 + row, static_cast<float>(g.f32(b + 0x74 + row) * scale + offset[c]));
					g.putf(b + 0xA4 + row, static_cast<float>(g.f32(b + 0xA4 + row) * scale));
				}
				if (moved) // the game skips work for bones flagged as not moved
					g.put32(b + 4, g.u32(b + 4) & ~(BONE_IS_IDENTITY | BONE_IS_TRANSLATE_ZERO));
			}
		}

		double component(Cgfx &g, size_t at, uint32_t fmt) {
			if (fmt == 0x1406) return g.f32(at);
			if (fmt == 0x1402) return static_cast<int16_t>(g.u16(at));
			if (!g.need(at, 1)) return 0;
			return fmt == 0x1400 ? static_cast<int8_t>(g.d[at]) : g.d[at];
		}

		// Rigid vertices start in bone space. Stored world matrices are often
		// placeholders, so walk the local transforms up to the root.
		double jointHeight(Cgfx &g, const std::vector<size_t> &bones, uint32_t joint,
		                   const double source[3], bool smooth, Bounds *bounds) {
			if (joint >= bones.size()) { g.fail("invalid bone index"); return 0; }
			double point[3];
			if (smooth) {
				// Smooth vertices start in bind space. Each weighted joint needs
				// its own inverse bind before applying the current pose.
				for (int row = 0; row < 3; ++row) {
					size_t m = bones[joint] + 0xA4 + 16 * row;
					point[row] = g.f32(m) * source[0] + g.f32(m + 4) * source[1] +
					             g.f32(m + 8) * source[2] + g.f32(m + 12);
				}
			} else std::copy(source, source + 3, point);
			int32_t index = joint;
			for (size_t depth = 0; index >= 0; ++depth) {
				if (depth >= bones.size() || static_cast<size_t>(index) >= bones.size()) {
					g.fail("invalid bone hierarchy"); return 0;
				}
				size_t b = bones[index];
				double next[3];
				for (int row = 0; row < 3; ++row) {
					size_t m = b + 0x44 + 16 * row;
					next[row] = g.f32(m) * point[0] + g.f32(m + 4) * point[1] +
					            g.f32(m + 8) * point[2] + g.f32(m + 12);
				}
				std::copy(next, next + 3, point);
				index = g.i32(b + 0x0C);
			}
			if (bounds) bounds->add(point);
			return point[1];
		}

		// Measure the original pose before scaling each buffer. A single minimum
		// across all shapes keeps clock hands, drawers and other parts together.
		void scaleVertices(Cgfx &g, double scale, const std::vector<size_t> &bones, double &bottom, Bounds *bounds = nullptr) {
			long i = 0;
			while (!g.bad && (i = g.find("SOBJ", i + 1)) >= 0) {
				if (i < 4 || g.u32(i - 4) != 0x10000001) continue; // separate-data shapes only
				size_t s = i - 4;
				if (g.u32(s + 0x2C) != 1) { g.fail("unsupported submesh layout"); return; }
				size_t sm = g.ptr(g.ptr(s + 0x30));
				uint32_t skin = g.u32(sm + 8), count = g.u32(sm);
				size_t palette = g.ptr(sm + 4);
				bool skinned = !bones.empty();
				if (bounds && !skinned) {
					float x = g.f32(s + 0x20);
					g.putf(s + 0x20, -g.f32(s + 0x24));
					g.putf(s + 0x24, x);
				}
				if (skinned && (!count || count > bones.size() || !g.need(palette, 4 * count))) {
					g.fail("invalid bone palette"); return;
				}
				size_t vlist = g.ptr(s + 0x3C);
				for (uint32_t b = 0; b < g.u32(s + 0x38) && !g.bad; b++) {
					size_t v = g.ptr(vlist + 4 * b);
					// Beyond build_mod.py: other entry types are constant attributes (e.g. a fixed
					// colour) with no per-vertex positions, so there's nothing to scale.
					if (g.u32(v) != 0x40000002) continue;
					size_t size = g.u32(v + 0x14), raw = g.ptr(v + 0x18), stride = g.u32(v + 0x24);
					size_t alist = g.ptr(v + 0x2C);
					for (uint32_t a = 0; a < g.u32(v + 0x28) && !g.bad; a++) {
						size_t at = g.ptr(alist + 4 * a);
						uint32_t usage = g.u32(at + 4), fmt = g.u32(at + 0x24), n = g.u32(at + 0x28);
						if (bounds && !skinned && (usage == 0 || usage == 1)) {
							standAttribute(g, at, raw, size, stride);
							if (g.bad) return;
						}
						if (usage != 0) continue; // 0 = position
						if (!knownFormat(fmt)) { g.fail("unsupported vertex attribute format"); return; }
						if (n != 3) { g.fail("position attribute isn't xyz"); return; }
						size_t width = fmt == 0x1406 ? 12 : fmt == 0x1402 ? 6 : 3;
						if (!stride || size % stride || raw < g.imagStart + 8 || !g.need(raw, size) ||
						    stride < width || g.u32(at + 0x30) > stride - width) {
							g.fail("invalid position buffer"); return;
						}
						size_t boneOffset = 0, weightOffset = 0, influences = 1;
						if (skinned && count > 1) {
							size_t indices = 0, weights = 0;
							for (uint32_t j = 0; j < g.u32(v + 0x28) && !g.bad; ++j) {
								size_t attr = g.ptr(alist + 4 * j);
								uint32_t kind = g.u32(attr + 4);
								if (kind != 7 && kind != 8) continue;
								uint32_t type = g.u32(attr + 0x24), lanes = g.u32(attr + 0x28);
								size_t off = g.u32(attr + 0x30);
								if ((type != 0x1401 && !(kind == 7 && type == 0x1400)) ||
								    !lanes || lanes > 4 || lanes > stride || off > stride - lanes) {
									g.fail("invalid skinning attribute"); return;
								}
								if (kind == 7) { indices = lanes; boneOffset = off; }
								else { weights = lanes; weightOffset = off; }
							}
							if (!indices || (indices > 1 && (skin != 2 || weights != indices))) {
								g.fail("invalid skinning layout"); return;
							}
							influences = indices;
						}
						const size_t step = width / 3, pos = g.u32(at + 0x30);
						const double factor = g.f32(at + 0x2C);
						for (size_t q = raw; q < raw + size && !g.bad; q += stride) {
							double point[3] = {};
							for (int c = 0; c < 3; ++c) {
								if (!bounds && !skinned && c != 1) continue;
								point[c] = component(g, q + pos + step * c, fmt) * factor + g.f32(s + 0x20 + 4 * c);
							}
							if (bounds && !skinned) bounds->add(point);
							double y = point[1];
							if (skinned) {
								double total = 0, weighted = 0;
								for (size_t j = 0; j < influences; ++j) {
									double w = influences > 1 ? g.d[q + weightOffset + j] : 1;
									if (!w) continue;
									size_t local = count > 1 ? g.d[q + boneOffset + j] : 0;
									if (local >= count) { g.fail("invalid vertex bone index"); return; }
									weighted += w * jointHeight(g, bones, g.u32(palette + local * 4), point, skin == 2, bounds);
									total += w;
								}
								if (!total) { g.fail("empty vertex weights"); return; }
								y = weighted / total;
							}
							if (!std::isfinite(y)) { g.fail("invalid vertex height"); return; }
							bottom = std::min(bottom, y);
						}
						if (scale == 1.0) continue;
						if (fmt == 0x1406 && g.f32(at + 0x2C) == 1.0f) {
							// Plain floats: scale the vertices, as build_mod.py does. Beyond
							// build_mod.py: take the attribute's byte offset from +0x30 rather
							// than adding up attribute sizes, which is wrong for some models.
							size_t posOff = g.u32(at + 0x30);
							for (size_t q = raw + posOff; q < raw + size && !g.bad; q += stride)
								for (int c = 0; c < 3; c++) g.putf(q + 4 * c, static_cast<float>(g.f32(q + 4 * c) * scale));
						}
						else {
							// Beyond build_mod.py: compressed positions are raw * attribute scale
							// (+0x2C), so scale that one number instead of the vertices.
							g.putf(at + 0x2C, static_cast<float>(g.f32(at + 0x2C) * scale));
						}
					}
				}
			}
		}

		void positionShapes(Cgfx &g, double scale, const double shapeOffset[3], const double boundsOffset[3], const Bounds *bounds) {
			long i = 0;
			while (!g.bad && (i = g.find("SOBJ", i + 1)) >= 0) {
				if (i < 4 || g.u32(i - 4) != 0x10000001) continue;
				size_t s = i - 4;
				for (int c = 0; c < 3; c++)
					g.putf(s + 0x20 + 4 * c, static_cast<float>(g.f32(s + 0x20 + 4 * c) * scale + shapeOffset[c]));
				if (g.i32(s + 0x1C)) {
					size_t obb = g.ptr(s + 0x1C);
					if (bounds) {
						// Use the upright model's full box for each part to prevent
						// premature culling from the original sideways bounds.
						for (int c = 0; c < 3; ++c) {
							g.putf(obb + 4 + 4*c, (bounds->low[c] + bounds->high[c]) * 0.5 * scale + boundsOffset[c]);
							g.putf(obb + 0x34 + 4*c, (bounds->high[c] - bounds->low[c]) * scale);
							for (int j = 0; j < 3; ++j) g.putf(obb + 0x10 + 4*(c*3+j), c == j ? 1.f : 0.f);
						}
						continue;
					}
					for (int c = 0; c < 3; c++) {
						g.putf(obb + 4 + 4 * c, static_cast<float>(g.f32(obb + 4 + 4 * c) * scale + boundsOffset[c]));
						g.putf(obb + 0x34 + 4 * c, static_cast<float>(g.f32(obb + 0x34 + 4 * c) * scale));
					}
				}
			}
		}
	}

	bool Convert(std::vector<uint8_t> &model, const std::vector<uint8_t> &footprint,
	             const std::string &project, float scale, std::vector<uint8_t> &season, std::string &error, TextureLoader load) {
		Cgfx g{model};
		if (!(scale >= 0.25f && scale <= 3.0f)) g.fail("invalid size");
		if (project.empty()) g.fail("no project name");
		if (g.size() < 0x20 || std::memcmp(&model[0], "CGFX", 4) != 0) g.fail("not a CGFX model");
		if (!g.bad) g.findDataAreas();

		Mount mount = Mount::Default;
		// 1) Model + animation name -> project name, and fix the dictionary lookup bits.
		if (!g.bad) {
			std::vector<std::string> models = g.dictNames(0);
			if (models.size() != 1) g.fail("expected exactly 1 model in the file");
			else {
				mount = mountFor(models[0]);
				g.splitTextures(season, load);
				if (!g.bad) g.renameModel(models[0], project);
			}
		}
		long i = 4;
		while (!g.bad && (i = g.find("DICT", i + 1)) >= 0) {
			if (g.u32(i + 8) == 1 && g.cstr(g.ptr(i + 0x1C + 8)) == project)
				g.put32(i + 0x1C, refBit(project));
		}

		// 2) Furniture lighting tables crash outdoors.
		if (!g.bad) g.outdoorLighting();

		// 3) Scale, then centre on the project's footprint.
		if (!g.bad) {
			double offset[3];
			footprintOffset(footprint, offset);
			std::vector<size_t> bones = skeletonBones(g);
			double bottom = 0;
			Bounds box;
			Bounds *bounds = mount == Mount::Default ? nullptr : &box;
			if (bounds) {
				if (!bones.empty()) standSkeleton(g, bones, mount);
				scaleVertices(g, 1, bones, bottom, bounds);
				double span = 0;
				for (int c = 0; c < 3; ++c) span = std::max(span, box.high[c] - box.low[c]);
				if (!(span > 0)) g.fail("empty wearable model");
				if (!g.bad) {
					// At 1x keep normal-sized headwear, enlarge tiny accessories
					// and fit oversized pieces within a single 32-unit tile.
					scale *= std::clamp(span, 20.0, TILE) / span;
					for (int c : {0, 2}) offset[c] -= (box.low[c] + box.high[c]) * 0.5 * scale;
					offset[1] = -box.low[1] * scale;
				}
			}
			if (!bounds || scale != 1.f) scaleVertices(g, scale, bones, bottom);
			// Ignore tiny modelling errors. Preserve positive clearance (e.g. the moon).
			if (!bounds && bottom < -0.05) offset[1] = -bottom * scale;
			if (!g.bad && needsBoneTransform(g, bones)) {
				const double none[3] = { 0.0, 0.0, 0.0 };
				positionShapes(g, scale, none, offset, bounds);
				transformBones(g, bones, scale, offset);
			}
			else {
				positionShapes(g, scale, offset, offset, bounds);
			}
		}

		if (g.bad) {
			error = g.err;
			return false;
		}
		return true;
	}
}
