#!/usr/bin/env bash
# The same check as scripts/verify-releases.sh, on the Windows machine: for each release, tos-prepare (here) extracts the discs, the game is
# cross-compiled for Windows from that tree (scripts/build-windows-game.sh), sent to the Windows machine with a memory card holding a save, and
# played by gcrecomp's scripted input in the logged-in user's session (a game window opens on the desktop: nobody may touch the keyboard or
# the pad). Cases, cards and scripts are those of verify-releases.sh (scripts/lib-verify.sh): battle, disc2, own.
#
#   scripts/verify-releases-windows.sh [--releases "gqsf gqse gtoj gqsd gqsi gqsp gqss"] [--cases "battle disc2 own"] [--work DIR] [--win-work DIR]
#                                      [--host win] [--dest tos-verify] [--library DIR] [--keep] [--dry-run] [--jobs N]
#
#   --releases  release ids, lower case (default: all seven, the French one included)
#   --work      scratch folder for tos-prepare, cards, reports and pictures (default /var/tmp/tos-verify-win)
#   --win-work  scratch folder of build-windows-game.sh (Zig, the Windows toolkit, generated code; default /var/tmp/tos-win-build): several GB, deleted
#               at the end unless --keep (a run of one release at a time needs --keep, or it makes the toolkit again every time)
#   --variant 'TAG|A=1;B=2'   also play every case under other conditions: TAG is added to the names of the run, its pictures and its report line, and
#               A=1;B=2 are environment variables for the game (repeatable; the plain run is always made). The original timing of a PAL game:
#               --variant 'hz50|GCRECOMP_VI_HZ=50;GCRECOMP_PATCHES='
#   --dest      folder on the Windows machine, relative to the user's home (default tos-verify): NOT the folder of the player's own install (tos-win),
#               whose memory card holds the player's progress; this one has its own game/, work/ and logs/ and is replaced release after release
# Writes (appends to) DIR/report.txt (release, case, verdict, errors, pictures, images per second median/p10/min, share of late frames, how the window closed; a game that runs at half the video rate
# by its own design (30 images/s on NTSC with the world map) shows as fps=30 and a high late share: compare with the same case of the French release) and the pictures as PNG under DIR/shots/<release>-<case>/.
# A run is "ok" when the script reached its last picture and the game's logs hold no FATAL, unresolved call, unknown GP command, panic or crash line.
# Needs the SSH setup of scripts/deploy-windows-game.sh. Run it as the one heavy job: flock /var/tmp/tos-heavy.lock nice -n 19 ionice -c3 scripts/verify-releases-windows.sh
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
releases="gqsf gqse gtoj gqsd gqsi gqsp gqss"; cases=""; work=/var/tmp/tos-verify-win; winwork=/var/tmp/tos-win-build; keep=0; dry=0; jobs=4
host=win; dest=tos-verify; tag=; extra=; variants=(); lib="/mnt/library/games/Tales of/Symphonia/GameCube"
while [ $# -gt 0 ]; do
  case "$1" in
    --releases) releases="$2"; shift 2 ;; --cases) cases="$2"; shift 2 ;; --work) work="$2"; shift 2 ;; --win-work) winwork="$2"; shift 2 ;;
    --host) host="$2"; shift 2 ;; --dest) dest="$2"; shift 2 ;; --library) lib="$2"; shift 2 ;; --keep) keep=1; shift ;;
    --dry-run) dry=1; shift ;; --jobs) jobs="$2"; shift 2 ;; --variant) variants+=("$2"); shift 2 ;;
    -h|--help) sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
