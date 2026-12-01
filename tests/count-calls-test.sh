#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# scripts/count-calls.py on synthetic generated code (no game data): only the unnamed func_XXXXXXXX of the range are
# instrumented, a named function after an instrumented one does not leak into its instruction count, the counts reach
# the CALLS_FILE of a program that leaves through _exit, and `report` lists them most called first and skips named addresses.
#
#   tests/count-calls-test.sh        (needs python3 and a C++ compiler)
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
gen="$work/gen"; mkdir -p "$gen"
cat > "$gen/recomp_funcs.h" <<'H'
struct PPCContext; struct Memory;
void func_80100000(PPCContext*, Memory*); void func_80100010(PPCContext*, Memory*);
void func_90000000(PPCContext*, Memory*); void NamedOne(PPCContext*, Memory*);
H
cat > "$gen/recomp_0000.cpp" <<'C'
#include "recomp_common.h"
#include "recomp_funcs.h"

// ---- func_80100000 @ 0x80100000 ----
void func_80100000(PPCContext* ctx, Memory* mem) {
    // 0x80100000: li
    // 0x80100004: blr
}

// ---- NamedOne @ 0x80100008 ----
void NamedOne(PPCContext* ctx, Memory* mem) {
    // 0x80100008: li
    // 0x8010000C: li
    // 0x80100010: blr
}

// ---- func_80100010 @ 0x80100010 ----
void func_80100010(PPCContext* ctx, Memory* mem) {
    // 0x80100010: blr
}

// ---- func_90000000 @ 0x90000000 ----
void func_90000000(PPCContext* ctx, Memory* mem) {
    // 0x90000000: blr
}
C
printf '#pragma once\n#include <cstdint>\n' > "$gen/recomp_common.h"
python3 "$here/scripts/count-calls.py" instrument "$gen" --range 0x80100000:0x80200000 --map "$work/calls.map" | grep -q "instrumented 2 functions"
grep -q "g_recomp_calls\[0\]" "$gen/recomp_0000.cpp"; grep -q "g_recomp_calls\[1\]" "$gen/recomp_0000.cpp"
! grep -q "g_recomp_calls\[2\]" "$gen/recomp_0000.cpp"       # func_90000000 is outside the range
[ "$(cut -f2 "$work/calls.map" | tr '\n' ' ')" = "2 1 " ]      # insn counts: NamedOne's two do not leak into func_80100000
cat > "$work/main.cpp" <<'M'
#include <unistd.h>
#include "recomp_funcs.h"
int main() { for (int i = 0; i < 5; ++i) func_80100010(nullptr, nullptr); func_80100000(nullptr, nullptr); _exit(0); }
M
c++ -std=c++17 -I"$gen" "$work/main.cpp" "$gen"/recomp_0000.cpp "$gen"/recomp_calls.cpp -o "$work/prog"
CALLS_FILE="$work/calls.bin" "$work/prog"
out="$(python3 "$here/scripts/count-calls.py" report "$work/calls.map" "$work/calls.bin")"
echo "$out" | sed -n 2p | grep -q "5  0x80100010"
echo "$out" | sed -n 3p | grep -q "1  0x80100000"
printf '0x80100010,Known\n' > "$work/names.csv"
out="$(python3 "$here/scripts/count-calls.py" report "$work/calls.map" "$work/calls.bin" --csv "$work/names.csv")"
! echo "$out" | grep -q 80100010
echo "count-calls-test: ok"
