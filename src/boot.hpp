// SPDX-License-Identifier: GPL-3.0-or-later
// What the boot harness (main.cpp) and the game (game_main.cpp) share: reading the disc header of the instance, loading
// main.dol and preparing the emulated machine for it.
#pragma once

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <string>
#include <vector>

#include "gcrecomp/runtime.h"
#include "gcrecomp/vi.h"
#include "lzx_hle.hpp"
#include "recomp_funcs.h"

void register_recompiled_functions(gcrecomp::FuncTable& table);

namespace boot {

using namespace gcrecomp;

inline uint32_t be32(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}

// Copies the DOL into emulated RAM; `entry` receives its entry point (the header names it, it differs between releases).
inline bool load_dol(const char* path, Memory& mem, uint32_t& entry) {
  std::ifstream in(path, std::ios::binary);
  if (!in) return false;
  std::vector<uint8_t> dol((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
  if (dol.size() < 0x100) return false;
  // The BSS range spans sections that hold data (here the small-data areas), so it is cleared first
  // and the sections are copied over it.
  entry = be32(&dol[0xE0]);
  const uint32_t bss_addr = be32(&dol[0xD8]);
  const uint32_t bss_size = be32(&dol[0xDC]);
  if (bss_size) std::memset(mem.translate(bss_addr), 0, bss_size);
  for (int i = 0; i < 18; ++i) {
    const uint32_t off = be32(&dol[4 * i]);
    const uint32_t addr = be32(&dol[0x48 + 4 * i]);
    const uint32_t size = be32(&dol[0x90 + 4 * i]);
    if (size == 0) continue;
    if (off + size > dol.size()) return false;
    uint8_t* dst = mem.translate(addr);
    if (!dst) return false;
    std::memcpy(dst, &dol[off], size);
  }
  return true;
}

// The header of the disc the files come from: sys/boot.bin starts with the game id (4 characters), the maker code (2), the
// disc number and the version. Read from the instance, so one harness runs every release.
struct DiscHeader {
  char game_id[5] = {};
  char maker[3] = {};
  uint8_t disc = 0;
  uint8_t version = 0;
};

inline bool read_disc_header(const std::string& boot_bin, DiscHeader& h) {
  std::ifstream in(boot_bin, std::ios::binary);
  uint8_t b[8];
  if (!in.read(reinterpret_cast<char*>(b), sizeof b)) return false;
  std::memcpy(h.game_id, b, 4);
  std::memcpy(h.maker, b + 4, 2);
  h.disc = b[6];
  h.version = b[7];
  for (char c : std::string(h.game_id) + h.maker) {
    if (c < 0x20 || c > 0x7E) return false;  // not a disc header
  }
  return true;
}

// Prepares the machine for the instance: reads the game id from <files>/../sys/boot.bin, sets the low memory and the
// game root, loads the DOL (`entry` receives its entry point) and registers the translated functions. Returns false and
// writes the reason to stderr when something is missing. `verbose` adds the harness's informational lines.
inline bool setup(const char* dol, const char* files, uint32_t& entry, bool verbose) {
  if (!runtime_init()) {
    std::fprintf(stderr, "runtime_init failed\n");
    return false;
  }
  GameConfig config;
  const std::string boot_bin = std::string(files) + "/../sys/boot.bin";
  DiscHeader header;
  if (!read_disc_header(boot_bin, header)) {
    std::fprintf(stderr, "cannot read the game id from %s (the disc's sys folder must sit next to the files folder)\n",
                 boot_bin.c_str());
    return false;
  }
  std::memcpy(config.game_id, header.game_id, 4);
  std::memcpy(config.company_code, header.maker, 2);
  config.disc_number = header.disc;
  config.disc_version = header.version;
  if (verbose) std::fprintf(stderr, "[boot] disc %s%s, disc number %u, version %u\n", header.game_id, header.maker, header.disc, header.version);
  // A module the game loads that was not translated is reported with the list to add its file to.
  static const std::string rels_hint = std::string("add the file to symbols/") + header.game_id +
                                       ".rels.txt of the toolkit and run tos-prepare again";
  rel_set_missing_hint(rels_hint.c_str());
  // As on a retail console, the loader leaves the arena's low bound unset and the game's OSInit
  // derives it from the end of the DOL. The game hard-codes a heap at 0x804E4000 that must not
  // overlap the arena, so a fixed 0x80400000 plus the game's own arena allocations overlapped it.
  config.arena_lo = 0;
  // The arena's high bound: on a console the file-system table sits at the top of RAM and the arena
  // ends just below it, so the size of the disc's FST (boot.bin) decides it. The game builds its
  // battle heap up to OSGetArenaHi(); the library default left it about 1 MB short and the boss
  // battle ran out of heap.
  config.fst_max_size = gcrecomp::disc_fst_max_size(boot_bin.c_str());
  // The PAL releases run at 60 Hz, as the NTSC one does (GCRECOMP_VI_HZ=50 keeps the PAL rate): the game counts retraces for its logic, so
  // it plays at the speed it was made for, and its movies follow the audio (checked: the opening movie lasts 120 s at 50 and at 60 Hz).
  // An NTSC release is not touched. And the field code's extra retrace wait (symbols/<ID>.patches.txt) is skipped, so the world map
  // is not held to half the rate (GCRECOMP_PATCHES= turns it off).
  gcrecomp::vi::set_pal_at_60hz(true);
  gcrecomp::patches_default("uncap_field_fps");  // every release has the patch (symbols/<ID>.patches.txt)
  init_low_memory(&g_mem, config);
  set_game_root(files);

  if (!load_dol(dol, g_mem, entry)) {
    std::fprintf(stderr, "cannot load %s\n", dol);
    return false;
  }
  tos::register_lzx_hle();   // before the first call: the generated code looks its replacements up once
  register_recompiled_functions(g_func_table);
  return true;
}

}  // namespace boot
