#!/usr/bin/env python3
"""The button presses of a play session, as the window layer saw them and as the game read them (gcrecomp docs/DEBUGGING.md, "What the game reads from the pad").

    scripts/pad-presses.py game.err.log [--button 0x0200] [--from S] [--to S]

Needs a run made with GCRECOMP_BENCH=1: `[padin]` lines (the buttons read from the keyboard or the gamepad) and `[pad]` lines (what the game's PADRead returned).
For each press of a button (GameCube mask: A 0x0100, B 0x0200, X 0x0400, Y 0x0800, START 0x1000, Z 0x0010, R 0x0020, L 0x0040): when it went down and up in each of the two
logs, how long it lasted in milliseconds, and whether the game ever saw it. Presses the game did not see are the ones shorter than its polling; the delay between the two
is how late the game read it."""
import argparse
import re

NAMES = {0x0100: 'A', 0x0200: 'B', 0x0400: 'X', 0x0800: 'Y', 0x1000: 'START', 0x0010: 'Z', 0x0020: 'R', 0x0040: 'L',
         0x0001: 'left', 0x0002: 'right', 0x0004: 'down', 0x0008: 'up'}


def events(path, tag):
    out = []
    for line in open(path, errors='replace'):
        m = re.match(r'\[%s\] t=([\d.]+) buttons=([0-9A-Fa-f]+)' % tag, line)
        if m:
            out.append((float(m.group(1)), int(m.group(2), 16)))
    return out


def presses(ev, mask):
    res, down = [], None
    prev = 0
    for t, b in ev:
        if (b & mask) and not (prev & mask):
            down = t
        elif not (b & mask) and (prev & mask) and down is not None:
            res.append((down, t))
            down = None
        prev = b
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('log')
    ap.add_argument('--button', default='0x0200')
    ap.add_argument('--from', dest='t0', type=float, default=0)
    ap.add_argument('--to', dest='t1', type=float, default=1e9)
    a = ap.parse_args()
    mask = int(a.button, 16)
    pin, pad = events(a.log, 'padin'), events(a.log, 'pad')
    if not pin:
        print('no [padin] line (run with GCRECOMP_BENCH=1 and press buttons)')
        return 1
    ins, reads = presses(pin, mask), presses(pad, mask)
    print('button %s: %d presses seen by the window layer, %d by the game' % (NAMES.get(mask, a.button), len(ins), len(reads)))
    print('   down (s)  held (ms)  game saw it  after (ms)  game held (ms)')
    for d, u in ins:
        if not (a.t0 <= d <= a.t1):
            continue
        seen = [(gd, gu) for gd, gu in reads if gu >= d and gd <= u + 0.05]
        if seen:
            gd, gu = seen[0]
            print('  %8.3f  %8.0f  yes         %8.0f  %12.0f' % (d, (u - d) * 1e3, (gd - d) * 1e3, (gu - gd) * 1e3))
        else:
            print('  %8.3f  %8.0f  NO' % (d, (u - d) * 1e3))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
