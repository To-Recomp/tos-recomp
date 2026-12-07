#!/usr/bin/env bash
# Rebuild the recompiler, regenerate the C++ from main.dol, and rebuild the boot harness.
#
# This is the DEVELOPER shortcut (repo-local extracted/, generated/ and build/, incremental with ninja).
# Players use `tos-prepare` (docs/PREPARE.md): discs in, instance folder out, same recompiler arguments.
#
# Layout assumed (the workspace used by the project): this repository, gcrecomp and common are
# sibling directories. main.dol must already be extracted to extracted/disc1/sys/main.dol
# (see docs/DEVELOPING.md).
#
#   scripts/regen.sh [--disc DIR] [--release ID]
#
#   --disc DIR     the extracted disc 1: DIR/sys (main.dol, boot.bin) and DIR/files (default extracted/disc1)
#   --release ID   the release's symbols (symbols/ID.csv, ID.extra_funcs.txt, ID.rels.txt); default: the game id of
#                  DIR/sys/boot.bin
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
gcrecomp="${GCRECOMP_DIR:-$here/../gcrecomp}"
disc="$here/extracted/disc1"; release=""
while [ $# -gt 0 ]; do
  case "$1" in
    --disc) disc="$2"; shift 2 ;; --release) release="$2"; shift 2 ;;
    -h|--help) sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
dol="$disc/sys/main.dol"
out="$here/generated/gcrecomp"
. "$here/scripts/lib-release.sh"
[ -n "$release" ] || release="$(release_id_of "$disc/sys/boot.bin")"
release_symbols "$here/symbols" "$release"
echo "[regen] release $release: ${#rel_names[@]} REL module(s): ${rel_names[*]:-none}"

[ -f "$dol" ] || { echo "missing $dol: extract disc 1 first (docs/DEVELOPING.md)" >&2; exit 1; }

cmake -S "$gcrecomp" -B "$gcrecomp/build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DGCRECOMP_BUILD_RUNTIME=OFF -DGCRECOMP_BUILD_EXAMPLE=OFF >/dev/null
cmake --build "$gcrecomp/build" --target gcrecomp_recompiler

rm -rf "$out"
# The game loads relocatable modules from the disc root (French: FR_m_Top2Btl.rel, the battle code, and FR_m_Top2field.rel);
# the release's symbols/ID.rels.txt lists them, and they are recompiled in the same run as the DOL. A .rel of the disc
# that is not listed is not translated.
rel_args=()
for rel in "${rel_names[@]}"; do
  [ -f "$disc/files/$rel" ] || { echo "$sym_rels names $rel, which is not in $disc/files" >&2; exit 1; }
  rel_args+=(--rel "$disc/files/$rel")
done
"$gcrecomp/build/gcrecomp_recompiler" "$dol" \
  --csv "$sym_csv" \
  --extra-funcs "$sym_extra" \
  "${sym_patches_args[@]}" \
  "${rel_args[@]}" \
  --output "$out" --project tos

cmake -S "$here" -B "$here/build" -G Ninja -DGCRECOMP_DIR="$gcrecomp"
cmake --build "$here/build"
