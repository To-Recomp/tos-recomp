#!/usr/bin/env python3
"""Tests of scripts/port-symbols.py on synthetic DOLs (no game data): python3 tests/test_port_symbols.py"""
import importlib.util
import os
import struct
import sys
import tempfile
import unittest

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("ps", os.path.join(here, "..", "scripts", "port-symbols.py"))
ps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ps)

BLR = 0x4E800020


def lwz(rt, ra, d):
    return (32 << 26) | (rt << 21) | (ra << 16) | (d & 0xFFFF)


def bl(frm, to):
    return (18 << 26) | ((to - frm) & 0x03FFFFFC) | 1


def func(n, seed, base, calls_to):
    """A function of n words: prologue-less body whose words depend on seed, a call and a blr."""
    body = [(14 << 26) | ((3 + seed % 20) << 21) | (i * 7 + seed) for i in range(n - 2)]
    body[0] = lwz(3, 13, 0x100 + base % 0x40)          # a small-data offset: differs between builds
    body[1] = bl(base + 4, calls_to)
    return body + [BLR]


def dol(path, base, words):
    data = struct.pack(">%dI" % len(words), *words)
    hdr = bytearray(0x100)
    struct.pack_into(">I", hdr, 0, 0x100)                # text 0 file offset
    struct.pack_into(">I", hdr, 0x48, base)
    struct.pack_into(">I", hdr, 0x90, len(data))
    with open(path, "wb") as f:
        f.write(bytes(hdr) + data)


def image(shift_after, extra_gap):
    """Three long functions, two leaf functions, with `extra_gap` words inserted before the second leaf."""
    base = 0x80010000
    words, addrs = [], {}
    target = base
    for name, n, seed in (("A", 30, 1), ("B", 40, 2), ("C", 30, 3)):
        a = base + 4 * len(words)
        addrs[name] = a
        words += func(n, seed, a, target)
    addrs["leafX"] = base + 4 * len(words)
    words += [(14 << 26) | (3 << 21) | 5, BLR]
    words += [0x60000000] * extra_gap
    addrs["leafY"] = base + 4 * len(words)
    words += [(14 << 26) | (3 << 21) | 9, BLR]
    addrs["D"] = base + 4 * len(words)
    words += func(30, 4, addrs["D"], target)
    return base, words, addrs


class PortTest(unittest.TestCase):
    def test_places_by_content_not_address(self):
        rb, rw, ra = image(0, 0)
        tb, tw, ta = image(0, 4)
        # the target has a different small-data offset in every function and 4 more words before leafY
        tw = [w if (w >> 26) != 32 else w ^ 0x10 for w in tw]
        with tempfile.TemporaryDirectory() as d:
            r, t = os.path.join(d, "r.dol"), os.path.join(d, "t.dol")
            dol(r, rb, rw)
            dol(t, tb, tw)
            res = ps.port(ps.Image(ps.load_dol(r)), ps.Image(ps.load_dol(t)), list(ra.values()))
        for name in ra:
            self.assertEqual(res[ra[name]][0], ta[name], name)

    def test_function_that_changed_is_not_placed(self):
        rb, rw, ra = image(0, 0)
        tb, tw, ta = image(0, 0)
        i = (ta["B"] - tb) // 4 + 5
        tw[i] ^= 0x00200000                              # another register: not the same function
        with tempfile.TemporaryDirectory() as d:
            r, t = os.path.join(d, "r.dol"), os.path.join(d, "t.dol")
            dol(r, rb, rw)
            dol(t, tb, tw)
            res = ps.port(ps.Image(ps.load_dol(r)), ps.Image(ps.load_dol(t)), [ra["A"], ra["B"], ra["C"]])
        self.assertNotIn(ra["B"], res)
        self.assertEqual(res[ra["A"]][0], ta["A"])


if __name__ == "__main__":
    unittest.main()
