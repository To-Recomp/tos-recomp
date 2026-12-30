#!/usr/bin/env bash
# Ask the game running on the Windows machine to close, the way the close button does, and say how it went.
#
#   scripts/stop-windows-game.sh [--host win] [--dest tos-win] [--force]
#
# The request is made by packaging/windows/close-game.ps1 in the logged-in user's session (a process started from SSH sits on another
# desktop and cannot see the game's window). Its answer is logs\<run>\close.txt, which is printed. --force ends the game by its
# process when it has not closed within 20 s (run-test.ps1's own guard takes a dump of a hung window by itself).
set -euo pipefail
host=win; dest=tos-win; force=0
while [ $# -gt 0 ]; do
  case "$1" in
    --host) host="$2"; shift 2 ;;
    --dest) dest="$2"; shift 2 ;;
    --force) force=1; shift ;;
    -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
ssh "$host" "Get-Process tos_game -ErrorAction SilentlyContinue | Out-Null; if (-not (Get-Process tos_game -ErrorAction SilentlyContinue)) { 'no game running'; exit 3 }" || { echo "[stop] no game running on $host"; exit 0; }
before="$(ssh "$host" "\$l=(Get-ChildItem '$dest/logs' -Directory | Sort-Object Name | Select-Object -Last 1).FullName; if (Test-Path \"\$l\\close.txt\") { (Get-Content \"\$l\\close.txt\").Count } else { 0 }" | tr -d '\r')"
ssh "$host" "powershell -NoProfile -ExecutionPolicy Bypass -File '$dest/start-in-session.ps1' -Script close-game.ps1 -TaskName TosClose" >/dev/null
for _ in $(seq 1 40); do
  sleep 1
  now="$(ssh "$host" "\$l=(Get-ChildItem '$dest/logs' -Directory | Sort-Object Name | Select-Object -Last 1).FullName; if (Test-Path \"\$l\\close.txt\") { (Get-Content \"\$l\\close.txt\").Count } else { 0 }" | tr -d '\r')"
  [ "${now:-0}" -gt "${before:-0}" ] && break
done
ssh "$host" "\$l=(Get-ChildItem '$dest/logs' -Directory | Sort-Object Name | Select-Object -Last 1).FullName; Get-Content \"\$l\\close.txt\" -Tail 1"
if ssh "$host" "if (Get-Process tos_game -ErrorAction SilentlyContinue) { exit 1 }"; then :; else
  if [ "$force" = 1 ]; then ssh "$host" "Stop-Process -Name tos_game -Force"; echo "[stop] the game did not close: ended by its process"; else echo "[stop] the game is still running (--force ends it)"; exit 1; fi
fi
