cmake_minimum_required(VERSION 3.20)
project(tos_recomp LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release)
endif()

# gcrecomp (the To-Recomp fork) provides the runtime libraries.
set(GCRECOMP_DIR "${CMAKE_SOURCE_DIR}/../gcrecomp" CACHE PATH "Path to the gcrecomp checkout")
set(GCRECOMP_BUILD_TOOLS OFF CACHE BOOL "" FORCE)
set(GCRECOMP_BUILD_EXAMPLE OFF CACHE BOOL "" FORCE)
add_subdirectory(${GCRECOMP_DIR} gcrecomp EXCLUDE_FROM_ALL)

# Code generated from the player's own main.dol (never committed).
set(GENERATED_DIR "${CMAKE_SOURCE_DIR}/generated/gcrecomp" CACHE PATH "Output of gcrecomp_recompiler")
file(GLOB GENERATED_SOURCES CONFIGURE_DEPENDS "${GENERATED_DIR}/*.cpp")
if(NOT GENERATED_SOURCES)
  message(FATAL_ERROR "No generated sources in ${GENERATED_DIR}. Run gcrecomp_recompiler first.")
endif()

add_executable(tos_boot src/main.cpp src/lzx.cpp src/lzx_hle.cpp ${GENERATED_SOURCES})
target_include_directories(tos_boot PRIVATE ${GENERATED_DIR})
target_compile_options(tos_boot PRIVATE -O1 -w)
target_link_libraries(tos_boot PRIVATE gcrecomp_gp gcrecomp_runtime gcrecomp_gx gcrecomp_audio gcrecomp_input pthread)

# The game itself (src/game_main.cpp): no time limit, no watchdog output. tos_boot stays the debug harness.
# The cheats that come with the game: cheats/GAMEID.ini (Dolphin's format, our own codes), compiled into the program as texts by game id (gcrecomp
# gp::Config::builtin_cheats). A new file or a change makes CMake configure again. cmake/builtin_cheats.cmake writes the source, and so does
# scripts/gen-builtin-cheats.cmake for the toolkit (scripts/make-toolkit.sh).
include(${CMAKE_CURRENT_SOURCE_DIR}/cmake/builtin_cheats.cmake)
file(GLOB TOS_CHEAT_FILES CONFIGURE_DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/cheats/*.ini)
foreach(cheat_file ${TOS_CHEAT_FILES})
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${cheat_file})
endforeach()
tos_builtin_cheats_source(TOS_CHEAT_SOURCE ${TOS_CHEAT_FILES})
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/builtin_cheats.cpp.tmp "${TOS_CHEAT_SOURCE}")
configure_file(${CMAKE_CURRENT_BINARY_DIR}/builtin_cheats.cpp.tmp ${CMAKE_CURRENT_BINARY_DIR}/builtin_cheats.cpp COPYONLY)
add_executable(tos_game src/game_main.cpp src/lzx.cpp src/lzx_hle.cpp ${CMAKE_CURRENT_BINARY_DIR}/builtin_cheats.cpp ${GENERATED_SOURCES})
target_include_directories(tos_game PRIVATE ${GENERATED_DIR} ${CMAKE_CURRENT_SOURCE_DIR}/src)
target_compile_options(tos_game PRIVATE -O1 -w)
target_link_libraries(tos_game PRIVATE gcrecomp_gp gcrecomp_runtime gcrecomp_gx gcrecomp_audio gcrecomp_input pthread)
