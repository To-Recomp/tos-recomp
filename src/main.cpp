// SPDX-License-Identifier: GPL-3.0-or-later
// Boot and debug harness (development tool): loads main.dol into emulated RAM, calls the game's entry point and stops
// after N seconds with a watchdog report. The game players run is game_main.cpp.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>

#include "gcrecomp/runtime.h"
#include "gcrecomp/gp/gp.h"
#include "boot.hpp"

using namespace gcrecomp;


int main(int argc, char** argv) {
  if (argc < 3) {
    std::fprintf(stderr, "usage: %s <main.dol> <extracted-files-dir> [seconds]\n", argv[0]);
    return 2;
  }
  const int seconds = argc > 3 ? std::atoi(argv[3]) : 20;

  uint32_t entry = 0;
  if (!boot::setup(argv[1], argv[2], entry, true)) return 1;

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
