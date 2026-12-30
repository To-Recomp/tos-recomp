#!/usr/bin/env python3
"""Disassemble a range of a GameCube DOL (capstone, big-endian PowerPC with paired singles) and list
the direct callers of an address with the instructions that set up r3-r5 before each call.

  dol-disasm.py MAIN.DOL --range 0x800F94A8:0x800F9528      # disassemble
  dol-disasm.py MAIN.DOL --callers 0x800F94A8 [--context 8] [--limit 10]
  dol-disasm.py MAIN.DOL --range A:B --names symbols/GQSF.csv     # name the branch targets
  dol-disasm.py files/FR_m_Top2field.rel --rel-section 2 --range 0x9000D1A0:0x9000D2A0   # a .rel's code section, at 0x90000000
With --names (repeatable) every bl/b target that has a name in the CSV is annotated, and each caller shown by
--callers is headed with the named function it lies in.
Needs the capstone Python package.
"""
import argparse
import struct
import sys

from capstone import CS_ARCH_PPC, CS_MODE_32, CS_MODE_BIG_ENDIAN, Cs

try:
    from capstone import CS_MODE_PS
    MODE = CS_MODE_32 | CS_MODE_BIG_ENDIAN | CS_MODE_PS
except ImportError:
    MODE = CS_MODE_32 | CS_MODE_BIG_ENDIAN


def load(path):
    d = open(path, 'rb').read()
    off = struct.unpack('>18I', d[0:72])
    addr = struct.unpack('>18I', d[72:144])
    size = struct.unpack('>18I', d[144:216])
    return [(addr[i], d[off[i]:off[i] + size[i]]) for i in range(18) if size[i] and addr[i]]


def load_rel(path, section, base):
    """One section of a .rel module, placed at `base`; its relocated operands (calls out, data) show unrelocated."""
    d = open(path, 'rb').read()
    count, table = struct.unpack('>II', d[0x0C:0x14])
    off, length = struct.unpack('>II', d[table + 8 * section:table + 8 * section + 8])
    return [(base, d[off & ~3:(off & ~3) + length])]


def word(secs, a):
    for base, data in secs:
        if base <= a < base + len(data):
            return struct.unpack('>I', data[a - base:a - base + 4])[0]
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dol')
    ap.add_argument('--range')
    ap.add_argument('--callers')
    ap.add_argument('--context', type=int, default=8, help='instructions shown before each call')
    ap.add_argument('--limit', type=int, default=10)
    ap.add_argument('--names', action='append', help='addr,name CSV used to annotate branch targets (repeatable)')
    ap.add_argument('--rel-section', type=int, help='the file is a .rel module: disassemble this section (the code is usually 1 or 2), at --rel-base')
    ap.add_argument('--rel-base', type=lambda x: int(x, 0), default=0x90000000, help='address given to that section (default 0x90000000, as in the generated sources)')
    a = ap.parse_args()
    secs = load_rel(a.dol, a.rel_section, a.rel_base) if a.rel_section is not None else load(a.dol)
    md = Cs(CS_ARCH_PPC, MODE)

    names = {}
    for path in a.names or []:
        for line in open(path):
            line = line.split('#')[0].strip()
            if line:
                ad, nm = [x.strip() for x in line.split(',')[:2]]
                names[int(ad, 16)] = nm
    starts = sorted(names)

    def enclosing(addr):
        import bisect
        i = bisect.bisect_right(starts, addr) - 1
        return f"{names[starts[i]]}+0x{addr - starts[i]:X}" if i >= 0 else "?"

    def dis(addr):
        w = word(secs, addr)
        if w is None:
            return None
        for i in md.disasm(struct.pack('>I', w), addr):
            text = f"{addr:08X}: {i.mnemonic} {i.op_str}"
            if i.mnemonic in ('bl', 'b', 'bla'):
                try:
                    tgt = int(i.op_str, 16)
                except ValueError:
                    return text
                if tgt in names:
                    text += f"   <{names[tgt]}>"
            return text
        return f"{addr:08X}: .long 0x{w:08X}"

    if a.range:
        lo, hi = [int(x, 16) for x in a.range.split(':')]
        for ad in range(lo, hi, 4):
            print(dis(ad))
    if a.callers:
        tgt = int(a.callers, 16)
        n = 0
        for base, data in secs:
            for o in range(0, len(data) - 3, 4):
                w = struct.unpack('>I', data[o:o + 4])[0]
                if (w >> 26) == 18 and (w & 3) == 1:  # bl
                    li = w & 0x03FFFFFC
                    if li & 0x02000000:
                        li -= 0x04000000
                    if (base + o + li) & 0xFFFFFFFF == tgt:
                        ad = base + o
                        print(f"-- call at 0x{ad:08X}" + (f" in {enclosing(ad)}" if names else ""))
                        for k in range(a.context, -1, -1):
                            s = dis(ad - 4 * k)
                            if s:
                                print("   " + s)
                        n += 1
                        if n >= a.limit:
                            return
        print(f"{n} callers shown")


if __name__ == '__main__':
    sys.exit(main())
