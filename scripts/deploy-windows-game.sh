#!/usr/bin/env bash
# Send a Windows game pack to a Windows machine over SSH and start it in the user's desktop session.
# Needs the SSH setup of the remote-access repository (an alias such as `win`, rsync from MSYS2 on the Windows side).
#
#   scripts/deploy-windows-game.sh --pack DIR [--disc DIR] [--host win] [--dest tos-win] [--label NAME] [--no-start] [--no-sample] [--script FILE]
#
#   --pack DIR    the folder scripts/build-windows-game.sh wrote (bin/tos_game.exe, recomplauncher.json)
#   --disc DIR    the extracted disc 1 (sys/, files/, manifest.tsv, paths.tsv): sent to <dest>/game (default extracted/disc1)
#   --host H      the SSH alias of the Windows machine (default win)
#   --dest D      folder on the Windows machine, relative to the user's home (default tos-win). Not C:\...: rsync would
#                 read that as a host name.
#   --label NAME  a word in the log folder's name (default windows)
#   --minutes N   the game closes itself after N minutes and the logs of the run say how it went (default 5; 0: no limit)
#   --options S   'NAME=VALUE;NAME=VALUE': environment variables for the game (see packaging/windows/run-test.ps1)
#   --vsync V     on, off or keep (default): v-sync in settings.toml
#   --no-sample   do not sample the graphics card and the threads during the run (no gpu.csv, threads.csv): tells whether the sampling disturbs the game
#   --script FILE a scripted-input file (gcrecomp docs/INPUT_SCRIPT.md, e.g. tests/input-scripts/gqsf-world-map-battle.txt): sent to <dest> and run by the game (TOS_SCRIPT),
#                 so a run plays the same route without anyone at the keyboard
#   --no-send     only start the game: what is on the Windows machine is already the build to run (--pack is then not needed)
#   --no-start    only send; do not start the game
#
# The game starts through a one-shot scheduled task (packaging/windows/start-in-session.ps1) that runs in the logged-in user's session (an SSH session has no desktop,
# so a program started from it would have no window). When nobody is signed in it goes through top-recomp's tools/win_console.ps1 (TOP_RECOMP_DIR,
# default ../top-recomp; sent along) on the sign-in screen's desktop, and this script then returns when the game has ended; without that file a
# signed-in user is needed. The logs of the run are fetched afterwards with scripts/fetch-windows-logs.sh. The pack holds the disc files and the
# generated game: it is for the owner of the discs, on his own machines; never commit it or put it in a release.
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
pack=; disc="$here/extracted/disc1"; host=win; dest=tos-win; label=windows; start=1; options=; vsync=keep; minutes=5; send=1; sample=1; script=
while [ $# -gt 0 ]; do
  case "$1" in
    --pack) pack="$2"; shift 2 ;;
    --disc) disc="$2"; shift 2 ;;
    --host) host="$2"; shift 2 ;;
    --dest) dest="$2"; shift 2 ;;
    --label) label="$2"; shift 2 ;;
    --script) script="$2"; shift 2 ;;
    --minutes) minutes="$2"; shift 2 ;;
    --options) options="$2"; shift 2 ;;
    --vsync) vsync="$2"; shift 2 ;;
    --no-sample) sample=0; shift ;;
    --no-send) send=0; shift ;;
    --no-start) start=0; shift ;;
    -h|--help) sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
if [ "$send" = 1 ]; then
  [ -n "$pack" ] && [ -f "$pack/bin/tos_game.exe" ] || { echo "--pack must hold bin/tos_game.exe" >&2; exit 2; }
  [ -d "$disc/sys" ] && [ -d "$disc/files" ] || { echo "$disc has no sys/ and files/" >&2; exit 2; }
fi
case "$dest" in [A-Za-z]:*|/*) echo "--dest is relative to the Windows home, not '$dest'" >&2; exit 2 ;; esac

if [ "$send" = 1 ]; then
  nice -n 19 ssh "$host" "New-Item -ItemType Directory -Force '$dest/bin','$dest/game' | Out-Null"
  nice -n 19 rsync -az --partial "$pack/bin/tos_game.exe" "$host:$dest/bin/"
  console="${TOP_RECOMP_DIR:-$here/../top-recomp}/tools/win_console.ps1"
  [ -f "$console" ] || console=
  nice -n 19 rsync -az "$pack/recomplauncher.json" "$here"/packaging/windows/*.ps1 ${console:+"$console"} "$host:$dest/"
  nice -n 19 rsync -a --partial --info=stats1 "$disc/sys" "$disc/files" "$disc/manifest.tsv" "$disc/paths.tsv" "$host:$dest/game/"
  echo "[deploy] sent to $host:$dest"
fi
[ "$start" = 1 ] || exit 0

# start-in-session.ps1 registers a one-shot task that runs run-test.ps1 as the logged-in user, in that user's session.
extra=""; [ -z "$options" ] || extra=" -Options '$options'"
[ "$sample" = 1 ] || extra="$extra -NoSample"
input=
if [ -n "$script" ]; then
  [ -f "$script" ] || { echo "no script $script" >&2; exit 2; }
  nice -n 19 rsync -az "$script" "$host:$dest/"
  input="$(basename "$script")"
  extra="$extra -InputScript '$input'"
fi
# Is somebody signed in at the console? (the test win_console.ps1 makes itself)
signed="$(ssh "$host" "@(Get-Process explorer -ErrorAction SilentlyContinue | Where-Object { \$_.SessionId -ne 0 }).Count" | tr -d '\r')"
if [ "$signed" = 0 ]; then
  ssh "$host" "Test-Path '$dest/win_console.ps1'" | grep -q True || { echo "nobody is signed in on $host and $dest/win_console.ps1 is missing (send with TOP_RECOMP_DIR set)" >&2; exit 1; }
  args="'-Label','$label','-Vsync','$vsync','-Minutes','$minutes'"
  [ "$sample" = 1 ] || args="$args,'-NoSample'"
  [ -z "$input" ] || args="$args,'-InputScript','$input'"
  [ -z "$options" ] || args="$args,'-Options','$options'"
  timeout=$(awk -v m="$minutes" 'BEGIN { print (m > 0 ? int(m * 60) + 300 : 86400) }')
  echo "[deploy] nobody is signed in on $host: playing on the console until the game ends"
  ssh "$host" "Set-Location '$dest'; & ./win_console.ps1 -Script ./run-test.ps1 -ScriptArgs $args -TimeoutS $timeout"
else
  ssh "$host" "powershell -NoProfile -ExecutionPolicy Bypass -File '$dest/start-in-session.ps1' -Label $label$extra -Vsync $vsync -Minutes $minutes"
  echo "[deploy] started on $host; when the session is over: scripts/fetch-windows-logs.sh --host $host --dest $dest"
fi
