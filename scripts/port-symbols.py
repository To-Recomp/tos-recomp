#!/usr/bin/env python3
"""Port the symbol files of one release of Tales of Symphonia to another build of the same game.

The PAL releases (French, German, Italian, English, Spanish) were built from the same sources with the same
SDK, so their code is the same word for word except for the immediates that hold data addresses and for the
relative branches that cross a place where code was added or removed. This tool aligns the two `main.dol`
text sections (a diff of the instruction words with the immediates masked), maps every function entry of the
source release through the alignment, and checks each mapped entry before it writes anything:

  * the first words of the function are the same (masked) in both builds;
  * most of the function's first 256 words are the same (masked);
  * the targets of its `bl` calls, mapped through the alignment, are the target's own call targets.

    port-symbols.py --from-dol fr.dol --to-dol es.dol --from-id GQSF --to-id GQSS \\
        --symbols symbols [--out symbols] [--min-score 0.9] [--report report.tsv]

Reads `<from-id>.csv`, `<from-id>.manual.csv` and `<from-id>.extra_funcs.txt` from `--symbols`; writes
`<to-id>.csv`, `<to-id>.manual.csv` and `<to-id>.extra_funcs.txt` to `--out` (default `--symbols`). The
manual file keeps the evidence comments of the source and adds the porting evidence. Entries that cannot be
verified are listed in the report (`--report`) and in the output's comments, and are not written as names.
Standard library only (Python 3.8 or later); `python3 -m unittest scripts/test_port_symbols.py`.
"""
import argparse
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def read_dol(path):
    """Return a list of (address, bytes) text sections (DOL section table entries 0-6) and the whole image."""
    d = Path(path).read_bytes()
    off = struct.unpack('>18I', d[0:72])
    addr = struct.unpack('>18I', d[72:144])
    size = struct.unpack('>18I', d[144:216])
    return [(addr[i], d[off[i]:off[i] + size[i]]) for i in range(7) if size[i]]


