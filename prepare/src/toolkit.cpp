// SPDX-License-Identifier: GPL-3.0-or-later
#include "toolkit.hpp"

#include <algorithm>
#include <sstream>

#include "process.hpp"

namespace prep {

namespace {

std::vector<std::string> strings(const Json& j) {
  std::vector<std::string> out;
  for (const auto& v : j.items()) out.push_back(v.str());
  return out;
}

fs::path need_file(const fs::path& dir, const std::string& rel, const char* what) {
  if (rel.empty()) throw Error(kNoToolchain, std::string("toolkit.json does not name the ") + what);
  const fs::path p = dir / from_u8(rel);
  std::error_code ec;
  if (!fs::exists(p, ec)) {
    throw Error(kNoToolchain, std::string("the toolkit's ") + what + " is missing: " + u8(p));
  }
  return p;
}

}  // namespace

std::vector<std::string> parse_rels_list(const std::string& text, const std::string& what) {
  std::vector<std::string> out;
  std::istringstream in(text);
  std::string line;
  while (std::getline(in, line)) {
    const std::size_t hash = line.find('#');
    if (hash != std::string::npos) line.erase(hash);
    const auto b = line.find_first_not_of(" \t\r");
    if (b == std::string::npos) continue;
    line = line.substr(b, line.find_last_not_of(" \t\r") - b + 1);
    const bool bad = line.size() <= 4 || line.compare(line.size() - 4, 4, ".rel") != 0 ||
                     line.find_first_of("/\\") != std::string::npos;
    if (bad) {
      throw Error(kNoToolchain, what + ": '" + line + "' is not the name of a .rel file in the root of the disc's files/ folder");
    }
    if (std::find(out.begin(), out.end(), line) == out.end()) out.push_back(line);
  }
  return out;
}

std::vector<std::string> select_rels(const std::vector<std::string>& listed, const std::vector<std::string>& on_disc,
                                     std::vector<std::string>* absent) {
  std::vector<std::string> out;
  for (const auto& name : listed) {
    if (std::find(on_disc.begin(), on_disc.end(), name) != on_disc.end()) {
      out.push_back(name);
    } else if (absent) {
      absent->push_back(name);
    }
  }
  return out;
}

ReleaseSymbols find_release_symbols(const fs::path& dir, const std::string& game_id) {
  ReleaseSymbols r;
  r.game_id = game_id;
  r.csv = dir / from_u8(game_id + ".csv");
  r.extra_funcs = dir / from_u8(game_id + ".extra_funcs.txt");
  r.rels_file = dir / from_u8(game_id + ".rels.txt");
  std::error_code ec;
  for (const auto* f : {&r.csv, &r.extra_funcs, &r.rels_file}) {
    if (!fs::exists(*f, ec)) r.missing.push_back(u8(f->filename()));
  }
  if (fs::exists(r.rels_file, ec)) r.rels = parse_rels_list(read_text(r.rels_file), u8(r.rels_file));
  if (const fs::path p = dir / from_u8(game_id + ".patches.txt"); fs::exists(p, ec)) r.patches_file = p;
  return r;
}

Toolkit Toolkit::load(const fs::path& dir, const fs::path& symbols_dir, const fs::path& dumps_override) {
  Toolkit tk;
  tk.dir = dir;
  const fs::path file = dir / "toolkit.json";
  std::error_code ec;
  if (!fs::exists(file, ec)) {
    throw Error(kNoToolchain, "no toolkit found: " + u8(file) +
                                  " is missing (use --toolkit, see scripts/make-toolkit.sh)");
  }
  try {
    tk.json = Json::parse(read_text(file));
  } catch (const std::exception& e) {
    throw Error(kNoToolchain, "bad " + u8(file) + ": " + e.what());
  }
  const Json& j = tk.json;
  if (j.get("format").num() != 1) throw Error(kNoToolchain, u8(file) + ": unsupported format");
  tk.project = j.get("project").str("game");
  tk.dumps = dumps_override.empty() ? need_file(dir, j.get("dumps").str(), "dumps.toml") : dumps_override;
  if (!fs::exists(tk.dumps, ec)) throw Error(kNoToolchain, "dumps file not found: " + u8(tk.dumps));
  tk.recompiler = need_file(dir, j.get("recompiler").str(), "recompiler");
  tk.symbols_dir = symbols_dir.empty() ? dir / from_u8(j.get("symbols").get("dir").str("symbols")) : symbols_dir;
  if (!fs::is_directory(tk.symbols_dir, ec)) throw Error(kNoToolchain, "symbols folder not found: " + u8(tk.symbols_dir));
  const Json& build = j.get("build");
  for (const auto& s : strings(build.get("include"))) tk.include_dirs.push_back(need_file(dir, s, "include folder"));
  for (const auto& s : strings(build.get("sources"))) tk.sources.push_back(need_file(dir, s, "harness source"));
  for (const auto& s : strings(build.get("libs"))) tk.libs.push_back(need_file(dir, s, "runtime library"));
  tk.system_libs = strings(build.get("system_libs"));
  tk.flags = strings(build.get("flags"));
  tk.std_flag = build.get("std").str("gnu++20");
  tk.compilers = strings(build.get("compilers"));
  tk.executable = build.get("executable").str("game");
  tk.compiler_env = build.get("compiler_env").boolean(true);
  if (tk.sources.empty() || tk.libs.empty()) {
    throw Error(kNoToolchain, u8(file) + ": build.sources and build.libs are required");
  }
  return tk;
}

std::string Toolkit::content_hash() const {
  std::string acc = sha1_text(json.dump(0)) + "\n";
  for (const auto& f : libs) acc += sha1_file(f) + "\n";
  for (const auto& f : sources) acc += sha1_file(f) + "\n";
  std::vector<fs::path> headers;
  for (const auto& d : include_dirs) {
    std::error_code ec;
    for (fs::recursive_directory_iterator it(d, ec), end; !ec && it != end; it.increment(ec)) {
      if (it->is_regular_file(ec)) headers.push_back(it->path());
    }
  }
  std::sort(headers.begin(), headers.end());
  for (const auto& h : headers) acc += fs::relative(h, dir).generic_u8string() + " " + sha1_file(h) + "\n";
  return sha1_text(acc);
}

std::vector<std::string> resolve_compiler(const Toolkit& tk, const std::string& requested, const fs::path& root,
                                          std::string* ignored_cxx) {
  const std::string placeholder = "{root}";
  auto try_command = [&](const std::string& command) -> std::vector<std::string> {
    auto argv = split_command(command);
    if (argv.empty()) return {};
    // A bundled compiler is named relative to the folder holding toolkit/ and toolchain/; substituted per word so that a folder
    // name with spaces stays one word.
    for (auto& w : argv) {
      const std::size_t at = w.find(placeholder);
      if (at != std::string::npos) {
        if (root.empty()) return {};
        w.replace(at, placeholder.size(), u8(root));
      }
    }
    const std::string exe = find_in_path(argv[0]);
    if (exe.empty()) return {};
    argv[0] = exe;
    return argv;
  };
  if (!requested.empty()) {
    auto argv = try_command(requested);
    if (argv.empty()) throw Error(kNoToolchain, "the compiler '" + requested + "' was not found or is not executable");
    return argv;
  }
  if (const char* cxx = std::getenv("CXX"); cxx && *cxx) {
    if (!tk.compiler_env) {
      if (ignored_cxx) *ignored_cxx = cxx;
    } else {
      auto argv = try_command(cxx);
      if (!argv.empty()) return argv;
    }
  }
  for (const auto& c : tk.compilers) {
    auto argv = try_command(c);
    if (!argv.empty()) return argv;
  }
  std::string names;
  for (const auto& c : tk.compilers) names += (names.empty() ? "" : ", ") + c;
  throw Error(kNoToolchain, "no C++ compiler found (looked for " + names +
                                "); pass --compiler PATH");
}

}  // namespace prep
