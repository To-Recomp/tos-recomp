#!/usr/bin/env python3
"""Tests for port-symbols.py on synthetic DOLs (no game data): python3 scripts/test_port_symbols.py"""
import importlib.util
import os
import random
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, 'port-symbols.py')
spec = importlib.util.spec_from_file_location('port_symbols', SCRIPT)
ps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ps)

BASE = 0x80003100
BLR = 0x4E800020


def bl(frm, to):
    return 0x48000001 | ((to - frm) & 0x03FFFFFC)


def make_dol(path, words):
    hdr = bytearray(0x100)
    struct.pack_into('>I', hdr, 0, 0x100)          # text 0 file offset
    struct.pack_into('>I', hdr, 0x48, BASE)        # text 0 address
    struct.pack_into('>I', hdr, 0x90, len(words) * 4)
    open(path, 'wb').write(bytes(hdr) + struct.pack('>%dI' % len(words), *words))


def function(rng, n, call_to=None, at=0):
    """A prologue, n random ALU words, an optional call at address `at` + position, an epilogue, blr."""
    body = [0x9421FFF0, 0x7C0802A6]
    body += [rng.choice([0x7C632214, 0x7C842A14, 0x7CA42B78, 0x54630036]) ^ (rng.randrange(32) << 21) for _ in range(n)]
    if call_to is not None:
        body.append(bl(at + 4 * len(body), call_to))
    return body + [0x80010014, 0x7C0803A6, 0x38210010, BLR]


class PortSymbols(unittest.TestCase):
    def build(self, extra_words):
        """Two images of the same three functions; in the second, the middle one has `extra_words` more words,
        which moves the third. The first function calls the third, so its call target changes as well."""
        out = []
        for extra in (0, extra_words):
            sizes = [12, 20 + extra, 16]
            lens = [sizes[0] + 7, sizes[1] + 6, sizes[2] + 6]   # prologue 2, body, call (first only), epilogue 4
            addrs = [BASE, BASE + 4 * lens[0], BASE + 4 * (lens[0] + lens[1])]
            # one random stream per function, so the extra words of the middle one leave the others unchanged
            words = (function(random.Random(1), sizes[0], call_to=addrs[2], at=addrs[0])
                     + function(random.Random(2), sizes[1]) + function(random.Random(3), sizes[2]))
            assert len(words) == sum(lens)
            out.append((words, addrs))
        return out

    def test_names_follow_code_that_moved(self):
        (wa, aa), (wb, ab) = self.build(3)
        self.assertNotEqual(aa[2], ab[2])
        with tempfile.TemporaryDirectory() as d:
            fa, fb = os.path.join(d, 'a.dol'), os.path.join(d, 'b.dol')
            make_dol(fa, wa)
            make_dol(fb, wb)
            csv = os.path.join(d, 'A.csv')
            open(csv, 'w').write('# c\n0x%08X,First\n0x%08X,Third\n' % (aa[0], aa[2]))
            man = os.path.join(d, 'A.manual.csv')
            open(man, 'w').write('0x%08X,Second  # evidence\n' % aa[1])
            ex = os.path.join(d, 'A.extra.txt')
            open(ex, 'w').write('%08X\n' % aa[2])
            pre = os.path.join(d, 'B')
            subprocess.run([sys.executable, SCRIPT, '--from-dol', fa, '--to-dol', fb, '--csv', csv, '--csv', man,
                            '--extra-funcs', ex, '--out-prefix', pre], check=True, capture_output=True)
            lines = [l for l in open(pre + '.csv') if not l.startswith('#')]
            self.assertEqual(lines, ['0x%08X,First\n' % ab[0], '0x%08X,Third\n' % ab[2]])
            self.assertEqual([l for l in open(pre + '.manual.csv') if not l.startswith('#')],
                             ['0x%08X,Second  # evidence\n' % ab[1]])
            self.assertEqual(open(pre + '.extra_funcs.txt').read(), '%08X\n' % ab[2])

    def test_changed_function_is_dropped(self):
        (wa, aa), (wb, ab) = self.build(0)
        # rewrite most of the second function in the new image: its name must not be carried over
        for k in range((ab[1] - BASE) // 4 + 2, (ab[2] - BASE) // 4 - 6):
            wb[k] = 0x60000000
        with tempfile.TemporaryDirectory() as d:
            fa, fb = os.path.join(d, 'a.dol'), os.path.join(d, 'b.dol')
            make_dol(fa, wa)
            make_dol(fb, wb)
            csv = os.path.join(d, 'A.csv')
            open(csv, 'w').write('0x%08X,Second\n' % aa[1])
            r = subprocess.run([sys.executable, SCRIPT, '--from-dol', fa, '--to-dol', fb, '--csv', csv,
                                '--out-prefix', os.path.join(d, 'B')], check=True, capture_output=True, text=True)
            self.assertIn('dropped', r.stderr)
            self.assertEqual([l for l in open(os.path.join(d, 'B.csv')) if not l.startswith('#')], [])

    def test_mask_ignores_branch_targets_and_data_addresses(self):
        self.assertEqual(ps.mask_word(bl(0x80010000, 0x80020000)), ps.mask_word(bl(0x80010000, 0x80030000)))
        self.assertEqual(ps.mask_word(0x3C608036), ps.mask_word(0x3C608037))      # lis r3, hi
        self.assertNotEqual(ps.mask_word(0x9421FFF0), ps.mask_word(0x9421FFE0))   # stwu r1: frame size kept


if __name__ == '__main__':
    unittest.main()
