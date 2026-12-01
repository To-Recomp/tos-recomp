// SPDX-License-Identifier: GPL-3.0-or-later
// Boot harness: loads main.dol into emulated RAM and calls the game's entry point.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

#include "gcrecomp/runtime.h"
#include "gcrecomp/gp/gp.h"
#include "recomp_funcs.h"

using namespace gcrecomp;

void register_recompiled_functions(FuncTable& table);

namespace {

uint32_t be32(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}

// Copies the DOL into emulated RAM; `entry` receives its entry point (the header names it, it differs between releases).
bool load_dol(const char* path, Memory& mem, uint32_t& entry) {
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

bool read_disc_header(const std::string& boot_bin, DiscHeader& h) {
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

}  // namespace

int main(int argc, char** argv) {
  if (argc < 3) {
    std::fprintf(stderr, "usage: %s <main.dol> <extracted-files-dir> [seconds]\n", argv[0]);
    return 2;
  }
  const int seconds = argc > 3 ? std::atoi(argv[3]) : 20;

  if (!runtime_init()) {
    std::fprintf(stderr, "runtime_init failed\n");
    return 1;
  }
  GameConfig config;
  const std::string boot_bin = std::string(argv[2]) + "/../sys/boot.bin";
  DiscHeader header;
  if (!read_disc_header(boot_bin, header)) {
    std::fprintf(stderr, "cannot read the game id from %s (the disc's sys folder must sit next to the files folder)\n",
                 boot_bin.c_str());
    return 1;
  }
  std::memcpy(config.game_id, header.game_id, 4);
  std::memcpy(config.company_code, header.maker, 2);
  config.disc_number = header.disc;
  config.disc_version = header.version;
  std::fprintf(stderr, "[boot] disc %s%s, disc number %u, version %u\n", header.game_id, header.maker, header.disc, header.version);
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
  // battle ran out of heap. The disc's sys/ folder sits next to the files/ folder given as argv[2].
  config.fst_max_size = gcrecomp::disc_fst_max_size(boot_bin.c_str());
  init_low_memory(&g_mem, config);
  set_game_root(argv[2]);

  uint32_t entry = 0;
  if (!load_dol(argv[1], g_mem, entry)) {
    std::fprintf(stderr, "cannot load %s\n", argv[1]);
    return 1;
  }
  register_recompiled_functions(g_func_table);

  // Graphics: the recompiled GX code writes its command stream to the write-gather pipe, which the
  // GP module turns into OpenGL draws. TOS_SCREENSHOT_DIR saves presented frames as PPM files.
  gp::Config gp_config;
  gp_config.screenshot_dir = std::getenv("TOS_SCREENSHOT_DIR");
  if (const char* shots = std::getenv("TOS_MAX_SHOTS")) gp_config.max_screenshots = std::atoi(shots);
  const bool graphics = gp::init(gp_config);
  if (!graphics) std::fprintf(stderr, "[boot] no graphics: running without a window\n");
  g_retrace_hook = [] {
    static bool once = true;
    if (once) {
      once = false;
      const uint32_t r2 = g_ctx.r[2], r13 = g_ctx.r[13];
      std::fprintf(stderr, "[boot] r2=0x%08X r13=0x%08X; floats at r2-30448..-30436: %g %g %g %g\n", r2, r13,
                   g_mem.readf32(r2 - 30448), g_mem.readf32(r2 - 30444), g_mem.readf32(r2 - 30440), g_mem.readf32(r2 - 30436));
    }
    static int n = 0;
    if (++n == 120) {
      const uint32_t rm = g_mem.read32(g_ctx.r[13] - 31120);
      std::fprintf(stderr, "[boot] render mode pointer [r13-31120]=0x%08X:", rm);
      for (int i = 0; i < 16; ++i) std::fprintf(stderr, " %02X", g_mem.read8(rm + i));
      std::fprintf(stderr, "\n");
    }
    if (!gp::pump_events()) std::_Exit(0);
  };

  // If the game spins or stops making progress, say where.
  std::atomic<bool> done{false};
  std::thread watchdog([&] {
    uint64_t last_seq = 0;
    for (int t = 0; t < seconds * 10 && !done; ++t) {
      std::this_thread::sleep_for(std::chrono::milliseconds(100));
      uint32_t addr = 0, lr = 0;
      const uint64_t seq = last_dispatch(&addr, &lr);
      if (t % 50 == 49) {
        std::fprintf(stderr, "[watchdog] %llu dispatches (%s), last entered 0x%08X from 0x%08X\n",
                     (unsigned long long)seq, seq == last_seq ? "stalled" : "moving", addr, lr);
        last_seq = seq;
      }
    }
    if (!done) {
      uint32_t addr = 0, lr = 0;
      last_dispatch(&addr, &lr);
      std::fprintf(stderr, "[watchdog] stopping after %d s; last dispatch 0x%08X from 0x%08X, r1=0x%08X lr=0x%08X\n",
                   seconds, addr, lr, g_ctx.r[1], g_ctx.lr);
      {
        // TOS_MESSAGE_BUFFER=0xADDR: the game formats its error messages into a 128-byte buffer (its address is that of
        // one main.dol; French: 0x80365270).
        if (const char* at = std::getenv("TOS_MESSAGE_BUFFER")) {
          const uint32_t buf = uint32_t(std::strtoul(at, nullptr, 0));
          char text[129] = {};
          for (int i = 0; i < 128; ++i) text[i] = char(g_mem.read8(buf + i));
          std::fprintf(stderr, "[boot] last message buffer: \"%s\"\n", text);
        }
      }
      hle_dump(30);
      const gp::Stats& st = gp::stats();
      std::fprintf(stderr, "[gp] %llu frames, %llu commands, %llu draws, %llu vertices, %llu BP / %llu XF / %llu CP writes, %llu unknown\n",
                   (unsigned long long)gp::frames_presented(), (unsigned long long)st.commands, (unsigned long long)st.draws,
                   (unsigned long long)st.vertices, (unsigned long long)st.bp_writes, (unsigned long long)st.xf_writes,
                   (unsigned long long)st.cp_writes, (unsigned long long)st.unknown_commands);
      std::_Exit(3);
    }
  });

  std::fprintf(stderr, "[boot] entering 0x%08X\n", entry);
  g_func_table.call(entry, &g_ctx, &g_mem);
  done = true;
  watchdog.join();
  std::fprintf(stderr, "[boot] entry point returned\n");
  runtime_shutdown();
  return 0;
}
