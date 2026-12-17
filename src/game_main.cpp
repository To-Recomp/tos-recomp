// SPDX-License-Identifier: GPL-3.0-or-later
// The game: what tos-prepare builds and the launcher starts. Unlike the boot harness (main.cpp) it runs until the player
// closes the window (or the in-game menu quits), keeps the console quiet (no watchdog, no diagnostics: only a reason
// when it cannot start) and leaves with exit code 0.
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>

#include "gcrecomp/gp/gp.h"
#include "gcrecomp/runtime.h"
#include "boot.hpp"
#include "builtin_cheats.hpp"

using namespace gcrecomp;

int main(int argc, char** argv) {
  if (argc != 3) {
    std::fprintf(stderr, "usage: %s <main.dol> <extracted-files-dir>\n", argv[0]);
    return 2;
  }
  uint32_t entry = 0;
  if (!boot::setup(argv[1], argv[2], entry, false)) return 1;

  // Graphics: the recompiled GX code writes its command stream to the write-gather pipe, which the GP module turns
  // into OpenGL draws. Without a window there is no game to play, unless TOS_HEADLESS=1 asks for it (tests, CI).
  // TOS_SCREENSHOT_DIR saves the frames a scripted run asks for (TOS_SCRIPT `shot`); a player never sets it.
  gp::Config gp_config;
  gp_config.screenshot_dir = std::getenv("TOS_SCREENSHOT_DIR");
  // Only the shots the script asks for, unless GP_SHOT_EVERY asks for periodic frames: a PPM of every frame is 200 MB a second.
  gp_config.max_screenshots = std::getenv("GP_SHOT_EVERY") ? 0 : -1;
  // The game never copies the disc header to the start of RAM; the cheats are looked up by the id in sys/boot.bin.
  char disc_id[7] = {};
  std::ifstream(std::filesystem::path(argv[1]).parent_path() / "boot.bin", std::ios::binary).read(disc_id, 6);
  gp_config.game_id = disc_id;
  gp_config.builtin_cheats = kBuiltinCheats;
  gp_config.builtin_cheat_count = kBuiltinCheatCount;
  if (!gp::init(gp_config)) {
    const char* headless = std::getenv("TOS_HEADLESS");
    if (!headless || headless[0] != '1') {
      std::fprintf(stderr, "cannot open the game window (no display or no OpenGL)\n");
      return 1;
    }
  }
  // Once per video frame, on the game's own thread: pump the window and quit when the player asks. The memory card
  // image is written by each card operation (never in the middle of one at this point), so nothing is left to flush.
  g_retrace_hook = [] {
    if (gp::pump_events()) return;
    gp::shutdown();
    std::fflush(nullptr);
    std::_Exit(0);  // the game's threads are still running: leave without unwinding them
  };

  g_func_table.call(entry, &g_ctx, &g_mem);
  // The entry point returned (the game itself ended, e.g. a reset): same clean exit.
  gp::shutdown();
  runtime_shutdown();
  return 0;
}