case "$dest" in tos-win|tos-win/*) echo "--dest must not be the player's install (tos-win): its card holds his saves" >&2; exit 2 ;; esac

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
mkdir -p "$work/shots"; report="$work/report.txt"   # appended to: one run of the script per release is fine
card_gci="$gcrecomp/build/card_gci"; [ -x "$card_gci" ] || { echo "build gcrecomp first ($card_gci)" >&2; exit 1; }
logs="${XDG_DATA_HOME:-$HOME/.local/share}/tos-recomp/windows-logs"
winhome="$(ssh "$host" '$env:USERPROFILE' | tr -d '\r')"
[ -n "$winhome" ] || { echo "cannot reach $host" >&2; exit 1; }
if ssh "$host" "Get-Process tos_game -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Id" | grep -q '[0-9]'; then
  echo "a game is already running on $host: stop it first (scripts/stop-windows-game.sh)" >&2; exit 1
fi

# 1. tos-prepare (it extracts the discs; its own Linux build of the game is not used here)
if [ ! -x "$work/build-prepare/tos-prepare" ]; then
  cmake -S "$here/prepare" -B "$work/build-prepare" -G Ninja -DTOS_COMMON_DIR="$here/../common" -DCMAKE_BUILD_TYPE=Release > "$work/prepare-cmake.log" 2>&1
  cmake --build "$work/build-prepare" -j "$jobs" > "$work/prepare-build.log" 2>&1
fi
"$here/scripts/make-toolkit.sh" --gcrecomp "$gcrecomp" --out "$work/toolkit" --build "$work/gcrecomp-build" --jobs "$jobs" > "$work/toolkit.log" 2>&1

run_case() {  # release case: one scripted session on the Windows machine
  local r="$1" c="$2" inst="$work/inst-$1" card script_file secs minutes name="$1-$2${tag:+-$tag}" label="vw-$1-$2${tag:+-$tag}" shots="$work/shots/$1-$2${tag:+-$tag}" raw="$work/winshots/$1-$2${tag:+-$tag}"
  card="$work/card-$1-$2.raw"; make_card "$r" "$c" "$card"
  minutes=$(( (secs + 59) / 60 + 1 ))
  local audio_opt=""; [ "$c" != cutscenes ] || audio_opt="GCRECOMP_DUMP_AUDIO=$winhome\\$dest\\audio\\$name.wav;GCRECOMP_AUDIO_TRACE=1"   # the sound of the movies and the voices
  ssh "$host" "New-Item -ItemType Directory -Force '$dest/work' | Out-Null; Remove-Item -Recurse -Force '$dest/shots/$name','$dest/audio/$name.wav' -ErrorAction SilentlyContinue; New-Item -ItemType Directory -Force '$dest/shots/$name','$dest/audio' | Out-Null" || true
  if [ -f "$card" ]; then rsync -a "$card" "$host:$dest/work/card-a.raw"
  else ssh "$host" "Remove-Item -Force '$dest/work/card-a.raw' -ErrorAction SilentlyContinue" || true; fi   # a case with no card: the game formats a blank one
  "$here/scripts/windows-session.sh" --dest "$dest" --label "$label" --minutes "$minutes" --no-sample --script "$script_file" \
    --options "TOS_SCREENSHOT_DIR=$winhome\\$dest\\shots\\$name;GP_SHOT_EVERY=600;$audio_opt;$case_options;$extra" > "$work/session-$name.log" 2>&1 || true
  rm -rf "$raw"; mkdir -p "$raw" "$shots"
  rsync -a "$host:$dest/shots/$name/" "$raw/"
  mkdir -p "$work/audio"; rsync -a "$host:$dest/audio/$name.wav" "$work/audio/$name.wav" 2>/dev/null || true
  local run; run="$(ls -1 "$logs" | grep -- "-$label\$" | tail -n1 || true)"
  local d="$logs/$run" errors=0 stuck=0 last="" markers shotn late closed="?"
  if [ -n "$run" ] && [ -d "$d" ]; then
    errors=$(cat "$d/game.log" "$d/game.err.log" 2>/dev/null | grep -a -c -E "$error_pattern" || true)
    stuck=$(cat "$d/game.log" "$d/game.err.log" 2>/dev/null | grep -a -c -E "$stuck_pattern" || true)
    last=$(cat "$d/game.log" "$d/game.err.log" 2>/dev/null | grep -a '^\[script\]' | tail -n1 | cut -c1-90 || true)
    late=$(python3 - "$d/game.err.log" <<'PY'
import re, sys
f = o = 0
for l in open(sys.argv[1], errors='replace'):
    if l.startswith('[pace]'):
        d = dict(re.findall(r'(\w+)=([\d.]+)', l)); f += int(d.get('frames', 0)); o += int(d.get('over', 0))
print('%.1f%%' % (100 * o / f) if f else 'n/a')
PY
)
    closed=$(grep -a -o -E 'graceful|NOT closed|ended by' "$d/close.txt" 2>/dev/null | head -n1 || true); closed="${closed:-?}"
  else
    errors=1; late=n/a; last="no log fetched"
  fi
  shotn=$(ls "$raw"/*.ppm 2>/dev/null | wc -l || true)   # no picture at all: an INCOMPLETE case, not the end of the script
  local fps; fps=$(awk -v l="$label" '$1 ~ l"$" {print $6 "/" $7 "/" $8}' "$work/session-$name.log" | head -n1); fps="${fps:-n/a}"  # median / p10 / min images per second
  markers=$(ls "$raw"/*.ppm 2>/dev/null | xargs -r -n1 basename | sed 's/\.ppm$//' | grep -v '^frame' | tr '\n' ' ' || true)
  for p in "$raw"/*.ppm; do [ -f "$p" ] && magick "$p" -resize 50% "$shots/$(basename "${p%.ppm}").png"; done
  local same; same=$(unchanged "$raw" "$script_file")
  rm -rf "$raw"
  local v; v=$(verdict "$script_file" "$errors" "$markers" "$stuck" "$same")
  if [ -f "$work/audio/$name.wav" ]; then python3 "$here/scripts/audio-activity.py" "$work/audio/$name.wav" --timeline | tee "$work/audio/$name.txt" | head -n 2 | tail -n 1 | sed "s/^/  audio $name:/"; fi
  printf '%-5s %-14s %-10s errors=%s shots=%s fps=%s late=%s closed=%s | %s | %s\n' "$r" "$c${tag:+-$tag}" "$v" "$errors" "$shotn" "$fps" "$late" "$closed" "$last" "$markers" | tee -a "$report"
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
  echo "== $r: Windows build"
  rebuild=(); [ -f "$winwork/toolkit/toolkit.json" ] || rebuild=(--rebuild-toolkit)  # the toolkit is made once and kept
  if ! "$here/scripts/build-windows-game.sh" --disc "$work/inst-$r/game" --work "$winwork" --out "$winwork/pack-$r" --jobs "$jobs" "${rebuild[@]}" > "$work/winbuild-$r.log" 2>&1; then
    echo "$r Windows build FAILED (see $work/winbuild-$r.log)" | tee -a "$report"; rm -rf "$work/inst-$r"; continue
  fi
  echo "== $r: sending to $host:$dest"
  ssh "$host" "Remove-Item -Recurse -Force '$dest/game' -ErrorAction SilentlyContinue" || true   # no file of the previous release may stay in the tree
  sent=0
  for attempt in 1 2 3 4; do
    "$here/scripts/deploy-windows-game.sh" --pack "$winwork/pack-$r" --disc "$work/inst-$r/game" --host "$host" --dest "$dest" --no-start > "$work/deploy-$r.log" 2>&1 && { sent=1; break; }
    sleep 8
  done
  [ "$sent" = 1 ] || { echo "$r deploy FAILED (see $work/deploy-$r.log)" | tee -a "$report"; continue; }
  for c in $list; do
    for v in "" "${variants[@]}"; do
      tag="${v%%|*}"; extra="${v#*|}"; [ -n "$v" ] || extra=""
      echo "== $r: $c${tag:+ ($tag)}"; run_case "$r" "$c"
    done
  done
  rm -rf "$winwork/pack-$r"
  [ "$keep" = 1 ] || rm -rf "$work/inst-$r"
done
[ "$keep" = 1 ] || rm -rf "$winwork"
echo "report: $report; pictures: $work/shots"
