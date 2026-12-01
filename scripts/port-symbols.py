#!/usr/bin/env python3
"""Port symbol files from one release's main.dol to another's by code signature.

Releases of one game (PAL language versions) share most of their code: the functions only move. For every
address of the source files, the masked instruction words (branch targets, immediates and displacements
removed, the same masking as tools/sdk-identify) at that address are searched in the target DOL; among the
candidates the one closest to where the previous matches say it should be wins. A match is `exact` when the
whole source function body (up to its terminating blr/bctr/b, at most 256 words) is equal after masking,
`partial` when at least MIN_RATIO of the words are equal, otherwise the address is reported as unmatched.

  port-symbols.py --from-dol FR/main.dol --to-dol DE/main.dol --out-dir OUT \
      --csv symbols/GQSF.csv --csv symbols/GQSF.manual.csv --extra-funcs symbols/GQSF.extra_funcs.txt \
      --prefix GQSD [--report report.tsv]

Writes OUT/<prefix>.<suffix> for every input (GQSF.csv -> GQSD.csv, GQSF.manual.csv -> GQSD.manual.csv, GQSF.extra_funcs.txt -> GQSD.extra_funcs.txt); `# evidence` comments are kept and the text addresses quoted in them translated.
Addresses that did not match are written to the report (status `unmatched`) and left out of the output.
`--self-test` compares a DOL with itself (every address must map to itself).
"""
import argparse
import bisect
import os
import re
import struct
import sys
from collections import defaultdict

WIN = 8
MAX_BODY = 256
NEAR = 0x400  # bytes searched each side of the predicted address for bodies shorter than WIN
MIN_RATIO = 0.9
IMM_OPS = {7, 8, 10, 11, 12, 13, 14, 15, 24, 25, 26, 27, 28, 29} | set(range(32, 56))
RETURNS = (0x4E800020, 0x4E800420, 0x4C000064)


def mask(w):
    op = w >> 26
    if op == 18:
        return w & 0xFC000003
    if op == 16:
        return w & 0xFFFF0003
    if op in IMM_OPS:
        return w & 0xFFFF0000
    return w


class Dol:
    def __init__(self, path):
        with open(path, 'rb') as f:
            d = f.read()
        offs = struct.unpack('>18I', d[:72])
        addrs = struct.unpack('>18I', d[0x48:0x90])
        sizes = struct.unpack('>18I', d[0x90:0xD8])
        self.text = []  # (addr, tuple of words) for the 7 text sections
        for i in range(7):
            if sizes[i]:
                n = sizes[i] // 4
                self.text.append((addrs[i], struct.unpack('>%dI' % n, d[offs[i]:offs[i] + 4 * n])))
        self.masked = [(a, tuple(mask(w) for w in ws)) for a, ws in self.text]

    def locate(self, addr):
        for k, (a, ws) in enumerate(self.text):
            if a <= addr < a + 4 * len(ws):
                return k, (addr - a) // 4
        return None

    def body(self, addr):
        """Masked words from addr to the first terminator (inclusive), at most MAX_BODY."""
        loc = self.locate(addr)
        if not loc:
            return None
        k, i = loc
        raw, m = self.text[k][1], self.masked[k][1]
        j = i
        while j < len(raw) and j - i < MAX_BODY:
            w = raw[j]
            j += 1
            if w in RETURNS or (w >> 26 == 18 and not w & 1):
                break
        return m[i:j]


def build_index(dol):
    idx = defaultdict(list)
    for a, m in dol.masked:
        for i in range(len(m) - WIN + 1):
            idx[m[i:i + WIN]].append(a + 4 * i)
    return idx


def near_candidates(dst, body, predicted):
    out = []
    for a, m in dst.masked:
        lo = max(a, predicted - NEAR)
        hi = min(a + 4 * len(m), predicted + NEAR)
        for c in range(lo - lo % 4, hi, 4):
            i = (c - a) // 4
            if m[i:i + len(body)] == body:
                out.append(c)
    return out


def match_all(src, dst, addrs):
    """{src addr: (dst addr, status, ratio)} for every address; status exact | partial | unmatched."""
    idx = build_index(dst)
    out = {}
    delta = 0
    for a in sorted(addrs):
        body = src.body(a)
        if not body:
            out[a] = (None, 'unmatched', 0.0)
            continue
        key = body[:WIN]
        if len(key) == WIN:
            cands = idx.get(key, [])
        else:  # shorter than the index window: scan around the predicted place
            cands = near_candidates(dst, body, a + delta)
        best = None
        for c in cands:
            tb = dst.body(c)
            n = min(len(body), len(tb))
            eq = sum(1 for x, y in zip(body, tb) if x == y)
            ratio = eq / max(len(body), len(tb))
            score = (ratio >= 1.0, ratio, -abs(c - (a + delta)))
            if best is None or score > best[0]:
                best = (score, c, ratio)
        if best and best[2] >= MIN_RATIO:
            out[a] = (best[1], 'exact' if best[2] >= 1.0 else 'partial', best[2])
            if best[2] >= 1.0:
                delta = best[1] - a
        else:
            out[a] = (None, 'unmatched', best[2] if best else 0.0)
    return out


