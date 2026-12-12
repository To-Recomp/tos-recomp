#!/usr/bin/env bash
# Shared by scripts/verify-releases.sh (Linux, headless) and scripts/verify-releases-windows.sh (the Windows machine): which releases
# there are, where their discs and saves are, which cases exist, and how a case's card and script are made. Sourced, not run.
# The caller sets: lib (the library folder), work, cases (may be empty), card_gci, scripts_dir.

usa_saves="$lib/USA/saves"
usa_world="$usa_saves/maxdrive-9012-002-start-at-the-world-map-outside-of-dirk-s-house.gci"  # file TOS_001: list entry 2
usa_disc2="$usa_saves/usb-6826-beginning-of-disc-2.gci"

# release -> game code, disc folder (relative to the library), "own" saves (space separated, relative to the library)
declare -A code=([gqsf]=GQSF [gqse]=GQSE [gtoj]=GTOJ [gqsd]=GQSD [gqsi]=GQSI [gqsp]=GQSP [gqss]=GQSS)
declare -A folder=([gqsf]="EUR/DL-DOL-GQSF-FRA" [gqse]="USA/DL-DOL-GQSE-USA" [gtoj]="JPN/DL-DOL-GTOJ-JPN" [gqsd]="EUR/DL-DOL-GQSD-NOE"
                   [gqsi]="EUR/DL-DOL-GQSI-ITA" [gqsp]="EUR/DL-DOL-GQSP-UKV" [gqss]="EUR/DL-DOL-GQSS-ESP")
declare -A own=([gqsd]="EUR/saves/usb-23702-game-beaten-twice-saves-before-the-last-boss-save-for.gci"
                [gtoj]="JPN/saves/usb-16574-clear-game-save-file.gci")
# own saves whose file must be named TOS_001 (list entry 2, where the list opens) to be loaded by the same script as the others: the file name in the
# directory entry (offset 8 of the .gci) is patched on a copy, the data is not touched. The German save is TOS_002; a `press D` of a script to reach entry 3 was
# lost on the Windows machine (the list takes a moment to answer).
declare -A own_rename=([gqsd]=TOS_001)

want_case() { [ -z "$cases" ] || [[ " $cases " == *" $1 "* ]]; }
case_list() {  # the cases that exist for a release
  local r="$1"
  want_case battle && echo battle
  want_case disc2 && echo disc2
  want_case own && [ -n "${own[$r]:-}" ] && echo own
  return 0
}

disc_files() {  # prints the two disc images of a release, unpacking the Japanese .7z archives first
  local r="$1" dir="$lib/${folder[$r]}"
  if [ "$r" = gtoj ]; then
    mkdir -p "$work/gtoj-iso"
    for n in 1 2; do
      [ -n "$(ls "$work/gtoj-iso"/*"Disc $n"*.iso 2>/dev/null)" ] || 7z x -y -o"$work/gtoj-iso" "$dir/Tales of Symphonia (Japan) (Disc $n).7z" > /dev/null
    done
    dir="$work/gtoj-iso"
  fi
  for n in 1 2; do ls "$dir"/*"Disc $n"*.iso "$dir"/*"Disc $n"*.rvz 2>/dev/null | head -n1 || true; done
}

# make_card RELEASE CASE CARDFILE: writes the card, sets `script` (a file of tests/input-scripts) and `secs` (how long the script needs at most)
make_card() {
  local r="$1" c="$2" card="$3" id="${code[$1]}"
  rm -f "$card"
  case "$c" in
    battle) "$card_gci" "$card" import "$usa_world" --game-code "$id" > /dev/null; script=gqse-load-battle.txt; secs=480 ;;
    disc2)  "$card_gci" "$card" import "$usa_disc2" --game-code "$id" > /dev/null; script=gqse-load-save.txt; secs=150 ;;
    own)    for s in ${own[$r]}; do
              local gci="$lib/$s"
              if [ -n "${own_rename[$r]:-}" ]; then gci="$card.gci"; cp "$lib/$s" "$gci"; printf '%s\0' "${own_rename[$r]}" | dd of="$gci" bs=1 seek=8 conv=notrunc status=none; fi
              "$card_gci" "$card" import "$gci" > /dev/null; rm -f "$card.gci"
            done; script=gqse-load-save.txt; secs=150 ;;
  esac
}

# unchanged DIR: prints 1 when the picture before the load was confirmed (load-confirm) and the last one (the script's final `shot`) are the same
# picture, i.e. nothing happened after the confirmation (a key pressed too early leaves the save list on screen); 0 otherwise or when one is missing
unchanged() {
  local dir="$1" script="$2" final a b
  final=$(grep -E '^shot ' "$scripts_dir/$script" | tail -n1 | awk '{print $2}')
  a="$dir/load-confirm.ppm"; b="$dir/$final.ppm"
  if [ -f "$a" ] && [ -f "$b" ] && cmp -s "$a" "$b"; then echo 1; else echo 0; fi
}

# verdict SCRIPT ERRORS MARKERS [STUCK [UNCHANGED]]: ok, ERRORS (a line of the log says the game failed) or INCOMPLETE (the script did not reach its last
# picture, a wait for a file that must open timed out (`shot` lines run when a wait times out, so a battle that never started still has its pictures),
# or the last picture is the one of the load question)
verdict() {
  local script="$1" errors="$2" markers="$3" stuck="${4:-0}" same="${5:-0}" final
  final=$(grep -E '^shot ' "$scripts_dir/$script" | tail -n1 | awk '{print $2}')
  if [ "$errors" != 0 ]; then echo ERRORS; elif [[ " $markers " != *" $final "* ]] || [ "$stuck" != 0 ] || [ "$same" != 0 ]; then echo INCOMPLETE; else echo ok; fi
}
error_pattern='FATAL|unresolved|unknown GP command|panic|Segmentation|Aborted|abort\(\)'
stuck_pattern="(stick|press)-until-file.*timed out"
