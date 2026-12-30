// SPDX-License-Identifier: GPL-3.0-or-later
// The toolkit: everything tos-prepare needs that is ours and not derived from the game, found next to the
// program (or given with --toolkit): the recompiler, the runtime libraries, the headers the generated
// code includes, the boot harness source, the symbol files and dumps.toml. Described by toolkit.json.
// scripts/make-toolkit.sh builds one from the gcrecomp and tos-recomp checkouts.
#pragma once

#include <string>
#include <vector>

#include "common.hpp"
#include "json.hpp"

namespace prep {

// The symbol files of one release, named after its game id (the four letters of sys/boot.bin, the `id` of its disc in
// dumps.toml): <ID>.csv, <ID>.extra_funcs.txt and <ID>.rels.txt are what a build needs; <ID>.manual.csv (names set by
// hand, already merged into the CSV) is shipped for the developers and not read.
struct ReleaseSymbols {
  std::string game_id;
  fs::path csv;
  fs::path extra_funcs;
  fs::path rels_file;
  fs::path patches_file;           // <ID>.patches.txt: game patches (--patches); empty when the release has none
  std::vector<std::string> rels;   // the .rel files (names in the disc's files/ folder) the game loads: --rel for each
  std::vector<std::string> missing;  // files of the release this folder lacks (the release cannot be built)
  bool complete() const { return missing.empty(); }
};

// Looks for the release's files in `dir` and reads its REL list. Never throws for an absent file (see `missing`); a REL
// list that exists but cannot be read throws Error(kNoToolchain).
ReleaseSymbols find_release_symbols(const fs::path& dir, const std::string& game_id);

// The REL list text: one file name per line (a name relative to the disc's files/ folder, in its root), `#` starts a
// comment, blank lines are ignored, a repeated name counts once. Throws Error(kNoToolchain) naming `what` for an entry
// that is not a .rel file name.
std::vector<std::string> parse_rels_list(const std::string& text, const std::string& what);

// What the build passes to --rel: `listed` in the order of the list. Names that `on_disc` does not contain go to `absent`
// (the disc is not the release the list is for, or the list is wrong).
std::vector<std::string> select_rels(const std::vector<std::string>& listed, const std::vector<std::string>& on_disc,
                                     std::vector<std::string>* absent);

struct Toolkit {
  fs::path dir;
  Json json;

  std::string project;
  fs::path dumps;
  fs::path recompiler;
  fs::path symbols_dir;   // holds the files of every release the toolkit ships
  std::vector<fs::path> include_dirs;
  std::vector<fs::path> sources;     // harness sources compiled with the generated code
  std::vector<fs::path> libs;        // static libraries, in link order
  std::vector<std::string> system_libs;
  std::vector<std::string> flags;
  std::string std_flag;
  std::vector<std::string> compilers;  // candidates, in order of preference
  std::string executable;
  bool compiler_env = true;  // may $CXX replace the candidates (false when the libraries need the bundled compiler)

  // Loads <dir>/toolkit.json and checks that every file it names exists; throws Error(kNoToolchain).
  // `symbols_dir` / `dumps_override`, when not empty, replace the toolkit's own copies.
  static Toolkit load(const fs::path& dir, const fs::path& symbols_dir, const fs::path& dumps_override);

  // The symbol files of a release (`game_id` as dumps.toml names it); incomplete when the toolkit does not ship them.
  ReleaseSymbols symbols_for(const std::string& game_id) const { return find_release_symbols(symbols_dir, game_id); }

  // Hash of toolkit.json, the libraries, the harness sources and every header: what a compiled object
  // depends on besides the generated code and the compiler.
  std::string content_hash() const;
};

// Compiler command: --compiler, else $CXX (unless the toolkit says its libraries need their own compiler, see
// `build.compiler_env`), else the first candidate that exists: a candidate is looked up on PATH, and "{root}" in a
// word stands for the folder holding toolkit/ and toolchain/ (how a release names its bundled Zig). Returns argv (a
// command such as "zig c++" has several words); throws Error(kNoToolchain). `ignored_cxx` receives $CXX when it
// was set and not used.
std::vector<std::string> resolve_compiler(const Toolkit& tk, const std::string& requested, const fs::path& root,
                                          std::string* ignored_cxx = nullptr);

}  // namespace prep