def read_lines(path):
    """[(addr, rest-of-line or None, original line)] for csv-style and one-address-per-line files."""
    rows = []
    for ln in open(path):
        s = ln.strip()
        if not s or s.startswith('#'):
            rows.append((None, ln.rstrip('\n')))
            continue
        head = s.split(',', 1)[0].split('#', 1)[0].split()[0]
        rows.append((int(head, 16), ln.rstrip('\n')))
    return rows


def rewrite(line, old, new):
    s = line.lstrip()
    for fmt in ('0x%08X', '0x%08x', '%08X', '%08x'):
        if s.startswith(fmt % old):
            return line.replace(fmt % old, (fmt % new), 1)
    raise ValueError('cannot rewrite ' + line)


def make_translator(src, dst, mapping):
    """Translate an address quoted in a comment: the delta of the nearest matched address below it,
    accepted only when the masked instruction word at both places is equal (text addresses only)."""
    pairs = sorted((a, n) for a, (n, st, _) in mapping.items() if n is not None)
    keys = [a for a, _ in pairs]

    def word(d, addr):
        loc = d.locate(addr)
        return d.masked[loc[0]][1][loc[1]] if loc else None

    def translate(addr):
        if src.locate(addr) is None:
            return None
        k = bisect.bisect_right(keys, addr) - 1
        if k < 0:
            return None
        new = addr + pairs[k][1] - pairs[k][0]
        w = word(src, addr)
        return new if w is not None and w == word(dst, new) else None
    return translate


def port_comment(line, translate):
    head, sep, tail = line.partition('#')
    if not sep:
        return line

    def sub(m):
        new = translate(int(m.group(0), 16))
        return '0x%08X' % new if new is not None else m.group(0)
    return head + sep + re.sub(r'0x[0-9A-Fa-f]{8}', sub, tail)


def port_file(path, mapping, report, label, translate):
    out = []
    for addr, line in read_lines(path):
        if addr is None:
            out.append(line)
            continue
        new, status, ratio = mapping[addr]
        report.append((label, addr, new, status, ratio, line.split('#', 1)[0].strip()))
        if new is not None:
            out.append(port_comment(rewrite(line, addr, new), translate))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--from-dol')
    ap.add_argument('--to-dol')
    ap.add_argument('--csv', action='append', default=[], help='addr,name file (repeatable); output keeps its basename suffix')
    ap.add_argument('--extra-funcs')
    ap.add_argument('--prefix', help='release id of the target (output file prefix)')
    ap.add_argument('--out-dir')
    ap.add_argument('--report')
    ap.add_argument('--self-test', action='store_true')
    a = ap.parse_args()
    if a.self_test:
        d = Dol(a.from_dol)
        addrs = [ad + 4 * i for ad, ws in d.text for i in range(0, len(ws), 97)]
        m = match_all(d, d, addrs)
        bad = [x for x, (y, s, r) in m.items() if y != x and s != 'unmatched']
        print('%d probes, %d mapped elsewhere' % (len(addrs), len(bad)))
        return 1 if bad else 0
    src, dst = Dol(a.from_dol), Dol(a.to_dol)
    files = [(p, 'csv') for p in a.csv] + ([(a.extra_funcs, 'extra')] if a.extra_funcs else [])
    parsed = {p: read_lines(p) for p, _ in files}
    addrs = {ad for rows in parsed.values() for ad, _ in rows if ad is not None}
    mapping = match_all(src, dst, addrs)
    os.makedirs(a.out_dir, exist_ok=True)
    report = []
    for p, kind in files:
        base = os.path.basename(p)
        stem = base.split('.', 1)[1] if '.' in base else base
        out = port_file(p, mapping, report, base, make_translator(src, dst, mapping))
        out.insert(0, '# Ported from %s by scripts/port-symbols.py (masked code signatures; addresses in comments translated where verified).' % os.path.basename(a.from_dol if False else p))
        with open(os.path.join(a.out_dir, a.prefix + '.' + stem), 'w') as f:
            f.write('\n'.join(out) + '\n')
    if a.report:
        with open(a.report, 'w') as f:
            f.write('file\tfrom\tto\tstatus\tratio\tentry\n')
            for lab, ad, new, st, r, e in report:
                f.write('%s\t0x%08X\t%s\t%s\t%.2f\t%s\n' % (lab, ad, '0x%08X' % new if new else '-', st, r, e))
    cnt = defaultdict(int)
    for r in report:
        cnt[r[3]] += 1
    print(dict(cnt))
    return 0


if __name__ == '__main__':
    sys.exit(main())
