#!/usr/bin/env bash
# Watch a game started by scripts/deploy-windows-game.sh and print one line when something happens, then exit:
#   EXITED   tos_game is gone (checked twice, ten seconds apart)
#   FREEZE   the presented-frame counter of the newest run's game.err.log has not moved for --stuck seconds, or Windows flags
#            the window as not responding
#
#   scripts/watch-windows-game.sh [--host win] [--dest tos-win] [--every 15] [--stuck 45]
#
# It only reads: nothing is started, stopped or changed on the Windows machine.
set -uo pipefail

host=win; dest=tos-win; every=15; stuck=45
while [ $# -gt 0 ]; do
  case "$1" in
    --host) host="$2"; shift 2 ;;
    --dest) dest="$2"; shift 2 ;;
    --every) every="$2"; shift 2 ;;
    --stuck) stuck="$2"; shift 2 ;;
    -h|--help) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done

probe() {
  ssh -o ConnectTimeout=10 -o BatchMode=yes "$host" "\$p = Get-Process tos_game -ErrorAction SilentlyContinue
if (-not \$p) { 'EXITED' } else {
  \$l = (Get-ChildItem '$dest/logs' -Directory | Sort-Object Name | Select-Object -Last 1).FullName
  \$b = Get-Content \"\$l\\game.err.log\" -Tail 12 | Where-Object { \$_ -match '\\[bench\\]' } | Select-Object -Last 1   # [bench] is followed by [wait], [idle], [pace]
  \$n = if (\$b -match 'presented=(\\d+)') { \$Matches[1] } else { 'none' }
  'P=' + \$n + ' ' + \$(if (\$p.Responding) { 'ok' } else { 'NOTRESPONDING' }) }" 2>&1 | tr -d '\r' | head -1
}

last=; since=$(date +%s)
while true; do
  out="$(probe)"
  case "$out" in
    EXITED)
      sleep 10
      [ "$(probe)" = EXITED ] && { echo EXITED; exit 0; } ;;
    P=*)
      cur="${out%% *}"
      [ "$cur" != "$last" ] && { last="$cur"; since=$(date +%s); }
      case "$out" in *NOTRESPONDING) echo "FREEZE the window is not responding ($out)"; exit 0 ;; esac
      [ $(( $(date +%s) - since )) -ge "$stuck" ] && { echo "FREEZE presented stuck at $cur for $(( $(date +%s) - since )) s"; exit 0; } ;;
    *) echo "WATCH-ERR $out" ;;
  esac
  sleep "$every"
done
