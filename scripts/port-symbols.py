#!/usr/bin/env python3
"""Port a symbol file (addr,name CSV, extra-function list) from one release's main.dol to another's.

Two releases of the game are built from the same SDK and compiler, so most functions are the same words with
other addresses, branch targets and small-data offsets. A function of the reference is looked for in the
target by its first words with every field that a relocation changes masked out (branch displacements,
16-bit immediates and load/store displacements). A candidate that is unique is an anchor; an ambiguous one
(short functions, identical wrappers) is resolved by the address shift of the nearest anchors. What it cannot
place is left out and listed.

  port-symbols.py --ref-dol fr/sys/main.dol --dol uk/sys/main.dol \\
      --csv symbols/GQSF.csv --out symbols/GQSP.csv \\
      [--csv symbols/GQSF.manual.csv --out symbols/GQSP.manual.csv] \\
      [--extra symbols/GQSF.extra_funcs.txt --out-extra symbols/GQSP.extra_funcs.txt] [--report port.tsv]

Each --csv/--out pair is ported separately (repeat both, in the same order). Evidence comments after `#` are kept
and get the method of the match appended (plain entries stay plain, --report lists every placement); `# ` header lines are copied. Entries that were not
placed are written as `# unplaced 0xADDR,NAME` so nothing disappears silently. A summary goes to stderr.

Output quality is only as good as the match: a name bound to a runtime replacement replaces the function, so
check the manual entries by hand (scripts/dol-disasm.py) and run the game.
"""
import argparse
import bisect
import struct
import sys

WINDOW = 24            # words compared at most
MASK_IMM16 = {7, 8, 10, 11, 12, 13, 14, 15, 24, 25, 26, 27, 28, 29, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41,
              42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 60, 61}


def load_dol(path):
    """Return [(addr, words tuple)] for the code sections (0-6) of a DOL."""
    with open(path, "rb") as f:
        b = f.read()
    off = struct.unpack(">18I", b[0:72])
    adr = struct.unpack(">18I", b[0x48:0x90])
    siz = struct.unpack(">18I", b[0x90:0xD8])
    secs = []
    for i in range(7):
        if siz[i]:
            n = siz[i] // 4
            secs.append((adr[i], struct.unpack(">%dI" % n, b[off[i]:off[i] + 4 * n])))
    return secs


def mask(w):
    op = w >> 26
    if op == 18:
        return w & 0xFC000003
    if op == 16:
        return w & 0xFFFF0003
    if op in MASK_IMM16:
        return w & 0xFFFF0000
    return w


