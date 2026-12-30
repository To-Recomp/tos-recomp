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
want_case() { [ -z "$cases" ] || [[ " $cases " == *" $1 "* ]]; }
case_list() {  # the cases that exist for a release
  local r="$1"
  want_case battle && echo battle
  want_case disc2 && echo disc2
  [[ " $cases " == *" cutscenes "* ]] && [ "$r" = gqsf ] && echo cutscenes   # only when asked for: the movies and the opening event, French only, from a blank card (gqsf-cutscenes.txt), 14 minutes
  want_case own && [ -n "${own[$r]:-}" ] && echo own
  return 0
}

disc_files() {  # prints the two disc images of a release, unpacking the Japanese .7z archives first when the library holds those
  local r="$1" dir="$lib/${folder[$r]}"
  if [ "$r" = gtoj ] && compgen -G "$dir/*.7z" > /dev/null; then
    mkdir -p "$work/gtoj-iso"
    for n in 1 2; do
      [ -n "$(ls "$work/gtoj-iso"/*"Disc $n"*.iso 2>/dev/null)" ] || 7z x -y -o"$work/gtoj-iso" "$dir/Tales of Symphonia (Japan) (Disc $n).7z" > /dev/null
    done
    dir="$work/gtoj-iso"
  fi
  for n in 1 2; do ls "$dir"/*"Disc $n"*.iso "$dir"/*"Disc $n"*.rvz 2>/dev/null | head -n1 || true; done
}

# The save list opens on entry 1 and every press of D moves down one entry; a file TOS_00n (the name is at offset 8 of a .gci) is entry n+1.
# save_presses GCI prints how many presses of D reach the file of that save.
save_presses() { local n; n=$(dd if="$1" bs=1 skip=12 count=3 status=none | sed 's/^0*//'); echo "${n:-0}"; }

# case_options: environment variables a case wants on top of the screenshot folder (set by make_card; `NAME=VALUE;NAME=VALUE`)
# make_card RELEASE CASE CARDFILE: writes the card and sets `script_file` (the input script to play, a file under tests/input-scripts or a copy of
# gqse-load-save.txt with the presses of D that reach the save, made in $work/gen-scripts) and `secs` (how long the script needs at most)
make_card() {
  local r="$1" c="$2" card="$3" id="${code[$1]}" gci n
  rm -f "$card"; case_options=""
  case "$c" in
    cutscenes) script_file="$scripts_dir/gqsf-cutscenes.txt"; secs=960; case_options="GP_SHOT_EVERY=1200" ;;  # no card: the game formats a blank one
    battle) "$card_gci" "$card" import "$usa_world" --game-code "$id" > /dev/null; script_file="$scripts_dir/gqse-load-battle.txt"; secs=480 ;;  # the script presses D once: TOS_001
    disc2)  gci="$usa_disc2" ;;
    own)    gci="$lib/${own[$r]}" ;;
  esac
  if [ "$c" != battle ] && [ "$c" != cutscenes ]; then
    if [ "$c" = disc2 ]; then "$card_gci" "$card" import "$gci" --game-code "$id" > /dev/null; else "$card_gci" "$card" import "$gci" > /dev/null; fi
    n=$(save_presses "$gci"); mkdir -p "$work/gen-scripts"; script_file="$work/gen-scripts/$r-$c.txt"
    awk -v n="$n" '{print} /slot A: the list of saves/ {for (i = 0; i < n; i++) print "press D; wait 60                                  # down to the save"}' "$scripts_dir/gqse-load-save.txt" > "$script_file"
    secs=150
  fi
}

# unchanged DIR SCRIPTFILE: prints 1 when the picture before the load was confirmed (load-confirm) and the last one (the script's final `shot`) are the same
# picture, i.e. nothing happened after the confirmation (a key pressed too early leaves the save list on screen); 0 otherwise or when one is missing
unchanged() {
  local dir="$1" script_file="$2" final a b
  final=$(grep -E '^shot ' "$script_file" | tail -n1 | awk '{print $2}')
  a="$dir/load-confirm.ppm"; b="$dir/$final.ppm"
  if [ -f "$a" ] && [ -f "$b" ] && cmp -s "$a" "$b"; then echo 1; else echo 0; fi
}

# verdict SCRIPTFILE ERRORS MARKERS [STUCK [UNCHANGED]]: ok, ERRORS (a line of the log says the game failed) or INCOMPLETE (the script did not reach its last
# picture, a wait for a file that must open timed out (`shot` lines run when a wait times out, so a battle that never started still has its pictures),
# or the last picture is the one of the load question)
verdict() {
  local script_file="$1" errors="$2" markers="$3" stuck="${4:-0}" same="${5:-0}" final
  final=$(grep -E '^shot ' "$script_file" | tail -n1 | awk '{print $2}')
  if [ "$errors" != 0 ]; then echo ERRORS; elif [[ " $markers " != *" $final "* ]] || [ "$stuck" != 0 ] || [ "$same" != 0 ]; then echo INCOMPLETE; else echo ok; fi
}
error_pattern='FATAL|unresolved|unknown GP command|panic|Segmentation|Aborted|abort\(\)'
stuck_pattern="(stick|press)-until-file.*timed out"
