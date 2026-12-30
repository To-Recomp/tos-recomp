#!/usr/bin/env python3
"""What the game was doing while its frames ran long: the `[rip]` lines of a Windows run made with GCRECOMP_BENCH_RIP=ms, named with the game's PDB.

    scripts/rip-symbols.py game.err.log --exe bin/tos_game.exe [--from S] [--top 15]

The sampler (gcrecomp src/gp/bench_rip.cpp) reads the instruction pointer, the call chain (`fr=`, from the x64 unwind data: the executable's frames innermost
first, module+offset for a frame in another module) and a scan of the stack (`st=`, the fallback of older logs) of the guest's main thread every millisecond while a frame
has run longer than `ms` since the retrace that released it. Each `[rip]` line holds offsets from the executable's base (the RVA, whatever the ASLR base was).
This resolves them with the PDB (public symbols; llvm-pdbutil on PATH, see scripts/minidump-threads.py): which function the thread was in, and the
recompiled game functions (func_<guest address>) on the chain, the nearest one first. A function that shows in a large share of the samples is where
the long frames spend their time; a system DLL as the instruction pointer (ntdll, with its offset in the line) is a wait or a system call, and the chain says
which of our functions made it.
Prints: the samples and how long into the frame they were taken, the functions the instruction pointer was in, the nearest recompiled game function of each
sample, and the most common pairs of the two."""
import argparse
import collections
import importlib.util
import os
import re
import sys


def load_symbols(exe):
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location('minidump_threads', os.path.join(here, 'minidump-threads.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.Symbols(exe)


def short(name):
    """the function without its offset"""
    return name.rsplit('+0x', 1)[0] if name else '?'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('log')
    ap.add_argument('--exe', required=True, help='the game executable the log came from, with its .pdb beside it')
    ap.add_argument('--from', dest='t0', type=float, default=30)
    ap.add_argument('--top', type=int, default=15)
    a = ap.parse_args()
    sym = load_symbols(a.exe)

    samples = []
    for line in open(a.log, errors='replace'):
        m = re.match(r'\[rip\] t=([\d.]+) since=([\d.]+)(?: gt=[0-9a-f]+)? rip=([0-9a-f]+)(?: mod=(\S+))? st=([0-9a-f,]*)(?: fr=(\S*))?', line)
        if m and float(m.group(1)) >= a.t0:
            scan = [int(x, 16) for x in m.group(5).split(',') if x]
            chain = [int(x, 16) for x in (m.group(6) or '').split(',') if x and re.fullmatch('[0-9a-f]+', x)]   # the unwound chain when the log has it
            samples.append((float(m.group(1)), float(m.group(2)), int(m.group(3), 16), m.group(4), chain or scan))
    if not samples:
        print('no [rip] sample after %.0f s (was the run made with GCRECOMP_BENCH_RIP=ms, on Windows?)' % a.t0)
        return 1
    since = sorted(s[1] for s in samples)
    print('%d samples; ms into the frame: median %.1f, p90 %.1f, max %.1f; in %d different seconds' % (
        len(samples), since[len(since) // 2], since[int(.9 * len(since))], since[-1], len({int(s[0]) for s in samples})))

    inside = collections.Counter()
    nearest = collections.Counter()
    pairs = collections.Counter()
    blocked = collections.Counter()   # samples whose instruction pointer is outside the executable: the executable's functions nearest on the stack
    for _, _, rip, mod, stack in samples:
        where = short(sym.name(rip)) if sym.is_code(rip) else (mod.split('+')[0] if mod else '(not in the executable)')   # a system DLL or the driver: its name
        inside[where] += 1
        game = '(no game function on the stack)'
        for w in stack:
            n = sym.name(w) if sym.is_code(w) else None   # a data address that looks like a pointer is not a return address
            if n and 'func_' in n:
                game = short(n)
                break
        nearest[game] += 1
        pairs[(where, game)] += 1
        if not sym.is_code(rip):
            frames = []
            for w in stack:
                n = sym.name(w) if sym.is_code(w) else None   # a data address that looks like a pointer is not a return address
                if n and short(n) not in frames:
                    frames.append(short(n))
                if len(frames) == 4:
                    break
            blocked[' < '.join(frames) if frames else '(no function of the executable on the scanned stack)'] += 1

    def table(title, counter):
        print('\n%s' % title)
        for name, n in counter.most_common(a.top):
            print('  %5.1f%%  %s' % (100.0 * n / len(samples), name))

    table('instruction pointer in', inside)
    table('nearest recompiled game function on the stack (func_<guest address>)', nearest)
    table('samples outside the executable (a wait, a system call, a driver): the first four functions of the executable on the chain, nearest first', blocked)
    print('\ninstruction pointer in, under which game function')
    for (where, game), n in pairs.most_common(a.top):
        print('  %5.1f%%  %s  <  %s' % (100.0 * n / len(samples), where, game))
    return 0


if __name__ == '__main__':
    sys.exit(main())
