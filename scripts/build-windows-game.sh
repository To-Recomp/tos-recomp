#!/usr/bin/env bash
# Developer shortcut: cross-compile the game for Windows (x86_64) from an extracted disc, on Linux.
# The Windows counterpart of scripts/regen.sh. Players use tos-prepare (docs/PREPARE.md); this builds the same
# executable the same way (the release's Zig, the toolkit built for x86_64-windows-gnu, the flags and link line of
# the toolkit's toolkit.json) without the discs, from the extracted folder.
#
#   scripts/build-windows-game.sh [--disc DIR] [--work DIR] [--zig PATH] [--jobs N] [--out DIR] [--rebuild-toolkit]
#
#   --disc DIR          the extracted disc 1 (DIR/sys, DIR/files; default extracted/disc1). Its release (the game id of
#                       DIR/sys/boot.bin) selects the symbols, as in regen.sh.
#   --work DIR          scratch folder: Zig, the Windows toolkit, the host recompiler, the generated C++ and the objects
#                       (default /var/tmp/tos-win-build). Large (several GB): delete it when you are done.
#   --zig PATH          a full Zig executable (default: fetched, as pinned in packaging/zig.pin, into DIR/zig). It must
#                       be the untrimmed package: the release's own Zig has the Windows headers removed.
#   --jobs N            parallelism of every build step (default 4)
#   --out DIR           the folder to write: bin/tos_game.exe and recomplauncher.json (default DIR/pack in --work)
#   --rebuild-toolkit   build the Windows toolkit again (it is reused when it exists)
#
# TOS_GAME_CFLAGS='-O2 -DGCRECOMP_FORCE_INLINE_MEMORY' (environment): extra compile flags for the generated code, after the toolkit's (the last -O wins).
#
# Nothing derived from the game is ever committed or shipped: the output folder holds the generated game executable
# and stays on the machines of the owner of the discs. The disc files are not copied here: send them with rsync.
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
gcrecomp="${GCRECOMP_DIR:-$here/../gcrecomp}"
disc="$here/extracted/disc1"; work=/var/tmp/tos-win-build; zig=; jobs=4; out=; rebuild=0
while [ $# -gt 0 ]; do
  case "$1" in
    --disc) disc="$2"; shift 2 ;;
    --work) work="$2"; shift 2 ;;
    --zig) zig="$2"; shift 2 ;;
    --jobs) jobs="$2"; shift 2 ;;
    --out) out="$2"; shift 2 ;;
    --rebuild-toolkit) rebuild=1; shift ;;
    -h|--help) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
. "$here/scripts/lib-release.sh"
disc="$(cd "$disc" && pwd)"
dol="$disc/sys/main.dol"
[ -f "$dol" ] || { echo "missing $dol: extract the disc first (docs/DEVELOPING.md)" >&2; exit 1; }
release="$(release_id_of "$disc/sys/boot.bin")"
release_symbols "$here/symbols" "$release"
mkdir -p "$work"; work="$(cd "$work" && pwd)"
out="${out:-$work/pack}"
echo "[win] release $release, ${#rel_names[@]} REL module(s): ${rel_names[*]:-none}; work $work"

if [ -z "$zig" ]; then
  zig="$("$here/scripts/fetch-zig.sh" --host x86_64-linux --out "$work/zig" | tail -n 1)"
fi
[ -x "$zig" ] || { echo "no zig executable at $zig" >&2; exit 1; }
"$zig" version >/dev/null

# 1. The toolkit for Windows: the libraries and SDL3 built with this Zig for x86_64-windows-gnu.
toolkit="$work/toolkit"
if [ "$rebuild" = 1 ] || [ ! -f "$toolkit/toolkit.json" ]; then
  echo "[win] building the Windows toolkit"
  "$here/scripts/make-toolkit.sh" --gcrecomp "$gcrecomp" --zig "$zig" --target x86_64-windows-gnu \
    --out "$toolkit" --build "$work/toolkit-build" --jobs "$jobs"
fi

# 2. The recompiler of this machine (the toolkit's is a Windows program) and the generated C++.
echo "[win] recompiler and generated code"
cmake -S "$gcrecomp" -B "$work/host-build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DGCRECOMP_BUILD_RUNTIME=OFF -DGCRECOMP_BUILD_EXAMPLE=OFF -DGCRECOMP_BUILD_TESTS=OFF >/dev/null
cmake --build "$work/host-build" -j "$jobs" --target gcrecomp_recompiler
gen="$work/generated"
rm -rf "$gen"
rel_args=()
for rel in "${rel_names[@]}"; do
  [ -f "$disc/files/$rel" ] || { echo "$sym_rels names $rel, which is not in $disc/files" >&2; exit 1; }
  rel_args+=(--rel "$disc/files/$rel")
done
"$work/host-build/gcrecomp_recompiler" "$dol" --csv "$sym_csv" --extra-funcs "$sym_extra" "${sym_patches_args[@]}" "${rel_args[@]}" \
  --output "$gen" --project tos >"$work/recompile.log"

# 3. Compile and link as tos-prepare does (prepare/src/stages.cpp): toolkit.json holds the flags and the link line.
echo "[win] compiling the generated code for Windows"
read -r std < <(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["build"]["std"])' "$toolkit/toolkit.json")
mapfile -t flags < <(python3 -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["build"]["flags"]))' "$toolkit/toolkit.json")
# TOS_GAME_CFLAGS="-O2 -DGCRECOMP_FORCE_INLINE_MEMORY": extra compile flags for the generated code, after the toolkit's (the last -O wins).
# shellcheck disable=SC2206
flags+=(${TOS_GAME_CFLAGS:-})
mapfile -t libs < <(python3 -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["build"]["libs"]))' "$toolkit/toolkit.json")
mapfile -t syslibs < <(python3 -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["build"]["system_libs"]))' "$toolkit/toolkit.json")
cxx=("$zig" c++ -target x86_64-windows-gnu)
export ZIG_GLOBAL_CACHE_DIR="$work/zig-cache" ZIG_LOCAL_CACHE_DIR="$work/zig-cache"
obj="$work/obj"; rm -rf "$obj"; mkdir -p "$obj"
mapfile -t tk_sources < <(python3 -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["build"]["sources"]))' "$toolkit/toolkit.json")
sources=("$gen"/*.cpp)
for s in "${tk_sources[@]}"; do sources+=("$toolkit/$s"); done
printf '%s\n' "${sources[@]}" | xargs -P "$jobs" -I{} bash -c '
  set -e; src="$1"; o="$2/$(basename "$src" .cpp).o"; shift 2
  "$@" -c "$src" -o "$o"' _ {} "$obj" "${cxx[@]}" -std="$std" "${flags[@]}" -I"$toolkit/include" -I"$gen"
mkdir -p "$out/bin"
link_libs=(); for l in "${libs[@]}"; do link_libs+=("$toolkit/$l"); done
"${cxx[@]}" -o "$out/bin/tos_game.exe" "$obj"/*.o "${link_libs[@]}" "${syslibs[@]}"
cp "$here/packaging/recomplauncher.windows.json" "$out/recomplauncher.json"
rm -rf "$obj"
file "$out/bin/tos_game.exe" | cut -c1-120
echo "[win] wrote $out/bin/tos_game.exe ($(du -h "$out/bin/tos_game.exe" | cut -f1)); work files are in $work (delete them when done)"
