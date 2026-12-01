#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""scripts/port-symbols.py on synthetic DOLs (no game data): python3 tests/test_port_symbols.py"""
import os
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "..", "scripts", "port-symbols.py")


def dol(words, base):
    """A DOL with one text section holding `words` at `base`."""
    body = b"".join(struct.pack(">I", w) for w in words)
    hdr = bytearray(0x100)
    struct.pack_into(">I", hdr, 0x00, 0x100)       # section 0 file offset
    struct.pack_into(">I", hdr, 0x48, base)        # section 0 address
    struct.pack_into(">I", hdr, 0x90, len(body))   # section 0 size
    struct.pack_into(">I", hdr, 0xE0, base)
    return bytes(hdr) + body


def func(seed, n=14, call=0):
    """n words of distinct arithmetic ending in blr; `call` is a bl displacement that must not matter."""
    w = [0x7C0802A6, 0x9421FFE0]  # mflr r0; stwu r1,-0x20(r1)
    w += [0x38600000 | (seed * 7 + i) & 0xFFFF if i % 3 else 0x7C632A14 + (seed + i) % 5 * 0x20000 for i in range(n - 4)]
    w += [0x48000001 | ((call & 0xFFFFFF) << 2), 0x4E800020]
    return w


class PortSymbols(unittest.TestCase):
    def run_tool(self, ref_words, tgt_words, csv, extra=""):
        with tempfile.TemporaryDirectory() as d:
            for name, words, base in (("ref.dol", ref_words, 0x80003100), ("tgt.dol", tgt_words, 0x80003100)):
                open(os.path.join(d, name), "wb").write(dol(words, base))
            open(os.path.join(d, "ref.csv"), "w").write(csv)
            open(os.path.join(d, "ref.extra"), "w").write(extra)
            subprocess.run([sys.executable, TOOL, "--ref-dol", os.path.join(d, "ref.dol"), "--target-dol",
                            os.path.join(d, "tgt.dol"), "--ref-csv", os.path.join(d, "ref.csv"), "--ref-extra",
                            os.path.join(d, "ref.extra"), "--out-prefix", os.path.join(d, "out")], check=True)
            return (open(os.path.join(d, "out.csv")).read(), open(os.path.join(d, "out.extra_funcs.txt")).read())

    def test_moved_functions_keep_their_names(self):
        funcs = [func(s, call=s) for s in range(1, 7)]
        ref = [w for f in funcs for w in f]
        # target: an extra function in front shifts everything by 0x38 bytes; branch targets differ
        tgt = func(99) + [w for s, f in enumerate(funcs, 1) for w in func(s, call=s + 40)]
        shift = 4 * len(func(99))
        base = 0x80003100
        csv = "".join("0x%08X,Fn%d\n" % (base + 4 * sum(len(f) for f in funcs[:i]), i) for i in range(6))
        out, extra = self.run_tool(ref, tgt, csv, "%08X\n" % (base + 4 * sum(len(f) for f in funcs[:3])))
        for i in range(6):
            addr = base + 4 * sum(len(f) for f in funcs[:i]) + shift
            self.assertIn("0x%08X,Fn%d\n" % (addr, i), out)
        self.assertIn("%08X" % (base + 4 * sum(len(f) for f in funcs[:3]) + shift), extra)

    def test_function_absent_from_target_is_not_named(self):
        funcs = [func(s) for s in range(1, 5)]
        ref = [w for f in funcs for w in f]
        tgt = [w for f in funcs[:2] + funcs[3:] for w in f]  # function 2 removed
        base = 0x80003100
        csv = "".join("0x%08X,Fn%d\n" % (base + 4 * sum(len(f) for f in funcs[:i]), i) for i in range(4))
        out, _ = self.run_tool(ref, tgt, csv)
        self.assertNotIn(",Fn2", out)
        self.assertIn(",Fn3", out)


if __name__ == "__main__":
    unittest.main()
