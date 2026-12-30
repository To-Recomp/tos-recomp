#!/usr/bin/env bash
# Try a symbols CSV without touching the shared checkout: regenerate the recompiled code from it into
# a work directory, build tos_boot there, run the scripted new-game input and print a summary.
#
#   scripts/try-symbols.sh --work /var/tmp/names-a \
#       --dol extracted/disc1/sys/main.dol --files extracted/disc1/files \
#       [--release ID] [--csv FILE] [--gcrecomp DIR] [--script FILE] [--seconds 190] [--skip-run] [--count-calls A:B]
#
# --count-calls 0xSTART:0xEND instruments the unnamed functions of that range (scripts/count-calls.py) and
# appends the entry counts of the run, most called first, to WORK/summary.txt and WORK/calls.txt.
# The release is the game id of boot.bin in the folder of --dol (override with --release ID); its symbols are
# symbols/ID.csv, ID.extra_funcs.txt and ID.rels.txt of this repository (the .rel files listed there are translated
# too, from --files). --csv tries another CSV for the same release.
#
# Writes WORK/gen (generated C++), WORK/build, WORK/run (screenshots *.ppm, run.log, summary of the
# [script] and [hle] lines in WORK/summary.txt). Delete WORK when done (it holds game-derived code and
# screenshots, never commit it). Needs gcrecomp (default $GCRECOMP_DIR or ../gcrecomp).
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
gcrecomp="${GCRECOMP_DIR:-$here/../gcrecomp}"
csv=""; release=""; work=""; dol=""; files=""; script=""; seconds=190; run=1; count=""
while [ $# -gt 0 ]; do
  case "$1" in
    --csv) csv="$2"; shift 2 ;; --release) release="$2"; shift 2 ;; --work) work="$2"; shift 2 ;; --dol) dol="$2"; shift 2 ;;
    --files) files="$2"; shift 2 ;; --gcrecomp) gcrecomp="$2"; shift 2 ;; --script) script="$2"; shift 2 ;;
    --seconds) seconds="$2"; shift 2 ;; --skip-run) run=0; shift ;; --count-calls) count="$2"; shift 2 ;;
    -h|--help) sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
[ -n "$work" ] && [ -n "$dol" ] && [ -n "$files" ] || { echo "need --work --dol --files" >&2; exit 2; }
. "$here/scripts/lib-release.sh"
[ -n "$release" ] || release="$(release_id_of "$(dirname "$dol")/boot.bin")"
release_symbols "$here/symbols" "$release"
[ -n "$csv" ] || csv="$sym_csv"
rel_args=()
for rel in "${rel_names[@]}"; do
  [ -f "$files/$rel" ] || { echo "$sym_rels names $rel, which is not in $files" >&2; exit 1; }
  rel_args+=(--rel "$files/$rel")
done
echo "[try-symbols] release $release, ${#rel_names[@]} REL module(s)"
script="${script:-$gcrecomp/tools/input-scripts/tos-new-game.txt}"
export TMPDIR="${TMPDIR:-/var/tmp}"
mkdir -p "$work"; work="$(cd "$work" && pwd)"
rc="$work/recompiler"
cmake -S "$gcrecomp" -B "$rc" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DGCRECOMP_BUILD_RUNTIME=OFF -DGCRECOMP_BUILD_EXAMPLE=OFF >/dev/null
nice -n 19 cmake --build "$rc" --target gcrecomp_recompiler -j4 >/dev/null
rm -rf "$work/gen"
"$rc/gcrecomp_recompiler" "$dol" --csv "$csv" --extra-funcs "$sym_extra" "${sym_patches_args[@]}" "${rel_args[@]}" \
  --output "$work/gen" --project tos >"$work/recompiler.log" 2>&1
if [ -n "$count" ]; then
  python3 "$here/scripts/count-calls.py" instrument "$work/gen" --range "$count" --map "$work/calls.map"
fi
cmake -S "$here" -B "$work/build" -G Ninja -DGCRECOMP_DIR="$gcrecomp" -DGENERATED_DIR="$work/gen" >/dev/null
nice -n 19 cmake --build "$work/build" --target tos_boot -j4 2>&1 | tail -3
[ "$run" = 1 ] || exit 0
[ -z "$count" ] || export CALLS_FILE="$work/calls.bin"
nice -n 19 ionice -c3 "$gcrecomp/tools/run-scripted.sh" --bin "$work/build/tos_boot" --dol "$dol" --files "$files" \
  --script "$script" --seconds "$seconds" --out "$work/run" | tee "$work/summary.txt"
grep -E '^\[hle\]|^\[gp\] [0-9]+ frames' "$work/run/run.log" | tail -60 >> "$work/summary.txt" || true
if [ -n "$count" ]; then
  python3 "$here/scripts/count-calls.py" report "$work/calls.map" "$work/calls.bin" --csv "$csv" \
    --csv "$here/symbols/$release.manual.csv" --neighbors > "$work/calls.txt"
  head -70 "$work/calls.txt" >> "$work/summary.txt"
fi
echo "summary: $work/summary.txt"
