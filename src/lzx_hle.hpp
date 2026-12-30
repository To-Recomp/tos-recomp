// SPDX-License-Identifier: MIT
//
// Native replacement for the game's LZX decoder (the .cab packages: the field and battle data, the title screen's files...). The game's own
// decoder runs as recompiled PowerPC code, 40 million memory operations for the 440 ms frame that loads a scene; src/lzx.cpp does it in a
// few milliseconds. The two functions are named in symbols/<release>.manual.csv (lzx_init, lzx_decode_frame); a release whose symbols do
// not name them runs the game's own decoder.
#pragma once

namespace tos {
// Registers lzx_init and lzx_decode_frame with the runtime (gcrecomp::register_game_hle). Call before the game runs.
void register_lzx_hle();
}  // namespace tos
