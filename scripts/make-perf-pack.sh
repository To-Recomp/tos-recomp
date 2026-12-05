#!/usr/bin/env bash
# Build a self-contained performance-test pack (a zip) from a prepared game folder, to run on another machine.
#
#   scripts/make-perf-pack.sh --data DIR --card FILE --perf-watch FILE --out ZIP
#
#   --data DIR         a prepared Linux game folder: bin/tos_game and game/ (the disc files tos-prepare extracted)
#   --card FILE        the memory card image the test starts from
#   --perf-watch FILE  gcrecomp/tools/perf-watch.py
#   --out ZIP          the pack to write
#
# The pack holds the game executable, the DISC FILES of the game and a memory card: it is for the owner of the discs, on a
# machine he owns. It is never to be published, committed or attached to a release (nothing derived from a game is distributed).
# On the other machine: unzip, ./run-test.sh, play, quit, send back the result-*.zip it writes (docs/DEVELOPING.md).
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
data=; card=; watch=; out=
while [ $# -gt 0 ]; do
  case "$1" in
    --data) data="$2"; shift 2 ;;
    --card) card="$2"; shift 2 ;;
    --perf-watch) watch="$2"; shift 2 ;;
    --out) out="$2"; shift 2 ;;
    -h|--help) sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
[ -n "$data" ] && [ -n "$card" ] && [ -n "$watch" ] && [ -n "$out" ] || { echo "--data, --card, --perf-watch and --out are required" >&2; exit 2; }
[ -x "$data/bin/tos_game" ] && [ -d "$data/game/files" ] || { echo "$data has no bin/tos_game or game/files" >&2; exit 2; }
[ -f "$card" ] && [ -f "$watch" ] || { echo "card or perf-watch.py not found" >&2; exit 2; }
command -v zip >/dev/null || { echo "zip is needed" >&2; exit 2; }

stage="$(mktemp -d "${TMPDIR:-/var/tmp}/perf-pack.XXXXXX")"
trap 'rm -rf "$stage"' EXIT
root="$stage/tos-perf-test"
mkdir -p "$root/bin" "$root/card" "$root/config"
# hard links when on one filesystem (the game folder is 2 GB), else copies
cp -al "$data/game" "$root/game" 2>/dev/null || cp -a "$data/game" "$root/game"
cp -al "$data/bin/tos_game" "$root/bin/tos_game" 2>/dev/null || cp -a "$data/bin/tos_game" "$root/bin/tos_game"
cp "$card" "$root/card/card-a.raw"
cp "$watch" "$root/perf-watch.py"
cp "$here/packaging/perf-test/run-test.sh" "$here/packaging/perf-test/summarize.py" "$here/packaging/perf-test/README.txt" "$root/"
cp "$here/packaging/recomplauncher.json" "$root/recomplauncher.json"  # the manifest the overlay reads
chmod +x "$root/run-test.sh" "$root/perf-watch.py" "$root/summarize.py" "$root/bin/tos_game"
printf '[video]\nfullscreen = false\nstats = "fps"\n' > "$root/settings.toml"
{
  echo "built: $(date -Is)"
  echo "tos-recomp: $(git -C "$here" rev-parse --short HEAD 2>/dev/null || echo ?)"
  echo "sha256 tos_game: $(sha256sum "$root/bin/tos_game" | cut -d' ' -f1)"
  echo "sha256 card: $(sha256sum "$root/card/card-a.raw" | cut -d' ' -f1)"
} > "$root/PACK-INFO.txt"

rm -f "$out"
(cd "$stage" && zip -q -r -1 -y "$out.tmp" tos-perf-test) && mv "$out.tmp.zip" "$out" 2>/dev/null || mv "$out.tmp" "$out"
echo "wrote $out ($(du -h "$out" | cut -f1))"
