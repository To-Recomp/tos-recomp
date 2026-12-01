"""Synthetic tests for scripts/port-symbols.py (no game data): python3 -m unittest tests/test_port_symbols.py"""
import importlib.util
import os
import struct
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('ps', os.path.join(os.path.dirname(__file__), '..', 'scripts', 'port-symbols.py'))
ps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ps)

BLR = 0x4E800020
MFLR = 0x7C0802A6


def func(seed, n=12, bl_to=0):
    """A function body: distinct opcodes per seed, an immediate that differs between 'releases', a bl, blr."""
    ws = [MFLR, 0x9421FFE0]
    ws += [0x38600000 | (seed & 0xFFFF)]            # li r3,seed (immediate masked)
    ws += [0x7C632378 ^ (seed << 11 & 0x03E00000)] * 0 + [0x80030000 + 4 * (seed % 7)]
    for k in range(n - 6):
        ws.append(((20 + (seed + k) % 8) << 26) | ((seed * 31 + k * 7) & 0x03FFFFFF) & 0x03E00000 | 0x1000 | (k << 16 & 0x001F0000))
    ws += [0x48000001 | (bl_to & 0x03FFFFFC), BLR]
    return ws


def make_dol(path, base, words):
    data = b''.join(struct.pack('>I', w) for w in words)
    hdr = bytearray(0x100)
    struct.pack_into('>I', hdr, 0, 0x100)
    struct.pack_into('>I', hdr, 0x48, base)
    struct.pack_into('>I', hdr, 0x90, len(data))
    with open(path, 'wb') as f:
        f.write(bytes(hdr) + data)


class PortTest(unittest.TestCase):
    def test_moves_and_ignores_immediates(self):
        funcs = [func(s) for s in range(1, 9)]
        pad = [0x60000000] * 3
        a_words = sum(funcs, [])
        # target: another function in front (shifts everything), different immediates and bl targets
        b_funcs = [func(100)] + [[w ^ 0x4 if (w >> 26) == 14 else w for w in f] for f in funcs]
        b_funcs = [[(w & 0xFC000003) | 0x00001000 if (w >> 26) == 18 else w for w in f] for f in b_funcs]
        b_words = sum(b_funcs, [])
        with tempfile.TemporaryDirectory() as d:
            pa, pb = os.path.join(d, 'a.dol'), os.path.join(d, 'b.dol')
            make_dol(pa, 0x80003000, a_words)
            make_dol(pb, 0x80003000, b_words)
            src, dst = ps.Dol(pa), ps.Dol(pb)
            starts = [0x80003000 + 4 * sum(len(f) for f in funcs[:i]) for i in range(len(funcs))]
            m = ps.match_all(src, dst, starts)
            shift = 4 * len(b_funcs[0])
            for s in starts:
                self.assertEqual(m[s][0], s + shift)
                self.assertEqual(m[s][1], 'exact')

    def test_unknown_function_is_unmatched(self):
        a, b = func(1), func(2)
        with tempfile.TemporaryDirectory() as d:
            pa, pb = os.path.join(d, 'a.dol'), os.path.join(d, 'b.dol')
            make_dol(pa, 0x80003000, a)
            make_dol(pb, 0x80003000, b)
            m = ps.match_all(ps.Dol(pa), ps.Dol(pb), [0x80003000])
            self.assertEqual(m[0x80003000][1], 'unmatched')

    def test_rewrite_keeps_evidence(self):
        self.assertEqual(ps.rewrite('0x800F94A8,OSReport  # why', 0x800F94A8, 0x800F9490), '0x800F9490,OSReport  # why')
        self.assertEqual(ps.rewrite('8007F708', 0x8007F708, 0x8007F6F0), '8007F6F0')


if __name__ == '__main__':
    unittest.main()
