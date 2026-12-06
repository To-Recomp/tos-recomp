#!/usr/bin/env bash
# Run the game once with the performance counters on, keep every log, and pack them into one zip to send back.
#
#   ./run-test.sh [--threads 0|1|2] [--no-hw-fma] [--no-persistent] [--eager-flush] [--no-simd-light] [--cpu-vertex] [--gpu-light] [--gpu-xform] [--screenshots [SECONDS]] [--windowed] [--fresh-card] [--label NAME]
#
#   --threads N     GCRECOMP_GP_THREADS: 0 one thread (old path), 1 one render thread, 2 (default) parse thread + GL thread
#   --no-hw-fma     GCRECOMP_HW_FMA=0: software fused multiply-add instead of the CPU's FMA3
#   --eager-flush   GCRECOMP_GL_EAGER_FLUSH=1: a batch ends at every register change, as before (instead of only at a GL state change)
#   (the default run: the graphics card's vertex shader lights and transforms the vertices, GCRECOMP_GPU_XFORM=1 GCRECOMP_GPU_LIGHT=1)
#   --cpu-vertex    GCRECOMP_GPU_XFORM=0 GCRECOMP_GPU_LIGHT=0: the processor lights and transforms the vertices, as before the shader did
#   --gpu-light     the shader lights the vertices, the processor transforms them (GCRECOMP_GPU_XFORM=0 GCRECOMP_GPU_LIGHT=1)
#   --gpu-xform     the shader lights and transforms (the default; explicit, which also keeps the transform on a driver without GL_ARB_gpu_shader5)
#   --screenshots [S] a picture of the window every S seconds (default 5) into logs/<run>/shots/ (PPM, 4-6 MB each: for a short run)
#   --no-simd-light GCRECOMP_GP_SIMD_LIGHT=0: light one vertex at a time instead of four
#   --no-persistent GCRECOMP_GL_PERSISTENT=0: the old per-batch buffer uploads instead of the persistent mapped vertex/index buffers
#   --windowed      start in a window (fullscreen = false in settings.toml; edit settings.toml for good)
#   --fresh-card    start again from card/card-a.raw (otherwise the working card in work/ keeps your progress between runs)
#   --label NAME    a word in the result's name (the machine, the mode)
#
# Nothing is installed and nothing leaves this folder. The logs go to logs/<time>-<label>/ and result-<time>-<label>.zip (or
# .tar.gz when zip is missing) is the file to send back.
set -uo pipefail
cd "$(dirname "$0")"

threads=2; hw_fma=1; persistent=1; eager=0; simd=1; gpu_light=1; gpu_xform=1; xform_explicit=0; cpu_vertex=0; gpu_light_only=0; shots=0; windowed=0; fresh=0; label="test"
while [ $# -gt 0 ]; do
  case "$1" in
    --threads) threads="$2"; shift 2 ;;
    --no-hw-fma) hw_fma=0; shift ;;
    --no-persistent) persistent=0; shift ;;
    --eager-flush) eager=1; shift ;;
    --no-simd-light) simd=0; shift ;;
    --cpu-vertex) gpu_light=0; gpu_xform=0; cpu_vertex=1; shift ;;
    --gpu-light) gpu_light=1; gpu_xform=0; gpu_light_only=1; shift ;;
    --gpu-xform) gpu_light=1; gpu_xform=1; xform_explicit=1; shift ;;
    --screenshots) shots=300; shift; case "${1:-}" in ''|-*) ;; *) shots=$(( $1 * 60 )); shift ;; esac ;;
    --windowed) windowed=1; shift ;;
    --fresh-card) fresh=1; shift ;;
    --label) label="$2"; shift 2 ;;
    -h|--help) sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done

[ "$(uname -s)" = Linux ] && [ "$(uname -m)" = x86_64 ] || { echo "this build is for Linux x86-64" >&2; exit 1; }
[ -x bin/tos_game ] && [ -d game/files ] || { echo "bin/tos_game or game/files is missing: unpack the whole zip" >&2; exit 1; }

stamp="$(date +%Y%m%d-%H%M%S)"
run="logs/$stamp-$label"
mkdir -p "$run/diag" work
if [ "$fresh" = 1 ] || [ ! -f work/card-a.raw ]; then cp card/card-a.raw work/card-a.raw; fi
if [ "$windowed" = 1 ]; then printf '[video]\nfullscreen = false\nstats = "fps"\n' > settings.toml; fi

