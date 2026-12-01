#!/usr/bin/env python3
"""Port the symbols of one release to another build of the same game (GQSF -> GQSE, ...).

Releases of Tales of Symphonia link the same Dolphin SDK build into a different main.dol: the functions have
the same bodies at other addresses. This script turns the source release (its main.dol, its CSV and the
`matches.tsv` that tools/sdk-identify wrote for it, which gives each name's source unit) into a reference in
the decomp-toolkit format that tools/sdk-identify reads, then runs sdk-identify against the target main.dol.
The result is the target's `<ID>.csv` (plus `<ID>.matches.tsv`, the evidence of every name).

  scripts/port-symbols.py --source-dol GQSF/main.dol --source-csv symbols/GQSF.csv \\
      --source-matches symbols/GQSF.matches.tsv --target-dol GQSE/main.dol --target-id GQSE \\
      [--manual symbols/GQSE.manual.csv] [--identify ../tools/sdk-identify/identify.py] [--out symbols]

Only the SDK region is used (from the first to the last named source function). A source function without a
name gets a placeholder name so the order-preserving alignment of sdk-identify can pair it; placeholders are
never written. Nothing derived from the game is kept: the outputs are addresses and names.
"""
import argparse
import bisect
import csv
import os
import re
import subprocess
import sys
import tempfile


def load_identify(path):
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    import identify  # noqa: E402
    return identify


def read_names(path):
    out = {}
    with open(path) as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            m = re.match(r"^(0x[0-9A-Fa-f]+),(\S+)$", line)
            if m:
                out[int(m.group(1), 16)] = m.group(2)
    return out


def read_units(path):
    out = {}
    with open(path) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["unit"].startswith("dolphin/"):
                out[int(row["address"], 16)] = row["unit"]
    return out


def build_reference(identify, dol_path, names, units, workdir):
    """Write symbols.txt and splits.txt describing the source DOL; return their paths."""
    dol = identify.read_dol(dol_path)
    tgt = identify.Target(dol, [])
    lo, hi = min(names), max(names)
    funcs = [f for f in tgt.funcs if lo <= f.addr <= hi]
    starts = {f.addr for f in funcs}
    for a in names:  # a named start the heuristics dropped (reached by pointer only)
        if a not in starts:
            words = dol.words(a, 1)
            if words:
                funcs.append(identify.Func(a, words))
    funcs.sort(key=lambda f: f.addr)
    sym_lines, spans = [], []
    unit = None
    for i, f in enumerate(funcs):
        end = funcs[i + 1].addr if i + 1 < len(funcs) else f.addr + 4 * len(f.words)
        size = end - f.addr
        if f.addr in units:
            if unit != units[f.addr]:
                unit = units[f.addr]
                spans.append([unit, f.addr, end])
            else:
                spans[-1][2] = end
        elif spans:
            spans[-1][2] = end
        name = names.get(f.addr, "fn_%08X" % f.addr)
        sym_lines.append("%s = .text:0x%08X; // type:function size:0x%X" % (name, f.addr, size))
    sym = os.path.join(workdir, "symbols.txt")
    spl = os.path.join(workdir, "splits.txt")
    with open(sym, "w") as f:
        f.write("\n".join(sym_lines) + "\n")
    with open(spl, "w") as f:
        f.write("Sections:\n\t.text type:code align:4\n\n")
        for unit, s, e in spans:
            f.write("%s:\n\t.text start:0x%08X end:0x%08X\n\n" % (unit, s, e))
    return sym, spl, [f.addr for f in funcs]


