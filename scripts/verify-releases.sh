#!/usr/bin/env bash
# Builds each release other than the French one from its discs with tos-prepare and drives the built game with gcrecomp's
# scripted input on a memory card that holds a save, to see that the saves load and play after a change to the runtime:
#   case "battle": the USA "start at the world map outside of Dirk's house" save (file TOS_001: the script takes list entry 2), then the
#                  world map until a battle starts and its first fight (tests/input-scripts/gqse-load-battle.txt);
#   case "disc2":  the USA "beginning of disc 2" save: the game asks for disc 2 (DVDChangeDiskAsync) and shows Iselia
#                  (tests/input-scripts/gqse-load-save.txt);
#   case "own":    a save made on the release's own console, where the library has one (German: usb-23702 ..., Japanese: usb-16574 ...
#                  clear game), loaded from the title menu.
# The USA saves go on the PAL and Japanese cards with the game code of the release (`card_gci --game-code`, a test aid).
# The run is headless (offscreen SDL, dummy audio). Nothing here is distributed and nothing derived from the game is kept in
# git: the instances, cards and pictures stay under --work.
#
#   scripts/verify-releases.sh [--releases "gqse gtoj gqsd gqsi gqsp gqss"] [--cases "battle disc2 own"] [--work DIR]
#                              [--library DIR] [--keep] [--dry-run] [--jobs N]
#
#   --releases  release ids, lower case (default: the six others)
#   --cases     which of the cases above (default: all that exist for the release)
#   --work      scratch folder (default /var/tmp/tos-verify); instances are deleted after their runs unless --keep
#   --library   the folder with EUR/, JPN/ and USA/ (default /mnt/library/games/Tales of/Symphonia/GameCube)
#   --dry-run   print what would run
# Writes DIR/report.txt (one line per run: release, case, markers reached, errors, last script line) and the pictures of each run
# as PNG under DIR/shots/<release>-<case>/. A run is "ok" when the script reached its last `shot` and the log holds no
# FATAL, unresolved call, unknown GP command, panic or crash line; the pictures still have to be looked at.
# Run it as the one heavy job: flock /var/tmp/tos-heavy.lock nice -n 19 ionice -c3 scripts/verify-releases.sh ...
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
releases="gqse gtoj gqsd gqsi gqsp gqss"; cases=""; work=/var/tmp/tos-verify; keep=0; dry=0; jobs=4
lib="/mnt/library/games/Tales of/Symphonia/GameCube"
while [ $# -gt 0 ]; do
  case "$1" in
    --releases) releases="$2"; shift 2 ;; --cases) cases="$2"; shift 2 ;; --work) work="$2"; shift 2 ;;
    --library) lib="$2"; shift 2 ;; --keep) keep=1; shift ;; --dry-run) dry=1; shift ;; --jobs) jobs="$2"; shift 2 ;;
    -h|--help) sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done

gcrecomp="$here/../gcrecomp"
scripts_dir="$here/tests/input-scripts"
. "$here/scripts/lib-verify.sh"

if [ "$dry" = 1 ]; then
  for r in $releases; do
    [ -n "${code[$r]:-}" ] || { echo "unknown release $r" >&2; exit 2; }
    for c in $(case_list "$r"); do echo "$r $c (${code[$r]}, ${folder[$r]})"; done
  done
  exit 0
fi

for f in "$usa_world" "$usa_disc2"; do [ -f "$f" ] || { echo "missing $f" >&2; exit 1; }; done
mkdir -p "$work/shots"; report="$work/report.txt"; : > "$report"
card_gci="$gcrecomp/build/card_gci"; [ -x "$card_gci" ] || { echo "build gcrecomp first ($card_gci)" >&2; exit 1; }

# 1. tos-prepare and the toolkit, once
if [ ! -x "$work/build-prepare/tos-prepare" ]; then
  cmake -S "$here/prepare" -B "$work/build-prepare" -G Ninja -DTOS_COMMON_DIR="$here/../common" -DCMAKE_BUILD_TYPE=Release > "$work/prepare-cmake.log" 2>&1
  cmake --build "$work/build-prepare" -j "$jobs" > "$work/prepare-build.log" 2>&1
fi
# the toolkit is made from the gcrecomp checkout as it is now (its build folder under --work is incremental)
"$here/scripts/make-toolkit.sh" --gcrecomp "$gcrecomp" --out "$work/toolkit" --build "$work/gcrecomp-build" --jobs "$jobs" > "$work/toolkit.log" 2>&1

run_case() {  # release case
  local r="$1" c="$2" id="${code[$1]}" inst="$work/inst-$1" out="$work/run-$1-$2" card script_file secs
  card="$work/card-$1-$2.raw"; make_card "$r" "$c" "$card"
  rm -rf "$out"; mkdir -p "$out"
  ( cd "$inst" && ulimit -s unlimited &&
    GCRECOMP_CARD_IMAGE="$card" TOS_SCRIPT="@$script_file" TOS_SCREENSHOT_DIR="$out" TOS_HEADLESS=1 \
    SDL_VIDEO_DRIVER=offscreen SDL_AUDIODRIVER=dummy GCRECOMP_AUDIO=null GP_SHOT_EVERY=600 \
    timeout $((secs + 40)) bin/tos_game game/sys/main.dol game/files > "$out/run.log" 2>&1 ) || true
  local shots errors last markers
  shots=$(ls "$out"/*.ppm 2>/dev/null | wc -l || true)   # no picture at all: an INCOMPLETE case, not the end of the script
  errors=$(grep -a -c -E "$error_pattern" "$out/run.log" || true)
  last=$(grep -a '^\[script\]' "$out/run.log" | tail -n1 | cut -c1-90)
  markers=$(ls "$out"/*.ppm 2>/dev/null | xargs -r -n1 basename | sed 's/\.ppm$//' | grep -v '^frame' | tr '\n' ' ' || true)
  mkdir -p "$work/shots/$r-$c"
  for p in "$out"/*.ppm; do [ -f "$p" ] && magick "$p" -resize 50% "$work/shots/$r-$c/$(basename "${p%.ppm}").png"; done
  local stuck; stuck=$(grep -a -c -E "$stuck_pattern" "$out/run.log" || true)
  local verdict; verdict=$(verdict "$script_file" "$errors" "$markers" "$stuck" "$(unchanged "$out" "$script_file")")
  printf '%-5s %-7s %-10s errors=%s shots=%s | %s | %s\n' "$r" "$c" "$verdict" "$errors" "$shots" "$last" "$markers" | tee -a "$report"
}

for r in $releases; do
  [ -n "${code[$r]:-}" ] || { echo "unknown release $r" >&2; exit 2; }
  list="$(case_list "$r")"; [ -n "$list" ] || continue
  echo "== $r: tos-prepare"
  mapfile -t discs < <(disc_files "$r")
  rm -rf "$work/inst-$r"
  if ! "$work/build-prepare/tos-prepare" "${discs[0]}" "${discs[1]}" --data "$work/inst-$r" --toolkit "$work/toolkit" --jobs "$jobs" > "$work/prepare-$r.log" 2>&1; then
    echo "$r prepare FAILED (see $work/prepare-$r.log)" | tee -a "$report"; continue
  fi
  [ "$r" != gtoj ] || rm -rf "$work/gtoj-iso"
  for c in $list; do echo "== $r: $c"; run_case "$r" "$c"; done
  [ "$keep" = 1 ] || rm -rf "$work/inst-$r"
done
echo "report: $report; pictures: $work/shots"
