#!/usr/bin/env python3
"""Tests for port-symbols.py on synthetic DOLs (no game data): python3 -m unittest scripts/test_port_symbols.py"""
import importlib.util
import struct
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('port_symbols', Path(__file__).with_name('port-symbols.py'))
ps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ps)

BASE = 0x80003100
MFLR, STW_LR, STWU = 0x7C0802A6, 0x90010004, 0x9421FFE0
BLR, NOP = 0x4E800020, 0x60000000


def li_bl(src, dst):
    return 0x48000001 | ((dst - src) & 0x03FFFFFC)


def lis_addi(n):  # the immediate of an addi holds a data address that differs between builds
    return 0x38600000 | n


def function(body_len, tag):
    return [MFLR, STW_LR, STWU] + [lis_addi(tag)] + [0x38800000 | (i & 0x7FFF) for i in range(body_len)] + [BLR]


def make_dol(path, words):
    data = struct.pack('>%dI' % len(words), *words)
    hdr = bytearray(0x100)
    struct.pack_into('>I', hdr, 0, 0x100)          # section 0 file offset
    struct.pack_into('>I', hdr, 72, BASE)          # section 0 address
    struct.pack_into('>I', hdr, 144, len(data))    # section 0 size
    Path(path).write_bytes(bytes(hdr) + data)


def build(extra_words_before_b=0, data_tag=1):
    """Three functions: a, b (calls a and c), c. `extra_words_before_b` extra instructions shift b and c."""
    a = function(6, data_tag)
    pad = [NOP] * extra_words_before_b
    b_start = BASE + 4 * (len(a) + len(pad))
    c_start = b_start + 4 * 12
    b = [MFLR, STW_LR, STWU, li_bl(b_start + 12, BASE), li_bl(b_start + 16, c_start)] + [0x38800000 + i for i in range(6)] + [BLR]
    c = function(5, data_tag)
    return a + pad + b + c, BASE, b_start, c_start


class PortSymbols(unittest.TestCase):
    def run_port(self, from_words, to_words, csv, manual='', extra=''):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            make_dol(tmp / 'from.dol', from_words)
            make_dol(tmp / 'to.dol', to_words)
            (tmp / 'symbols').mkdir()
            (tmp / 'symbols' / 'AAAA.csv').write_text(csv)
            (tmp / 'symbols' / 'AAAA.manual.csv').write_text(manual)
            (tmp / 'symbols' / 'AAAA.extra_funcs.txt').write_text(extra)
            ps.main(['--from-dol', str(tmp / 'from.dol'), '--to-dol', str(tmp / 'to.dol'), '--from-id', 'AAAA',
                     '--to-id', 'BBBB', '--symbols', str(tmp / 'symbols'), '--out', str(tmp / 'out')])
            out = tmp / 'out'
            return ((out / 'BBBB.csv').read_text(), (out / 'BBBB.manual.csv').read_text(),
                    (out / 'BBBB.extra_funcs.txt').read_text())

    def test_entries_follow_inserted_code_and_changed_data_addresses(self):
        old, a, b, c = build(0, 1)
        new, a2, b2, c2 = build(3, 2)  # three words added before b; every data immediate differs
        csv, manual, extra = self.run_port(
            old, new,
            f'0x{a:08X},FuncA\n0x{c:08X},FuncC\n',
            f'0x{b:08X},FuncB  # calls 0x{c:08X}\n',
            f'{c:08X}\n')
        self.assertIn(f'0x{a2:08X},FuncA', csv)
        self.assertIn(f'0x{c2:08X},FuncC', csv)
        self.assertNotEqual(b, b2)
        self.assertIn(f'0x{b2:08X},FuncB', manual)
        self.assertIn(f'calls 0x{c2:08X}', manual)  # code address quoted in the evidence follows
        self.assertEqual(extra.split(), [f'{c2:08X}'])

    def test_function_that_differs_is_not_ported(self):
        old, a, b, c = build(0, 1)
        new, *_ = build(0, 1)
        for i in range(4, 10):
            new[i] = 0x7C632378 + i * 0x10000  # unrelated instructions in a's body
        csv, _, _ = self.run_port(old, new, f'0x{a:08X},FuncA\n')
        self.assertNotIn(',FuncA', csv)
        self.assertIn('# not ported: 0x80003100 FuncA', csv)

    def test_update_appends_only_missing_entries_and_keeps_the_rest(self):
        old, a, b, c = build(0, 1)
        new, a2, b2, c2 = build(3, 2)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            make_dol(tmp / 'from.dol', old)
            make_dol(tmp / 'to.dol', new)
            (tmp / 'symbols').mkdir()
            (tmp / 'symbols' / 'AAAA.csv').write_text(f'0x{a:08X},FuncA\n0x{b:08X},FuncB\n0x{c:08X},FuncC\n')
            (tmp / 'symbols' / 'AAAA.manual.csv').write_text('')
            (tmp / 'symbols' / 'AAAA.extra_funcs.txt').write_text(f'{c:08X}\n')
            out = tmp / 'out'
            out.mkdir()
            # The target already has FuncA, a hand-chosen different address for FuncC, and the extra entry.
            (out / 'BBBB.csv').write_text(f'0x{a2:08X},FuncA  # kept\n0x{c2 + 0x100:08X},FuncC\n')
            (out / 'BBBB.extra_funcs.txt').write_text(f'{c2:08X}\n')
            args = ['--from-dol', str(tmp / 'from.dol'), '--to-dol', str(tmp / 'to.dol'), '--from-id', 'AAAA',
                    '--to-id', 'BBBB', '--symbols', str(tmp / 'symbols'), '--out', str(out), '--update']
            ps.main(args)
            csv = (out / 'BBBB.csv').read_text()
            self.assertIn(f'0x{a2:08X},FuncA  # kept', csv)                      # untouched
            self.assertIn(f'0x{c2 + 0x100:08X},FuncC', csv)                       # a conflict is not applied
            self.assertNotIn(f'0x{c2:08X},FuncC', csv)
            self.assertIn(f'0x{b2:08X},FuncB', csv)                               # the missing name is appended
            self.assertEqual((out / 'BBBB.extra_funcs.txt').read_text().split(), [f'{c2:08X}'])
            before = csv
            ps.main(args)                                                          # idempotent
            self.assertEqual((out / 'BBBB.csv').read_text(), before)


if __name__ == '__main__':
    unittest.main()