class Code:
    """The executable sections of a DOL as one address-indexed word array."""

    def __init__(self, sections):
        self.sections = sections
        self.base = []
        words = []
        for addr, data in sections:
            self.base.append((addr, len(words), len(data) // 4))
            words.extend(struct.unpack('>%dI' % (len(data) // 4), data[:len(data) // 4 * 4]))
        self.words = words

    def index(self, addr):
        for a, i, n in self.base:
            if a <= addr < a + 4 * n:
                return i + (addr - a) // 4
        return None

    def address(self, idx):
        for a, i, n in self.base:
            if i <= idx < i + n:
                return a + 4 * (idx - i)
        return None


MAX_CHECK_WORDS = 256  # a function entry is checked over its first words; an unnamed neighbour may follow it


def mask(word):
    """Opcode and register fields only: immediates, displacements and branch targets are dropped."""
    op = word >> 26
    if op == 18:  # b/bl/ba: keep the opcode and AA/LK
        return word & 0xFC000003
    if op == 16:  # bc
        return word & 0xFFFF0003
    if op in (31, 19, 59, 63, 4):  # extended opcodes: keep everything (no 16-bit immediate)
        return word
    return word & 0xFFFF0000


def align(a_words, b_words, workdir):
    """Index map a -> b from a diff of the masked words (-1 where a word has no counterpart)."""
    fa, fb = Path(workdir, 'a.txt'), Path(workdir, 'b.txt')
    fa.write_text(''.join('%08x\n' % mask(w) for w in a_words))
    fb.write_text(''.join('%08x\n' % mask(w) for w in b_words))
    out = subprocess.run(['diff', '--minimal', str(fa), str(fb)], capture_output=True, text=True).stdout
    mapping = [-1] * len(a_words)
    ia = ib = 0  # next unconsumed line (0-based) in a and b
    hunk = re.compile(r'^(\d+)(?:,(\d+))?([acd])(\d+)(?:,(\d+))?$')

    def copy_equal(upto_a):
        nonlocal ia, ib
        while ia < upto_a:
            mapping[ia] = ib
            ia += 1
            ib += 1

    for line in out.splitlines():
        m = hunk.match(line)
        if not m:
            continue
        a1, a2, kind, b1, b2 = int(m[1]), int(m[2] or m[1]), m[3], int(m[4]), int(m[5] or m[4])
        if kind == 'a':
            copy_equal(a1)          # lines 1..a1 equal
            ib = b2                 # b lines b1..b2 are new
        elif kind == 'd':
            copy_equal(a1 - 1)
            ia = a2
        else:
            copy_equal(a1 - 1)
            na, nb = a2 - a1 + 1, b2 - b1 + 1
            if na == nb:            # same-length change: positional pairing, verified later
                for k in range(na):
                    mapping[ia + k] = ib + k
            ia += na
            ib += nb
    copy_equal(len(a_words))
    return mapping


def function_bounds(starts, end_idx):
    s = sorted(set(starts))
    return {a: (a, s[i + 1] if i + 1 < len(s) else end_idx) for i, a in enumerate(s)}


def score_function(fa, fb, a_idx, a_end, b_idx, a_map):
    """(prefix_ok, equal fraction, call agreement) of the French function at a_idx against the Spanish at b_idx."""
    n = min(max(a_end - a_idx, 1), MAX_CHECK_WORDS)
    eq = 0
    calls = agree = 0
    for k in range(n):
        wa, wb_i = fa.words[a_idx + k], b_idx + k
        if wb_i >= len(fb.words):
            break
        wb = fb.words[wb_i]
        if mask(wa) == mask(wb):
            eq += 1
        if wa >> 26 == 18 and wa & 1 and wb >> 26 == 18 and wb & 1:
            calls += 1
            ta = fa.address(a_idx + k) + _li(wa)
            tb = fb.address(wb_i) + _li(wb)
            ia, ib = fa.index(ta), fb.index(tb)
            if ia is not None and ib is not None and a_map[ia] == ib:
                agree += 1
    prefix = all(mask(fa.words[a_idx + k]) == mask(fb.words[b_idx + k])
                 for k in range(min(4, n)) if b_idx + k < len(fb.words))
    return prefix, eq / n, (agree / calls if calls else 1.0)


def _li(word):
    v = word & 0x03FFFFFC
    return v - 0x04000000 if v & 0x02000000 else v


def read_csv_lines(path):
    """Yield (address, name, comment-or-None) for the lines of an addr,name file; other lines are returned as raw."""
    for raw in Path(path).read_text().splitlines():
        s = raw.strip()
        if not s or s.startswith('#'):
            yield None, None, raw
            continue
        body, _, comment = s.partition('#')
        addr, _, name = body.partition(',')
        yield int(addr.strip(), 16), name.strip(), comment.strip() or None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--from-dol', required=True)
    ap.add_argument('--to-dol', required=True)
    ap.add_argument('--from-id', required=True)
    ap.add_argument('--to-id', required=True)
    ap.add_argument('--symbols', required=True, help='folder with the source release symbol files')
    ap.add_argument('--out')
    ap.add_argument('--min-score', type=float, default=0.9)
    ap.add_argument('--report')
    ap.add_argument('--update', action='store_true',
                    help='keep the existing <to-id> files and only append the entries whose name and address are absent '
                         'from them (a refresh after the source release gained names); conflicts are reported, never applied')
    args = ap.parse_args(argv)
    sym = Path(args.symbols)
    out = Path(args.out or args.symbols)
    out.mkdir(parents=True, exist_ok=True)

    fa, fb = Code(read_dol(args.from_dol)), Code(read_dol(args.to_dol))
    with tempfile.TemporaryDirectory() as tmp:
        amap = align(fa.words, fb.words, tmp)

    csv = list(read_csv_lines(sym / f'{args.from_id}.csv'))
    manual = list(read_csv_lines(sym / f'{args.from_id}.manual.csv'))
    extra_path = sym / f'{args.from_id}.extra_funcs.txt'
    extra = [l.strip() for l in extra_path.read_text().splitlines()] if extra_path.exists() else []

    starts = [a for a, _, _ in csv + manual if a is not None] + [int(e, 16) for e in extra if e and not e.startswith('#')]
    bounds = function_bounds([fa.index(a) for a in starts if fa.index(a) is not None], len(fa.words))

    cache = {}
    report = []

    def port(addr, label):
        """Spanish address of a French function entry, or None, with the verification result recorded."""
        if addr in cache:
            return cache[addr]
        ai = fa.index(addr)
        result = None
        if ai is None:
            report.append((label, addr, None, 'outside the text sections'))
        else:
            bi = amap[ai]
            if bi < 0:
                report.append((label, addr, None, 'no counterpart in the alignment'))
            else:
                _, a_end = bounds[ai]
                prefix, frac, calls = score_function(fa, fb, ai, a_end, bi, amap)
                ok = prefix and frac >= args.min_score and calls >= args.min_score
                report.append((label, addr, fb.address(bi), 'ok %.2f calls %.2f%s' % (
                    frac, calls, '' if prefix else ' prefix differs') if ok else
                    'REJECTED equal %.2f calls %.2f%s' % (frac, calls, '' if prefix else ' prefix differs')))
                if ok:
                    result = fb.address(bi)
        cache[addr] = result
        return result

    conflicts = []
    existing = {}
    if args.update:
        for suffix in ('csv', 'manual.csv'):
            p = out / f'{args.to_id}.{suffix}'
            if p.exists():
                for a, n, _ in read_csv_lines(p):
                    if a is not None:
                        existing[n] = a
    existing_addrs = {a: n for n, a in existing.items()}

    def emit(path, lines, kind):
        """Write `lines`, or in --update mode append those the existing file does not have."""
        if not (args.update and path.exists()):
            path.write_text('\n'.join(lines) + '\n')
            return
        have = set()
        if kind == 'extra':
            have = {int(l.strip(), 16) for l in path.read_text().splitlines() if l.strip() and not l.strip().startswith('#')}
        added = []
        for line in lines:
            s = line.strip()
            if not s or s.startswith('#'):
                continue
            if kind == 'extra':
                if int(s, 16) not in have:
                    added.append(line)
                continue
            a_txt, _, rest = s.partition(',')
            addr, name = int(a_txt, 16), rest.partition('#')[0].strip()
            if name in existing:
                if existing[name] != addr:
                    conflicts.append(f'{path.name}: {name} is at 0x{existing[name]:08X} here, the source maps it to 0x{addr:08X}')
                continue
            if addr in existing_addrs:
                conflicts.append(f'{path.name}: 0x{addr:08X} is {existing_addrs[addr]} here, the source maps {name} to it')
                continue
            added.append(line)
        if added:
            old = path.read_text().rstrip('\n')
            path.write_text(old + f'\n# Refreshed from {args.from_id} by scripts/port-symbols.py --update (entries absent above).\n'
                            + '\n'.join(added) + '\n')
        print(f'{path.name}: {len(added)} entr{"y" if len(added) == 1 else "ies"} added')

    def write_named(entries, path, header):
        lines = [header]
        for addr, name, comment in entries:
            if addr is None:
                if comment is not None and comment.startswith('#'):
                    pass
                continue
            new = port(addr, name)
            if new is None:
                lines.append(f'# not ported: 0x{addr:08X} {name}  (see the porting report)')
                continue
            lines.append(f'0x{new:08X},{name}' + (f'  # {comment}' if comment else ''))
        emit(path, lines, 'csv')

    note = (f'# Ported from {args.from_id} by scripts/port-symbols.py (masked-word alignment of the two main.dol text '
            f'sections; every entry verified: same first words, >= {args.min_score:.0%} of the words equal, mapped bl targets agree).')
    write_named(csv, out / f'{args.to_id}.csv', note)
    def remap_text_addresses(comment):
        """Code addresses quoted in an evidence comment follow the alignment; data addresses are left as they are."""
        def one(m):
            i = fa.index(int(m[0], 16))
            if i is None or amap[i] < 0:
                return m[0]
            return '0x%08X' % fb.address(amap[i])
        return re.sub(r'0x8[0-9A-Fa-f]{7}\b', one, comment)

    # The manual file keeps the source's evidence text and says where the address comes from.
    mlines = [note + ' Evidence comments were written on the source release; code addresses quoted in them are remapped, data addresses and register offsets are the source\'s.']
    for addr, name, comment in manual:
        if addr is None:
            continue
        new = port(addr, name)
        if new is None:
            mlines.append(f'# not ported: 0x{addr:08X} {name}')
        else:
            mlines.append(f'0x{new:08X},{name}  # {remap_text_addresses(comment or "")} [{args.from_id} 0x{addr:08X}]')
    emit(out / f'{args.to_id}.manual.csv', mlines, 'manual')
    elines = []
    for e in extra:
        if not e or e.startswith('#'):
            continue
        new = port(int(e, 16), 'extra')
        elines.append(f'{new:08X}' if new is not None else f'# not ported: {e}')
    emit(out / f'{args.to_id}.extra_funcs.txt', elines, 'extra')

    rejected = [r for r in report if r[3].startswith(('REJECTED', 'no ', 'outside'))]
    print(f'{len(report)} entries, {len(report) - len(rejected)} ported, {len(rejected)} not ported')
    for label, a, b, why in rejected:
        print(f'  0x{a:08X} {label}: {why}')
    for c in conflicts:
        print(f'  conflict, left as it is: {c}')
    if args.report:
        Path(args.report).write_text(''.join(
            f'{label}\t0x{a:08X}\t{"" if b is None else "0x%08X" % b}\t{why}\n' for label, a, b, why in report))
    return 0


if __name__ == '__main__':
    sys.exit(main())
