#!/usr/bin/env bash
# scripts/verify-releases.sh --dry-run lists the runs without building anything: the six other releases, the cases that exist
# for each, and refuses an unknown release. (The runs themselves need the discs: docs/DEVELOPING.md, "Other releases".)
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
out="$("$here/scripts/verify-releases.sh" --dry-run)"
echo "$out"
n=$(echo "$out" | wc -l)
[ "$n" = 14 ] || { echo "FAILED: expected 14 runs, got $n"; exit 1; }
echo "$out" | grep -q '^gtoj own ' || { echo "FAILED: no Japanese own-save run"; exit 1; }
echo "$out" | grep -q '^gtoj battle' || { echo "FAILED: no Japanese battle run"; exit 1; }
[ "$("$here/scripts/verify-releases.sh" --dry-run --releases gqsd --cases own)" = "gqsd own (GQSD, EUR/DL-DOL-GQSD-NOE)" ] || { echo "FAILED: --cases filter"; exit 1; }
if "$here/scripts/verify-releases.sh" --dry-run --releases nope 2>/dev/null; then echo "FAILED: unknown release accepted"; exit 1; fi
wout="$("$here/scripts/verify-releases-windows.sh" --dry-run)"
wn=$(echo "$wout" | wc -l)
[ "$wn" = 16 ] || { echo "FAILED: the Windows plan has $wn runs, expected 16 (the French release too)"; exit 1; }
echo "$wout" | grep -q '^gqsf battle ' || { echo "FAILED: no French run in the Windows plan"; exit 1; }
if "$here/scripts/verify-releases-windows.sh" --dry-run --dest tos-win 2>/dev/null; then echo "FAILED: the player's install was accepted as the test folder"; exit 1; fi
echo "ok"
