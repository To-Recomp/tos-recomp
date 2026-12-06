#!/usr/bin/env bash
# The performance-test pack: scripts/make-perf-pack.sh builds the zip, run-test.sh runs from it with a stand-in game that prints
# [bench] lines, keeps its logs, summarises them and writes the result archive; the card the game gets is a copy.
#   tests/perf-pack.sh [path/to/perf-watch.py]
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
watch="${1:-$here/../gcrecomp/tools/perf-watch.py}"
[ -f "$watch" ] || { echo "SKIP: no perf-watch.py ($watch)"; exit 0; }
tmp="$(mktemp -d "${TMPDIR:-/var/tmp}/perf-pack-test.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT

mkdir -p "$tmp/data/bin" "$tmp/data/game/files" "$tmp/data/game/sys"
cat > "$tmp/data/bin/tos_game" <<'STUB'
#!/usr/bin/env bash
# a stand-in: checks its arguments and environment, writes the card, prints bench lines
[ "$1" = game/sys/main.dol ] && [ "$2" = game/files ] || { echo "bad arguments: $*" >&2; exit 3; }
[ "$GCRECOMP_BENCH" = 1 ] && [ "$GCRECOMP_GP_THREADS" = "${EXPECT_THREADS:-2}" ] && [ -f "$GCRECOMP_CARD_IMAGE" ] && [ "$RECOMPLAUNCHER_DATA" = "$PWD" ] && [ -f "$TOREC_MANIFEST" ] && [ -f "$RECOMPLAUNCHER_DATA/settings.toml" ] || { echo "bad environment" >&2; exit 4; }
echo played >> "$GCRECOMP_CARD_IMAGE"
echo x > "$GCRECOMP_DIAG_DIR/frames-test.gprec"; mkdir -p "$GCRECOMP_DIAG_DIR/diag-1-test"
echo "[env] shots=${TOS_SCREENSHOT_DIR:+yes}${GP_SHOT_EVERY:-} xform=${GCRECOMP_GPU_XFORM-default} light=${GCRECOMP_GPU_LIGHT-default}"
for t in 1 2 3; do
  echo "[bench] t=$t.0 fps=$((60 - t * 10)).00 retrace=59.99 draws=$((t * 100000)) verts=1 parse_ms=100 draw_ms=50 cpu=60% idle=40% gpuxform_draws=$((t * 90000)) gpuxform_fallback_draws=$((t * 10000)) gpuxform_fb_tex_matrix_index=0 gpuxform_fb_primitive=$((t * 10000)) gpuxform_fb_other=0"
  sleep 1
done
STUB
chmod +x "$tmp/data/bin/tos_game"
echo "card" > "$tmp/card.raw"

"$here/scripts/make-perf-pack.sh" --data "$tmp/data" --card "$tmp/card.raw" --perf-watch "$watch" --out "$tmp/pack.zip" > /dev/null
(cd "$tmp" && unzip -q pack.zip)
cd "$tmp/tos-perf-test"
test -f PACK-INFO.txt && test -f card/card-a.raw && test -x run-test.sh

./run-test.sh --label unit --threads 2 > "$tmp/run.out" 2>&1 || { cat "$tmp/run.out"; echo "FAIL: run-test.sh"; exit 1; }
run="$(ls -d logs/*-unit)"
grep -q '^\[bench\]' "$run/game.log" || { echo "FAIL: no bench lines in the log"; exit 1; }
grep -q 'threads=2' "$run/system.txt" || { echo "FAIL: system.txt does not name the mode"; exit 1; }
grep -q 'mean fps: 40.0' "$run/summary.txt" || { cat "$run/summary.txt"; echo "FAIL: summary"; exit 1; }
test -f "$run/watch/watch.csv" || { echo "FAIL: no CPU log"; exit 1; }
res="$(compgen -G "result-*-unit.*" | head -1 || true)"
[ -n "$res" ] || { echo "FAIL: no result archive"; exit 1; }
cmp -s card/card-a.raw "$tmp/card.raw" || { echo "FAIL: the original card was modified"; exit 1; }
grep -q played work/card-a.raw || { echo "FAIL: the game did not get the working card"; exit 1; }
grep -q '^\[env\] shots= xform=default light=default' "$run/game.log" || { echo "FAIL: the plain run set a GPU variable"; exit 1; }
grep -q 'GPU transform: 270000 draws' "$run/summary.txt" || { cat "$run/summary.txt"; echo "FAIL: summary of the GPU transform"; exit 1; }
grep -q 'captures: 1 F10 bundle(s), 1 F9 recording(s)' "$run/summary.txt" || { cat "$run/summary.txt"; echo "FAIL: captures not listed"; exit 1; }
# --cpu-vertex switches both off; --gpu-light is the lighting alone; --gpu-xform is the whole mode
./run-test.sh --label cpu --cpu-vertex > "$tmp/run-cpu.out" 2>&1 || { cat "$tmp/run-cpu.out"; echo "FAIL: run-test.sh --cpu-vertex"; exit 1; }
grep -q '^\[env\] shots= xform=0 light=0' logs/*-cpu/game.log || { echo "FAIL: --cpu-vertex"; exit 1; }
./run-test.sh --label lo --gpu-light > "$tmp/run-lo.out" 2>&1 || { cat "$tmp/run-lo.out"; echo "FAIL: --gpu-light"; exit 1; }
grep -q '^\[env\] shots= xform=0 light=1' logs/*-lo/game.log || { echo "FAIL: --gpu-light is not the lighting alone"; exit 1; }
./run-test.sh --label xf --gpu-xform --screenshots 1 > "$tmp/run-xf.out" 2>&1 || { cat "$tmp/run-xf.out"; echo "FAIL: run-test.sh --gpu-xform"; exit 1; }
grep -q '^\[env\] shots=yes60 xform=1 light=1' logs/*-xf/game.log || { echo "FAIL: --gpu-xform did not set GCRECOMP_GPU_XFORM and GCRECOMP_GPU_LIGHT"; exit 1; }
echo "perf-pack test passed ($res)"