def port_extra(identify, source_dol, target_dol, source_extra, out_path):
    """Function entries reached only through pointers: find each source body (immediates masked) in the target.

    A start is written only when the body has at least 4 words and occurs once in the target's code; the others
    are listed on stderr, to be found by running the game (scripts/add-unresolved.sh).
    """
    sdol, tdol = identify.read_dol(source_dol), identify.read_dol(target_dol)
    stgt = identify.Target(sdol, [])
    index = {}
    for off, base, size in tdol.text:
        words = [int.from_bytes(tdol.data[off + i:off + i + 4], "big") for i in range(0, size - size % 4, 4)]
        for i, w in enumerate(words):
            index.setdefault(identify.mask(w), []).append((base + 4 * i, words, i))
    found, lost = [], []
    with open(source_extra) as f:
        starts = [int(l.split("#")[0].strip(), 16) for l in f if l.split("#")[0].strip()]
    for a in starts:
        fn = stgt.by_addr.get(a)
        words = list(fn.words) if fn else []
        if not words:
            w, end = [], a
            while len(w) < 64:
                x = sdol.words(end, 1)
                if x is None:
                    break
                w.append(x[0])
                end += 4
                if identify.is_terminator(x[0]):
                    break
            words = w
        if len(words) < 4:
            lost.append((a, "short"))
            continue
        pat = [identify.mask(x) for x in words]
        hits = []
        for addr, tw, i in index.get(pat[0], []):
            if i + len(pat) <= len(tw) and all(identify.mask(tw[i + k]) == pat[k] for k in range(len(pat))):
                hits.append(addr)
        if len(hits) == 1:
            found.append((a, hits[0]))
        else:
            lost.append((a, "%d hits" % len(hits)))
    with open(out_path, "w") as f:
        for a, t in found:
            f.write("%08X\n" % t)
    print("extra funcs: %d of %d ported, not ported: %s" % (len(found), len(starts),
          ", ".join("%08X (%s)" % x for x in lost)), file=sys.stderr)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source-dol", required=True)
    ap.add_argument("--source-csv", required=True)
    ap.add_argument("--source-matches", required=True, help="sdk-identify matches.tsv of the source (gives the units)")
    ap.add_argument("--target-dol", required=True)
    ap.add_argument("--target-id", required=True, help="game id of the target, e.g. GQSE")
    ap.add_argument("--source-extra", help="<ID>.extra_funcs.txt of the source: ported by body to <ID>.extra_funcs.txt")
    ap.add_argument("--manual", help="<ID>.manual.csv of the target, applied over the automatic names")
    ap.add_argument("--identify", default=os.path.join(here, "..", "..", "tools", "sdk-identify", "identify.py"))
    ap.add_argument("--out", default=os.path.join(here, "..", "symbols"))
    ap.add_argument("--keep", help="keep the intermediate reference files in this folder")
    args = ap.parse_args()

    identify = load_identify(args.identify)
    names = read_names(args.source_csv)
    units = read_units(args.source_matches)
    work = args.keep or tempfile.mkdtemp(prefix="port-symbols.")
    os.makedirs(work, exist_ok=True)
    sym, spl, _ = build_reference(identify, args.source_dol, names, units, work)
    empty = os.path.join(work, "target-functions.txt")
    open(empty, "w").close()
    prefix = os.path.join(args.out, args.target_id)
    cmd = [sys.executable, args.identify, "--target-dol", args.target_dol, "--target-functions", empty,
           "--out-prefix", prefix, "--reference", args.source_dol, sym, spl]
    if args.manual:
        cmd += ["--manual", args.manual]
    subprocess.check_call(cmd)
    # What sdk-identify leaves out of the CSV on purpose (one-instruction bodies, one reference only) is kept
    # here when the name comes from the source CSV and the match is an in-order alignment with a verified start:
    # the source names were run on a real game, so a leaf like OSGetArenaHi is worth a label.
    rows = []
    with open(prefix + ".matches.tsv") as f:
        for line in f.read().splitlines()[1:]:
            c = line.split("\t")
            if c[1] and not c[1].startswith("fn_"):
                rows.append(c)
    have = {c[1] for c in rows}
    with open(prefix + ".csv") as f:
        listed = {l.split(",")[1] for l in f.read().splitlines() if not l.startswith("#")}
    extra = {}
    for c in rows:
        if c[1] not in listed and c[4] == "1" and c[2] != "layout":
            extra[int(c[0], 16)] = c[1]
    # Source names no method placed: look for their exact words (a short leaf with no caller the analysis can
    # see). Unique hits only.
    tdol = identify.read_dol(args.target_dol)
    sdol = identify.read_dol(args.source_dol)
    taken = set(extra) | {int(c[0], 16) for c in rows}
    for a, name in sorted(names.items()):
        if name in have or name in listed:
            continue
        end = a
        while True:
            w = sdol.words(end, 1)
            end += 4
            if w is None or identify.is_terminator(w[0]) or end - a > 64:
                break
        words = sdol.words(a, (end - a) // 4)
        if words is None or len(words) < 2 or any(identify.bl_target(a + 4 * i, x) is not None for i, x in enumerate(words)):
            continue
        hits = []
        for off, base, size in tdol.text:
            raw = tdol.data[off:off + size]
            pat = b"".join(x.to_bytes(4, "big") for x in words)
            i = raw.find(pat)
            while i >= 0:
                if i % 4 == 0:
                    hits.append(base + i)
                i = raw.find(pat, i + 1)
        if len(hits) == 1 and hits[0] not in taken:
            extra[hits[0]] = name
            rows.append(["0x%08X" % hits[0], name, "bytes", "1.0", "1", "0", "", "bytes"])
    entries = {}
    with open(prefix + ".csv") as f:
        for l in f.read().splitlines():
            if not l.startswith("#") and not l.split(",")[1].startswith("fn_"):
                entries[int(l.split(",")[0], 16)] = l.split(",")[1]
    entries.update(extra)
    with open(prefix + ".csv", "w") as f:
        f.write("# Dolphin SDK function names for the %s main.dol, ported from the %s release by scripts/port-symbols.py\n"
                % (args.target_id, os.path.basename(args.source_csv).split(".")[0]))
        f.write("# (same SDK family, other build: functions moved or changed). addr,name. Hand names with evidence: "
                "symbols/%s.manual.csv.\n" % args.target_id)
        for a in sorted(entries):
            f.write("0x%08X,%s\n" % (a, entries[a]))
    rows.sort(key=lambda c: int(c[0], 16))
    with open(prefix + ".matches.tsv", "w") as f:
        f.write("address\tname\tmethod\tscore\tstart_ok\tagreed\tunit\treference\n")
        for c in rows:
            f.write("\t".join(c) + "\n")
    if args.source_extra:
        port_extra(identify, args.source_dol, args.target_dol, args.source_extra, prefix + ".extra_funcs.txt")
    if not args.keep:
        import shutil
        shutil.rmtree(work)


if __name__ == "__main__":
    main()
