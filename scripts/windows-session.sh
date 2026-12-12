#!/usr/bin/env bash
# One test session on the Windows machine, start to finish: start the game (already sent with deploy-windows-game.sh), let the
# player play for N minutes, let the game close itself, fetch the logs and print how the run went.
#
#   scripts/windows-session.sh [--minutes 5] [--label NAME] [--options 'A=1;B=2'] [--vsync on|off|keep] [--no-sample] [--script FILE] [--host win] [--dest tos-win]
#
# Needs the game on the Windows machine (scripts/deploy-windows-game.sh --pack DIR --no-start once per build). The game closes by itself
# after --minutes (packaging/windows/run-test.ps1); if its window freezes before that, this script says so, asks for a close and fetches
# what there is. The player does not have to do anything but play. Logs: ~/.local/share/tos-recomp/windows-logs/<run>/.
set -uo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
minutes=5; label=session; options=; vsync=keep; host=win; dest=tos-win; nosample=(); scriptarg=()
while [ $# -gt 0 ]; do
  case "$1" in
    --minutes) minutes="$2"; shift 2 ;;
    --label) label="$2"; shift 2 ;;
    --options) options="$2"; shift 2 ;;
    --vsync) vsync="$2"; shift 2 ;;
    --no-sample) nosample=(--no-sample); shift ;;
    --script) scriptarg=(--script "$2"); shift 2 ;;
    --host) host="$2"; shift 2 ;;
    --dest) dest="$2"; shift 2 ;;
    -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
"$here/scripts/deploy-windows-game.sh" --no-send --host "$host" --dest "$dest" --label "$label" --options "$options" --vsync "$vsync" --minutes "$minutes" "${nosample[@]}" "${scriptarg[@]}" || exit 1
sleep 20
echo "[session] playing: the game closes by itself after $minutes min"
# The watcher ends on EXITED or FREEZE; the game's own timer ends it at $minutes, the watcher is only a safety net.
result="$("$here/scripts/watch-windows-game.sh" --host "$host" --dest "$dest" 2>&1 | head -1)"
echo "[session] $result"
case "$result" in
  FREEZE*) "$here/scripts/stop-windows-game.sh" --host "$host" --dest "$dest" || true ;;
esac
"$here/scripts/fetch-windows-logs.sh" --host "$host" --dest "$dest" >/dev/null
run="$(ls -1 "${XDG_DATA_HOME:-$HOME/.local/share}/tos-recomp/windows-logs" | grep -- "-$label\$" | tail -1)"
d="${XDG_DATA_HOME:-$HOME/.local/share}/tos-recomp/windows-logs/$run"
echo "[session] run $run"
for f in close.txt hang.txt exit-code.txt; do [ -f "$d/$f" ] && { echo "--- $f"; tr -d '\r\357\273\277' < "$d/$f" | cut -c1-200; }; done
"$here/scripts/summarize-windows-logs.py" --from 20 --last 1
