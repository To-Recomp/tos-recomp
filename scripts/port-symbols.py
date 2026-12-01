#!/usr/bin/env python3
"""Port a symbol list from one release's main.dol to another's, by aligning their code.

Two releases of the same game are built from nearly the same objects: the same functions, in the same order,
with small insertions and different data addresses (so branch targets and `lis`/`addi` immediates differ).
The tool masks those fields, aligns the two code sections on masked 6-word runs that occur once in each file
(an order-preserving chain of anchors, then a diff of the gaps), and maps every address of the source list
through the alignment. Names and addresses only: no game data is written.

  port-symbols.py --from-dol fr/sys/main.dol --to-dol it/sys/main.dol \\
      --csv symbols/GQSF.csv --csv symbols/GQSF.manual.csv --extra-funcs symbols/GQSF.extra_funcs.txt \\
      --out-prefix symbols/GQSI [--report]

Writes <prefix>.csv, <prefix>.manual.csv (the entries of the manual lists, with their evidence comment, which
should be reviewed) and <prefix>.extra_funcs.txt; `--csv` files whose name ends in `.manual.csv` go to the manual
output, the others to the main one. A name is dropped (and listed on stderr) when the aligned target code does
not equal the source code under the mask, or when the call graph disagrees: each `bl` of the source function
must reach the image of its callee. `--report` prints the alignment's coverage and the consistency check over
the whole text.
"""
import argparse
import difflib
import struct
import sys
from bisect import bisect_left

K = 6  # anchor run length (words)


def load_text(path):
    """Return a list of (base address, bytes) for the text sections, and the whole address map."""
    d = open(path, 'rb').read()
    off = struct.unpack('>18I', d[0:72])
    addr = struct.unpack('>18I', d[72:144])
    size = struct.unpack('>18I', d[144:216])
    secs = [(addr[i], d[off[i]:off[i] + size[i]]) for i in range(18) if size[i] and addr[i]]
    return secs[:2] if len(secs) > 1 else secs, [s for s in secs]


class Code:
    """The code of a DOL as one word array with address <-> index translation."""

    def __init__(self, path):
        text, allsecs = load_text(path)
        self.bases = []
        self.words = []
        self.starts = []  # index of each section's first word
        for base, data in text:
            self.bases.append(base)
            self.starts.append(len(self.words))
            n = len(data) // 4
            self.words.extend(struct.unpack('>%dI' % n, data[:n * 4]))
        self.secs = allsecs

    def index(self, addr):
        for base, st, nxt in zip(self.bases, self.starts, self.starts[1:] + [len(self.words)]):
            i = st + (addr - base) // 4
            if base <= addr and i < nxt and addr % 4 == 0:
                return i
        return None

    def addr(self, i):
        k = bisect_left(self.starts, i + 1) - 1
        return self.bases[k] + 4 * (i - self.starts[k])


def mask_word(w):
    """Opcode skeleton: drop branch targets and, for D-form instructions, the 16-bit immediate (except on r1)."""
    op = w >> 26
    if op == 18:                      # b, bl, ba, bla
        return w & 0xFC000003
    if op == 16:                      # bc
        return w & 0xFFFF0003
    if op in (7, 8, 10, 11, 12, 13, 14, 15, 24, 25, 26, 27, 28, 29, 32, 33, 34, 35, 36, 37, 38, 39,
              40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 60, 61):
        ra = (w >> 16) & 31
        if op in (14, 15, 24, 25) and ra == 0:   # li/lis/ori on zero: a constant, may be an address
            return w & 0xFFFF0000
        if ra == 1:
            return w
        return w & 0xFFFF0000
    return w


def anchors(a, b):
    """Longest chain of masked K-runs unique in both arrays, increasing in both: [(i, j)]."""
    def runs(x):
        seen, dup = {}, set()
        for i in range(len(x) - K + 1):
            r = tuple(x[i:i + K])
            if r in seen:
                dup.add(r)
            else:
                seen[r] = i
        return {r: i for r, i in seen.items() if r not in dup}
    ra, rb = runs(a), runs(b)
    pairs = sorted((i, rb[r]) for r, i in ra.items() if r in rb)
    # longest increasing subsequence on j
    tails, idx, prev = [], [], [-1] * len(pairs)
    for n, (_, j) in enumerate(pairs):
        k = bisect_left(tails, j)
        if k == len(tails):
            tails.append(j)
            idx.append(n)
        else:
            tails[k] = j
            idx[k] = n
        prev[n] = idx[k - 1] if k else -1
    chain, n = [], idx[-1] if idx else -1
    while n >= 0:
        chain.append(pairs[n])
        n = prev[n]
    return chain[::-1]


def align(a, b):
    """Map index in a -> index in b (None where a word has no counterpart)."""
    m = [None] * len(a)
    ch = anchors(a, b)
    # extend each anchor run word by word
    pi = pj = 0   # next unmapped index in a, b
    for (i, j) in ch:
        # gap [pi,i) x [pj,j)
        gap(a, b, m, pi, i, pj, j)
        for t in range(K):
            m[i + t] = j + t
        pi, pj = i + K, j + K
    gap(a, b, m, pi, len(a), pj, len(b))
    return m


def gap(a, b, m, i0, i1, j0, j1):
    if i0 >= i1 or j0 >= j1:
        return
    if i1 - i0 == j1 - j0:
        for t in range(i1 - i0):
            m[i0 + t] = j0 + t
        return
    sm = difflib.SequenceMatcher(None, a[i0:i1], b[j0:j1], autojunk=False)
    for blk in sm.get_matching_blocks():
        for t in range(blk.size):
            m[i0 + blk.a + t] = j0 + blk.b + t