class Image:
    def __init__(self, secs):
        self.secs = secs
        self.masked = [tuple(mask(w) for w in words) for _, words in secs]

    def word_at(self, addr):
        for (base, words) in self.secs:
            if base <= addr < base + 4 * len(words):
                return words[(addr - base) // 4]
        return None

    def window(self, addr):
        """Masked words from addr up to and including the first blr, at most WINDOW words, and the
        number of words that are not masked-equal-to-raw (informational)."""
        for si, (base, words) in enumerate(self.secs):
            if base <= addr < base + 4 * len(words):
                i = (addr - base) // 4
                out = []
                while i < len(words) and len(out) < WINDOW:
                    out.append(self.masked[si][i])
                    if words[i] == 0x4E800020:
                        break
                    i += 1
                return tuple(out)
        return None


def ctx(img, addr, n, before=3, after=3):
    """Masked words from `before` words before the function to `after` words after it (None where unmapped)."""
    out = []
    for i in range(-before, n + after):
        w = img.word_at(addr + 4 * i)
        out.append(None if w is None else mask(w))
    return tuple(out)


def build_index(img, k):
    """Index of every masked k-word prefix of the target (k = 4: candidates are then verified in full)."""
    idx = {}
    for si, (base, _) in enumerate(img.secs):
        m = img.masked[si]
        for i in range(len(m) - k + 1):
            idx.setdefault(m[i:i + k], []).append(base + 4 * i)
    return idx


def candidates(win, tgt, idx, k):
    key = win[:k]
    if len(win) < k or key not in idx:
        return []
    return [a for a in idx[key] if tgt.window(a)[:len(win)] == win and len(tgt.window(a)) >= len(win)]


def port(ref, tgt, addrs):
    """addrs: reference function starts. Returns {addr: (new_addr, how)} for the ones placed."""
    k = 4
    idx = build_index(tgt, k)
    wins = {a: ref.window(a) for a in addrs}
    cand = {a: (candidates(w, tgt, idx, k) if w else []) for a, w in wins.items()}
    out, anchors = {}, []
    for a in sorted(addrs):
        if len(cand[a]) == 1 and len(wins[a]) >= 12:
            out[a] = (cand[a][0], "unique")
    # more anchors: every standard prologue (mflr r0; stw r0,4(r1)) of the reference that is unique in the
    # target, so that addresses between the listed ones know their shift
    for base, words in ref.secs:
        for i in range(len(words) - WINDOW):
            if words[i] == 0x7C0802A6 and words[i + 1] == 0x90010004 or words[i] == 0x7C0802A6 and words[i + 2] == 0x90010004:
                addr = base + 4 * i
                w = ref.window(addr)
                if len(w) >= 16 and addr not in wins:
                    c = candidates(w, tgt, idx, k)
                    if len(c) == 1:
                        anchors.append((addr, c[0] - addr))
    for a, (n, how) in out.items():
        anchors.append((a, n - a))
    anchors.sort()
    for a in sorted(addrs):
        if a in out:
            continue
        i = bisect.bisect(anchors, (a, 1 << 40))
        near = [anchors[j][1] for j in (i - 1, i) if 0 <= j < len(anchors)]
        if not near:
            continue
        if len(wins[a]) < 12:
            # short function (leaf of a few words): try the shifts of the anchors around and keep the one
            # at which the function and the words around it are the same
            local = {anchors[j][1] for j in range(max(0, i - 6), min(len(anchors), i + 6))}
            for shifts in (local, {sh for _, sh in anchors}):
                for before, after, what in ((3, 3, "three words on each side"), (0, 3, "three words after"),
                                             (3, 0, "three words before")):
                    ok = [sh for sh in sorted(shifts)
                          if ctx(tgt, a + sh, len(wins[a]), before, after) == ctx(ref, a, len(wins[a]), before, after)]
                    if len(ok) == 1:
                        out[a] = (a + ok[0], "shift %+#x (short, %s checked)" % (ok[0], what))
                        break
                if a in out:
                    break
            if a in out or not cand[a]:
                continue
        if not cand[a]:
            continue
        # shift of the neighbours: before and after must agree, otherwise the shift changes here
        want = near[0] if len(set(near)) == 1 else None
        if want is None:
            best = min(cand[a], key=lambda c: min(abs((c - a) - s) for s in near))
            out[a] = (best, "nearest-shift (neighbour shifts differ)")
        else:
            hit = [c for c in cand[a] if c - a == want]
            if hit:
                out[a] = (hit[0], "shift %+#x" % want)
    return out


def read_csv(path):
    rows, head = [], []
    for ln in open(path):
        s = ln.rstrip("\n")
        if not s.strip() or s.lstrip().startswith("#"):
            head.append(s)
            continue
        body, _, com = s.partition("#")
        a, _, name = body.partition(",")
        rows.append((int(a.strip(), 16), name.strip(), com.strip(), s))
    return head, rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref-dol", required=True)
    ap.add_argument("--dol", required=True)
    ap.add_argument("--csv", action="append", default=[])
    ap.add_argument("--out", action="append", default=[])
    ap.add_argument("--extra")
    ap.add_argument("--out-extra")
    ap.add_argument("--ref-name", default="the reference")
    ap.add_argument("--report", help="append a TSV of every placement (reference, target, name, how) to FILE")
    a = ap.parse_args()
    if len(a.csv) != len(a.out):
        ap.error("each --csv needs an --out")
    ref, tgt = Image(load_dol(a.ref_dol)), Image(load_dol(a.dol))
    for src, dst in zip(a.csv, a.out):
        head, rows = read_csv(src)
        res = port(ref, tgt, [r[0] for r in rows])
        report = []
        with open(dst, "w") as f:
            for h in head:
                f.write(h + "\n")
            for ad, name, com, raw in rows:
                if ad in res:
                    na, how = res[ad]
                    note = " [ported from %s 0x%08X: %s]" % (a.ref_name, ad, how)
                    # an entry with evidence keeps it and gets the note; plain entries stay plain (a CSV that
                    # the recompiler reads); the placement of every entry is in the report
                    f.write("0x%08X,%s%s\n" % (na, name, ("  # " + com + note) if com else ""))
                    report.append("%08X\t%08X\t%s\t%s" % (ad, na, name, how))
                else:
                    f.write("# unplaced 0x%08X,%s\n" % (ad, name))
        if a.report:
            with open(a.report, "a") as rf:
                rf.write("# %s -> %s: reference address, target address, name, how\n" % (src, dst))
                rf.write("\n".join(report) + "\n")
        placed = sum(1 for r in rows if r[0] in res)
        print("%s: %d of %d placed (%d unique, %d by shift) -> %s" % (
            src, placed, len(rows), sum(1 for v in res.values() if v[1] == "unique"),
            sum(1 for v in res.values() if v[1] != "unique"), dst), file=sys.stderr)
    if a.extra:
        addrs = [int(l.split("#")[0].strip(), 16) for l in open(a.extra) if l.split("#")[0].strip()]
        res = port(ref, tgt, addrs)
        with open(a.out_extra, "w") as f:
            for ad in addrs:
                if ad in res:
                    f.write("%08X\n" % res[ad][0])
                else:
                    f.write("# unplaced %08X\n" % ad)
        print("%s: %d of %d placed -> %s" % (a.extra, len(res), len(addrs), a.out_extra), file=sys.stderr)


if __name__ == "__main__":
    main()
