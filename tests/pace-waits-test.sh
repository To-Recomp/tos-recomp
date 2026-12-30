#!/usr/bin/env bash
# scripts/pace-waits.py: a second place that sleeps once per frame only in the slow seconds shows up with 1.00 sleeps/frame there and 0.00 in the fluid ones, first in the
# table; the same for the places of the [idle] lines (three addresses).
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
grep -Eq '80367244 80123456 00000000 +1\.00 / +19\.20 ms +0\.00 / +0\.00 ms' <<<"$out"
grep -Eq '80367244 8007010C 00000000 +1\.00 / +20\.00 ms +1\.00 / +18\.00 ms' <<<"$out"
[ "$(grep -E '^80367244 ' <<<"$out" | head -1 | cut -d' ' -f2)" = 80123456 ]   # the place that grows most comes first

idle="$(mktemp)"; trap 'rm -f "$log" "$idle"' EXIT
{
  for t in 31 32; do      # fluid: 50 frames, the retrace wait idles 8 ms per frame
    echo "[pace] t=$t.0 period=20.00 frames=50 iv=20.00 work=2.00 over=0"
    echo "[idle] t=$t.0 80367244<8010602C<8007010C:50x400.0"
  done
  for t in 33 34; do      # slow: 25 frames, the same plus a semaphore wait of 12 ms per frame
    echo "[pace] t=$t.0 period=20.00 frames=25 iv=40.00 work=25.00 over=20"
    echo "[idle] t=$t.0 80367244<8010602C<8007010C:25x200.0 8037AAAA<80091234<80080000:25x300.0"
  done
} > "$idle"
out="$("$here/scripts/pace-waits.py" "$idle" --tag idle --from 30)"
echo "$out"
grep -Eq '^8037AAAA 80091234 80080000 +1\.00 / +12\.00 ms +0\.00 / +0\.00 ms' <<<"$out"
grep -Eq '^80367244 8010602C 8007010C +1\.00 / +8\.00 ms +1\.00 / +8\.00 ms' <<<"$out"
echo "pace-waits-test: ok"
