# SPDX-License-Identifier: GPL-3.0-or-later
#
# Writes the source of the cheats that come with the game (see cmake/builtin_cheats.cmake). scripts/make-toolkit.sh runs it so that the toolkit's
# game build has the same table as the tos_game target:
#
#   cmake -DCHEATS_DIR=<folder with the GAMEID.ini files> -DOUT=<builtin_cheats.cpp to write> -P scripts/gen-builtin-cheats.cmake
if(NOT CHEATS_DIR OR NOT OUT)
  message(FATAL_ERROR "usage: cmake -DCHEATS_DIR=<folder> -DOUT=<file> -P gen-builtin-cheats.cmake")
endif()
include(${CMAKE_CURRENT_LIST_DIR}/../cmake/builtin_cheats.cmake)
file(GLOB cheat_files ${CHEATS_DIR}/*.ini)
tos_builtin_cheats_source(text ${cheat_files})
file(WRITE ${OUT} "${text}")