{
  echo "== run: threads=$threads hw_fma=$hw_fma persistent_buffers=$persistent eager_flush=$eager simd_light=$simd gpu_light=$gpu_light gpu_xform=$gpu_xform windowed=$windowed fresh_card=$fresh label=$label"
  echo "== date: $(date -Is)"
  echo "== uname: $(uname -a)"
  grep -E '^(PRETTY_NAME|VERSION)=' /etc/os-release 2>/dev/null
  echo "== session: ${XDG_SESSION_TYPE:-?} wayland=${WAYLAND_DISPLAY:-} x11=${DISPLAY:-}"
  echo "== cpu"; lscpu 2>/dev/null | grep -E 'Model name|^CPU\(s\)|Thread|Core|Socket|max MHz'
  echo "flags: $(grep -m1 '^flags' /proc/cpuinfo | tr ' ' '\n' | grep -x -E 'fma|avx|avx2|sse4_2' | sort -u | tr '\n' ' ')"
  echo "== memory"; free -m 2>/dev/null
  echo "== governor: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || echo ?)"
  echo "== gpu"; lspci 2>/dev/null | grep -i -E 'vga|3d|display'
  command -v glxinfo >/dev/null && glxinfo -B 2>/dev/null | grep -E 'renderer|OpenGL version|Device|Video memory' 
  command -v xrandr >/dev/null && [ -n "${DISPLAY:-}" ] && xrandr --current 2>/dev/null | grep -E ' connected|\*'
} > "$run/system.txt" 2>&1

export GCRECOMP_BENCH=1 GCRECOMP_BENCH_VSYNC=1 GCRECOMP_DIAG_DIR="$PWD/$run/diag" GCRECOMP_CARD_IMAGE="$PWD/work/card-a.raw"
[ "$shots" -gt 0 ] && { mkdir -p "$run/shots"; export TOS_SCREENSHOT_DIR="$PWD/$run/shots" GP_SHOT_EVERY="$shots"; }
export GCRECOMP_GP_THREADS="$threads" GCRECOMP_HW_FMA="$hw_fma" GCRECOMP_GL_PERSISTENT="$persistent" GCRECOMP_GL_EAGER_FLUSH="$eager" GCRECOMP_GP_SIMD_LIGHT="$simd"
# The default run leaves the two GPU variables unset: the runtime's own defaults (GPU lighting and transform, and no transform on a driver without
# GL_ARB_gpu_shader5); an option sets them. The launcher's environment does not reach the game here.
unset GCRECOMP_GPU_LIGHT GCRECOMP_GPU_XFORM
if [ "$cpu_vertex$gpu_light_only$xform_explicit" != 000 ]; then export GCRECOMP_GPU_LIGHT="$gpu_light" GCRECOMP_GPU_XFORM="$gpu_xform"; fi
# The in-game overlay (the fps counter of settings.toml: stats = "fps", and the F1 settings menu) exists only when the game has its
# manifest, and settings.toml / input.toml are read and saved (by the overlay too) only in the folder RECOMPLAUNCHER_DATA names:
# the launcher's start script (packaging/tos-start) exports both. The game also wants an unlimited stack.
export TOREC_MANIFEST="$PWD/recomplauncher.json" RECOMPLAUNCHER_DATA="$PWD"
ulimit -s unlimited 2>/dev/null || true

echo "Starting the game. Play to the scene you were asked to test, then quit the game normally (its menu or Alt+F4)."
echo "In the scene: F10 saves a diagnostic bundle (picture, EFB copies, counters), F9 records the next 30 frames (frames-*.gprec) so they can be replayed elsewhere. Both go to $run/diag."
echo "Logs: $run"
game_pid=
trap '[ -n "$game_pid" ] && kill -TERM "$game_pid" 2>/dev/null' INT TERM
bin/tos_game game/sys/main.dol game/files > "$run/game.log" 2>&1 &
game_pid=$!
# CPU use per thread and GPU load once a second (python3 only; ends by itself when the game exits)
watch_pid=
if command -v python3 >/dev/null; then
  python3 perf-watch.py --pid "$game_pid" --no-perf --out "$run/watch" < /dev/null > "$run/watch.log" 2>&1 &
  watch_pid=$!
fi
wait "$game_pid"; status=$?
trap - INT TERM
[ -n "$watch_pid" ] && { kill -INT "$watch_pid" 2>/dev/null; wait "$watch_pid" 2>/dev/null; }
echo "== game exited with status $status" >> "$run/system.txt"

python3 summarize.py "$run/game.log" "$run" > "$run/summary.txt" 2>&1 || true
cat "$run/summary.txt" 2>/dev/null

out="result-$stamp-$label"
if command -v zip >/dev/null; then zip -q -r "$out.zip" "$run" && echo "Send this file back: $PWD/$out.zip"
else tar -czf "$out.tar.gz" "$run" && echo "Send this file back: $PWD/$out.tar.gz"; fi
