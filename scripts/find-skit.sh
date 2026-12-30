#!/usr/bin/env bash
# Which saves start where a skit can be played? For each .gci: put it on a card (game code replaced by the release's), load it from the title menu in
# the headless harness, press Z (the skit button of the field) and look for the skit data the game opens (CHT/*.skp) in the next seconds.
# Prints one line per save: the save, whether a skit started, and the pictures' folder. The pictures (game assets) stay under --work, never in git.
#
#   scripts/find-skit.sh --bin build/tos_boot --dol extracted/disc1/sys/main.dol --files extracted/disc1/files [--code GQSF] [--work DIR]
#                        [--seconds 150] SAVE.gci...
#
# A skit is offered at places the story decides; a save that does not show one says nothing about the others. A save of disc 2 needs the disc
# change and its game files: use the ones of disc 1 with a harness built from disc 1 only. Run it as the heavy job (flock /var/tmp/tos-heavy.lock ...).
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
bin=; dol=; files=; code=GQSF; work=/var/tmp/find-skit; secs=150; saves=()
while [ $# -gt 0 ]; do
  case "$1" in
    --bin) bin="$2"; shift 2 ;; --dol) dol="$2"; shift 2 ;; --files) files="$2"; shift 2 ;; --code) code="$2"; shift 2 ;;
    --work) work="$2"; shift 2 ;; --seconds) secs="$2"; shift 2 ;;
    -h|--help) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    -*) echo "unknown option $1" >&2; exit 2 ;;
    *) saves+=("$1"); shift ;;
  esac
done
[ -n "$bin" ] && [ -n "$dol" ] && [ -n "$files" ] && [ "${#saves[@]}" -gt 0 ] || { echo "need --bin --dol --files and at least one save" >&2; exit 2; }
card_gci="$here/../gcrecomp/build/card_gci"; [ -x "$card_gci" ] || { echo "build gcrecomp first ($card_gci)" >&2; exit 1; }
mkdir -p "$work"
for gci in "${saves[@]}"; do
  name="$(basename "$gci" .gci)"; short="${name:0:40}"
  n=$(dd if="$gci" bs=1 skip=12 count=3 status=none | sed 's/^0*//'); n="${n:-0}"   # TOS_00n: n presses of D in the list
  card="$work/$short.in.card"; script="$work/$short.txt"; out="$work/$short"
  rm -f "$card"; "$card_gci" "$card" import "$gci" --game-code "$code" > /dev/null
  {
    echo "wait-file mov/op.h4m timeout=120"; echo "press S"; echo "wait-file title.tpl timeout=30"; echo "wait 500"
    echo "press D; wait 60"; echo "press A; wait 250"; echo "press A; wait 200"
    for ((i = 0; i < n; i++)); do echo "press D; wait 60"; done
    echo "press A; wait 200"; echo "wait-still 20"; echo "press A"; echo "wait 1500"; echo "shot field"
    echo "press Z"; echo "wait-file CHT/ timeout=10"; echo "wait 600"; echo "shot after-z"
  } > "$script"
  "$here/../gcrecomp/tools/run-scripted.sh" --bin "$bin" --dol "$dol" --files "$files" --script "$script" --card-in "$card" --seconds "$secs" \
    --out "$out" --shot-every 100000 > "$out.out" 2>&1 || true
  if grep -a -q "game opened CHT/" "$out/run.log" 2>/dev/null; then verdict="SKIT $(grep -a -o 'game opened CHT/[^ ]*' "$out/run.log" | head -n1 | sed 's/game opened //')"
  elif grep -a -q "shot after-z" "$out/run.log" 2>/dev/null; then verdict="no skit"
  else verdict="not reached (the load did not finish)"; fi
  printf '%-42s %s\n' "$short" "$verdict"
done