def bl_target(code, i):
    w = code.words[i]
    if w >> 26 == 18 and w & 1 and not w & 2:
        d = w & 0x03FFFFFC
        if d & 0x02000000:
            d -= 0x04000000
        return code.addr(i) + d
    return None


def read_csv(path):
    out = []
    for line in open(path):
        s = line.strip()
        if not s or s.startswith('#'):
            continue
        a, _, rest = s.partition(',')
        out.append((int(a, 16), rest))
    return out


def func_end(code, i):
    """Index after the first blr at or after i (a function body's end, good enough for a signature)."""
    for k in range(i, min(i + 4096, len(code.words))):
        if code.words[k] == 0x4E800020:
            return k + 1
    return min(i + 4096, len(code.words))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--from-dol', required=True)
    ap.add_argument('--to-dol', required=True)
    ap.add_argument('--csv', action='append', default=[], help='addr,name list to port (repeatable)')
    ap.add_argument('--extra-funcs', help='list of function entries, one hex address per line')
    ap.add_argument('--out-prefix', help='write PREFIX.csv, PREFIX.manual.csv, PREFIX.extra_funcs.txt')
    ap.add_argument('--report', action='store_true')
    ap.add_argument('--min-body-match', type=float, default=0.85,
                    help='fraction of the function body words that must be equal under the mask')
    args = ap.parse_args()

    src, dst = Code(args.from_dol), Code(args.to_dol)
    ma = [mask_word(w) for w in src.words]
    mb = [mask_word(w) for w in dst.words]
    m = align(ma, mb)
    to_addr = lambda addr: None if src.index(addr) is None or m[src.index(addr)] is None else dst.addr(m[src.index(addr)])

    if args.report:
        mapped = sum(x is not None for x in m)
        print('words: %d -> %d, mapped %d (%.1f%%), equal under mask %d' % (
            len(m), len(dst.words), mapped, 100.0 * mapped / len(m),
            sum(1 for i, j in enumerate(m) if j is not None and ma[i] == mb[j])), file=sys.stderr)
        bad = tot = 0
        for i, j in enumerate(m):
            if j is None:
                continue
            t = bl_target(src, i)
            if t is None or bl_target(dst, j) is None:
                continue
            tot += 1
            if to_addr(t) != bl_target(dst, j):
                bad += 1
        print('bl whose mapped target equals the target in the new DOL: %d of %d' % (tot - bad, tot), file=sys.stderr)

    def check(addr):
        """Return the new address of the function entry at `addr`, or (None, reason)."""
        i = src.index(addr)
        if i is None:
            return None, 'outside text'
        j = m[i]
        if j is None:
            return None, 'no counterpart'
        n = func_end(src, i) - i
        eq = tot = 0
        callee_bad = 0
        for t in range(n):
            tot += 1
            if m[i + t] is not None and ma[i + t] == mb[m[i + t]]:
                eq += 1
            bt = bl_target(src, i + t)
            if bt is not None and m[i + t] is not None and bl_target(dst, m[i + t]) is not None:
                if to_addr(bt) != bl_target(dst, m[i + t]):
                    callee_bad += 1
        if tot == 0 or eq / tot < args.min_body_match:
            return None, 'body %d/%d words equal under the mask' % (eq, tot)
        if callee_bad:
            return None, '%d call target(s) disagree' % callee_bad
        return dst.addr(j), None

    outs = {'csv': [], 'manual': [], 'extra': []}
    dropped = []
    for path in args.csv:
        key = 'manual' if path.endswith('.manual.csv') else 'csv'
        for a, rest in read_csv(path):
            n, why = check(a)
            if n is None:
                dropped.append((a, rest.split('#')[0].strip(), why))
            else:
                outs[key].append((n, rest))
    if args.extra_funcs:
        for line in open(args.extra_funcs):
            s = line.split('#')[0].strip()
            if not s:
                continue
            a = int(s, 16)
            n, why = check(a)
            if n is None:
                dropped.append((a, '(extra)', why))
            else:
                outs['extra'].append(n)
    for a, name, why in dropped:
        print('dropped 0x%08X %s: %s' % (a, name, why), file=sys.stderr)
    print('ported %d names, %d manual, %d extra entries; dropped %d' % (
        len(outs['csv']), len(outs['manual']), len(outs['extra']), len(dropped)), file=sys.stderr)

    if args.out_prefix:
        p = args.out_prefix
        with open(p + '.csv', 'w') as f:
            f.write('# Dolphin SDK function names for this release, ported from another release by scripts/port-symbols.py.\n')
            f.write('# addr,name. Manual entries: the .manual.csv next to this file.\n')
            for n, rest in sorted(outs['csv']):
                f.write('0x%08X,%s\n' % (n, rest))
        with open(p + '.manual.csv', 'w') as f:
            f.write('# Names established by hand from behavior, ported by scripts/port-symbols.py. addr,name  # evidence\n')
            f.write('# The evidence comments describe the source release: the addresses quoted in them are those of the source release. Review each.\n')
            for n, rest in sorted(outs['manual']):
                f.write('0x%08X,%s\n' % (n, rest))
        with open(p + '.extra_funcs.txt', 'w') as f:
            for n in outs['extra']:
                f.write('%08X\n' % n)


if __name__ == '__main__':
    main()
