#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests scripts/port-symbols.py on synthetic code (no game data): a source DOL whose functions reappear shifted,
with other immediates and one inserted function, in a target DOL. Needs tools/sdk-identify (sibling checkout or
$SDK_IDENTIFY); skipped without it.   python3 tests/port-symbols-test.py"""
import importlib.util
import os
import random
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "scripts", "port-symbols.py")
IDENTIFY = os.environ.get("SDK_IDENTIFY") or os.path.join(HERE, "..", "..", "tools", "sdk-identify", "identify.py")

MFLR, STWU, MTLR, ADDI_SP, BLR = 0x7C0802A6, 0x9421FFF0, 0x7C0803A6, 0x38210010, 0x4E800020
FORMS = [0x7C000214, 0x7C000050, 0x7C000038, 0x7C000378, 0x7C000278, 0x7C0001D6, 0x7C0003D6, 0x7C000030]


def body(seed, n=12, imm=0x10, calls=()):
    rnd = random.Random(seed)
    w = [MFLR, STWU]
    for _ in range(n):
        w.append(rnd.choice(FORMS) | rnd.randrange(32) << 21 | rnd.randrange(32) << 16 | rnd.randrange(32) << 11)
    w.append(0x38600000 | imm)  # li r3,imm: the immediate differs between builds
    w += [("call", c) for c in calls]
    return w + [MTLR, ADDI_SP, BLR]


def link(funcs, base=0x80003100):
    addrs, a = {}, base
    for name, words in funcs:
        addrs[name] = a
        a += 4 * len(words)
    out, a = [], base
    for name, words in funcs:
        for w in words:
            if isinstance(w, tuple):
                w = 0x48000001 | ((addrs[w[1]] - a) & 0x03FFFFFC)
            out.append(w)
            a += 4
    return out, addrs


def write_dol(path, code, base=0x80003100):
    text = struct.pack(">%dI" % len(code), *code)
    offs, addrs, sizes = [0] * 18, [0] * 18, [0] * 18
    offs[0], addrs[0], sizes[0] = 0x100, base, len(text)
    head = struct.pack(">18I", *offs) + struct.pack(">18I", *addrs) + struct.pack(">18I", *sizes)
    with open(path, "wb") as f:
        f.write(head.ljust(0x100, b"\0") + text)


@unittest.skipUnless(os.path.exists(IDENTIFY), "tools/sdk-identify not found")
class PortTests(unittest.TestCase):
    def test_names_move_with_their_bodies_and_extra_funcs_are_ported(self):
        names = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot"]
        src = [(n, body(i, calls=([names[i - 1]] if i else []))) for i, n in enumerate(names)]
        # target: a new function first, the same bodies with another immediate, base moved
        tgt = [("New", body(99))] + [(n, body(i, imm=0x20, calls=([names[i - 1]] if i else []))) for i, n in enumerate(names)]
        scode, saddr = link(src)
        tcode, taddr = link(tgt, 0x80004000)
        with tempfile.TemporaryDirectory() as tmp:
            sd, td, out = (os.path.join(tmp, x) for x in ("src.dol", "tgt.dol", "out"))
            os.mkdir(out)
            write_dol(sd, scode)
            write_dol(td, tcode, 0x80004000)
            with open(os.path.join(tmp, "src.csv"), "w") as f:
                for n in names:
                    f.write("0x%08X,%s\n" % (saddr[n], n))
            with open(os.path.join(tmp, "src.matches.tsv"), "w") as f:
                f.write("address\tname\tmethod\tscore\tstart_ok\tagreed\tunit\treference\n")
                for n in names:
                    f.write("0x%08X\t%s\texact\t1.0\t1\t1\tdolphin/os/OS.c\tx\n" % (saddr[n], n))
            with open(os.path.join(tmp, "src.extra"), "w") as f:
                f.write("%08X\n" % saddr["Delta"])
            subprocess.run([sys.executable, SCRIPT, "--identify", IDENTIFY, "--source-dol", sd, "--source-csv",
                            os.path.join(tmp, "src.csv"), "--source-matches", os.path.join(tmp, "src.matches.tsv"),
                            "--target-dol", td, "--target-id", "TEST", "--out", out, "--source-extra",
                            os.path.join(tmp, "src.extra")], check=True, stderr=subprocess.DEVNULL)
            got = {}
            for line in open(os.path.join(out, "TEST.csv")):
                if not line.startswith("#"):
                    a, n = line.strip().split(",")
                    got[n] = int(a, 16)
            self.assertEqual(got, {n: taddr[n] for n in names})
            self.assertEqual([int(x, 16) for x in open(os.path.join(out, "TEST.extra_funcs.txt")).read().split()],
                             [taddr["Delta"]])


if __name__ == "__main__":
    unittest.main()
