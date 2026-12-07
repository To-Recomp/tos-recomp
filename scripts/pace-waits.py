#!/usr/bin/env python3
"""Who the game waits for, in the slow seconds and in the fluid ones: the `[wait]` and `[idle]` lines of a run (gcrecomp GCRECOMP_BENCH, docs/BENCHMARK.md).

    scripts/pace-waits.py LOG [--tag wait|idle] [--from S] [--over F] [--names symbols/GQSF.csv]

Each `[wait]` line lists, for one second, the places where a guest thread slept (OSSleepThread): `queue<caller:sleeps x ms`. For the VI retrace queue
(the one slept on about 50 times a second) the caller is the address after a game's call to VIWaitForRetrace. Each `[idle]` line lists the places where
the threads were asleep *while every guest thread was* (the processor had nothing to run): `queue<lr<up:intervals x ms`, lr the return address of the call
into the scheduler and up the one above it. A second is slow when half its frames overran a retrace period (`[pace]`; --over F changes the share, default
0.5). The table gives, per place, the sleeps (or idle intervals) and the milliseconds per frame in the slow seconds and in the fluid ones, the places that
grow most in the slow seconds first: a place that sleeps twice per frame only in the slow seconds is a wait the game adds there.
LOG is a game's stderr log (a Windows run's game.err.log, or the run.log of scripts/play.sh). --names resolves the call site to its function."""
import argparse
import bisect
import re
from collections import defaultdict


def functions(path):
    """(sorted start addresses, names) from a symbols CSV whose rows carry an address and a name; empty without it."""
    starts, names = [], {}
    if not path:
        return starts, names
    for row in open(path, errors='replace'):
        m = re.match(r'\s*(?:0x)?([0-9A-Fa-f]{8})\s*[,;\s]\s*([^,;\s]+)', row)
        if m:
            starts.append(int(m.group(1), 16))
            names[int(m.group(1), 16)] = m.group(2)
    starts.sort()
    return starts, names


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('log')
    ap.add_argument('--from', dest='t0', type=float, default=30)
    ap.add_argument('--names')
    ap.add_argument('--tag', choices=('wait', 'idle'), default='wait', help='which lines to read (default wait)')
    ap.add_argument('--over', type=float, default=0.5, help='share of overrun frames that makes a second slow (default 0.5; 0.08 finds the seconds with scattered late frames)')
    a = ap.parse_args()
    starts, names = functions(a.names)

    pace, waits = {}, {}
    for line in open(a.log, errors='replace'):
        if line.startswith('[pace]'):
            kv = {k: float(v) for k, v in re.findall(r'(\w+)=(-?[\d.]+)', line)}
            pace[round(kv['t'])] = kv
        elif line.startswith('[%s]' % a.tag):
            t = round(float(re.search(r't=([\d.]+)', line).group(1)))
            waits[t] = [(int(q, 16), int(c, 16), int(u, 16) if u else 0, int(n), float(ms))
                        for q, c, u, n, ms in re.findall(r'([0-9A-F]{8})<([0-9A-F]{8})(?:<([0-9A-F]{8}))?:(\d+)x([\d.]+)', line)]

    groups = {'slow': [], 'fluid': []}
    for t, p in pace.items():
        if t >= a.t0 and t in waits:
            groups['slow' if p['over'] / p['frames'] >= a.over else 'fluid'].append(t)
    if not groups['slow']:
        print('no slow second in this run (after %.0f s)' % a.t0)
        return
    frames = {g: sum(pace[t]['frames'] for t in ts) for g, ts in groups.items()}
    total = {g: defaultdict(lambda: [0, 0.0]) for g in groups}
    for g, ts in groups.items():
        for t in ts:
            for q, c, u, n, ms in waits[t]:
                total[g][(q, c, u)][0] += n
                total[g][(q, c, u)][1] += ms

    def where(c):
        if not starts:
            return ''
        i = bisect.bisect_right(starts, c) - 1
        return ' in %s+0x%X' % (names[starts[i]], c - starts[i]) if i >= 0 else ''

    print('%d slow seconds (%d frames), %d fluid seconds (%d frames); per frame: %s / ms asleep (all threads)\n' % (
        len(groups['slow']), frames['slow'], len(groups['fluid']), frames['fluid'], 'sleeps' if a.tag == 'wait' else 'idle intervals'))
    print('%-8s %-8s %-8s %17s %17s' % ('queue', 'caller' if a.tag == 'wait' else 'lr', 'up', 'slow', 'fluid'))

    def per_frame_ms(g, k):
        return total[g].get(k, [0, 0.0])[1] / frames[g] if frames[g] else 0.0

    keys = sorted(set(total['slow']) | set(total['fluid']), key=lambda k: -(per_frame_ms('slow', k) - per_frame_ms('fluid', k)))
    for k in keys[:12]:
        cells = []
        for g in ('slow', 'fluid'):
            n, ms = total[g].get(k, [0, 0.0])
            cells.append('%5.2f / %6.2f ms' % (n / frames[g], ms / frames[g]) if frames[g] else '-')
        print('%08X %08X %08X %17s %17s%s' % (k[0], k[1], k[2], cells[0], cells[1], where(k[1]) + (where(k[2]).replace(' in ', ' / above: ') if k[2] else '')))


if __name__ == '__main__':
    main()
