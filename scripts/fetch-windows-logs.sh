#!/usr/bin/env bash
# Fetch the logs of runs started by scripts/deploy-windows-game.sh (logs\<time>-<label>\ on the Windows machine) and say
# whether the game is still running there.
#
#   scripts/fetch-windows-logs.sh [--host win] [--dest tos-win] [--out DIR] [--with-diag]
#
#   --out DIR     where to put them (default ~/.local/share/tos-recomp/windows-logs); one folder per run
#   --with-diag   also fetch the F9/F10 diagnostic bundles (large: they hold pictures of the game)
#
# The logs hold game pictures only in the diag bundles; never commit any of it.
set -euo pipefail

host=win; dest=tos-win; out="${XDG_DATA_HOME:-$HOME/.local/share}/tos-recomp/windows-logs"; diag=0
while [ $# -gt 0 ]; do
  case "$1" in
    --host) host="$2"; shift 2 ;;
    --dest) dest="$2"; shift 2 ;;
    --out) out="$2"; shift 2 ;;
    --with-diag) diag=1; shift ;;
    -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
mkdir -p "$out"
if ssh "$host" "Get-Process tos_game -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Id" | grep -q '[0-9]'; then
  echo "[logs] the game is still running on $host: the logs below are partial"
fi
exclude=(); [ "$diag" = 1 ] || exclude=(--exclude diag/)
# a transfer that fails on a passing network error is repeated (rsync only sends what is missing)
for attempt in 1 2 3; do
  rsync -az "${exclude[@]}" "$host:$dest/logs/" "$out/" && break
  [ "$attempt" = 3 ] && { echo "[logs] the transfer failed three times" >&2; exit 1; }
  sleep 3
done
echo "[logs] in $out:"; ls -1 "$out"
