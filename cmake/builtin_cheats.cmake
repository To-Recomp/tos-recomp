# SPDX-License-Identifier: GPL-3.0-or-later
#
# The source of builtin_cheats.cpp: the cheats that come with the game (cheats/GAMEID.ini, Dolphin's format, our own codes) as texts by game id, the
# table gcrecomp's gp::Config::builtin_cheats takes. Shared by CMakeLists.txt (the tos_game target) and scripts/gen-builtin-cheats.cmake (the toolkit
# that tos-prepare compiles on the player's machine), so both build the same program.
#
# A file name holds one game id (GQSF.ini: the French release), the first three letters of several (GQS.ini: every release whose id starts with
# them) or several ids joined by "+" (GQS+GTOJ.ini: both), so that one text serves a family of releases.
#
#   tos_builtin_cheats_source(<variable> <cheat file>...)
function(tos_builtin_cheats_source out_var)
  set(entries "")
  set(count 0)
  foreach(cheat_file ${ARGN})
    get_filename_component(cheat_ids ${cheat_file} NAME_WE)
    string(REPLACE "+" ";" cheat_ids "${cheat_ids}")
    file(READ ${cheat_file} cheat_text)
    foreach(cheat_id ${cheat_ids})
      string(APPEND entries "    {\"${cheat_id}\", R\"TOSINI(${cheat_text})TOSINI\"},\n")
      math(EXPR count "${count} + 1")
    endforeach()
  endforeach()
  set(${out_var}
"// Generated from cheats/*.ini by cmake/builtin_cheats.cmake: do not edit.
#include \"builtin_cheats.hpp\"
const gcrecomp::gp::Config::BuiltinCheats kBuiltinCheats[] = {
${entries}    {nullptr, nullptr},
};
const size_t kBuiltinCheatCount = ${count};
" PARENT_SCOPE)
endfunction()
