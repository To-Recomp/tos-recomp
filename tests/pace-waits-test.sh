#!/usr/bin/env bash
# scripts/pace-waits.py: a second place that sleeps once per frame only in the slow seconds shows up with 1.00 sleeps/frame there and 0.00 in the fluid ones.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
log="$(mktemp)"; trap 'rm -f "$log"' EXIT
{
  for t in 31 32 33; do   # fluid: 50 frames, one wait per frame, at 8007010C
    echo "[pace] t=$t.0 period=20.00 frames=50 iv=20.00 work=2.00 over=0"
    echo "[wait] t=$t.0 80367244<8007010C:50x900.0"
  done
  for t in 34 35; do      # slow: 25 frames, a wait at 8007010C and another at 80123456 per frame
    echo "[pace] t=$t.0 period=20.00 frames=25 iv=40.00 work=25.00 over=20"
    echo "[wait] t=$t.0 80367244<8007010C:25x500.0 80367244<80123456:25x480.0"
  done
} > "$log"
out="$("$here/scripts/pace-waits.py" "$log" --from 30)"
echo "$out"
grep -q '2 slow seconds (50 frames), 3 fluid seconds (150 frames)' <<<"$out"
grep -Eq '80367244 80123456 +1\.00 / +19\.20 ms +0\.00 / +0\.00 ms' <<<"$out"
grep -Eq '80367244 8007010C +1\.00 / +20\.00 ms +1\.00 / +18\.00 ms' <<<"$out"
echo "pace-waits-test: ok"
