#!/usr/bin/env python3
"""Compare runs of the same game on different machines from their `[pace]` and `[bench]` lines (gcrecomp GCRECOMP_BENCH, docs/BENCHMARK.md).

    scripts/compare-pace.py LABEL=LOG [LABEL=LOG ...] [--from S] [--timeline LABEL]

LOG is a game's stderr log: a Windows run's game.err.log (scripts/fetch-windows-logs.sh), or the run.log of scripts/play.sh on Linux. It must come from a
build that prints `idle=` and `busy=` on the `[pace]` line (older logs have `cpu=` only and are skipped for the busy table).

Three tables:
  * the guest's busy time per frame at the same draw load (draws per second), over the seconds whose frames did not overrun a retrace period: how much
    faster one machine runs the game's own work. The draw load stands in for the scene; it is not the same scene.
  * the seconds where half the frames overran a period: busy + GXDrawDone wait + idle = work per frame. A frame of 40 ms with a few ms of busy time and
    an idle time of one period is a frame the game itself spent a retrace waiting: the machine does not matter there.
  * with --timeline LABEL, that run in 15 s blocks, to match a route (village, world map, battle) with the numbers.
--from S skips the first S seconds of every run (default 30: the title screen and the first load)."""
import argparse
import re
import statistics as st


def load(path):
    pace, bench = {}, {}
    for line in open(path, errors='replace'):
        if line.startswith('[pace]') or line.startswith('[bench]'):
            kv = {k: float(v) for k, v in re.findall(r'(\w+)=(-?[\d.]+)', line)}
            (pace if line.startswith('[pace]') else bench)[round(kv['t'])] = kv
    return {k: (pace[k], bench[k]) for k in pace if k in bench}


def wavg(rows, field):
    n = sum(p['frames'] for p, _ in rows)
    return sum(p[field] * p['frames'] for p, _ in rows) / n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('runs', nargs='+', metavar='LABEL=LOG')
    ap.add_argument('--from', dest='t0', type=float, default=30)
    ap.add_argument('--timeline')
    a = ap.parse_args()
    runs = {}
    for spec in a.runs:
        label, _, path = spec.partition('=')
        runs[label] = {k: v for k, v in load(path).items() if k >= a.t0}
    width = max(len(l) for l in runs) + 2

    bins = [(100000, 200000), (200000, 300000), (300000, 400000), (400000, 600000)]
    print('guest busy ms per frame, by draw load (draws/s); seconds whose frames did not overrun a period; median (seconds)')
    print(' ' * width + ''.join('%16s' % ('%d-%dk' % (lo // 1000, hi // 1000)) for lo, hi in bins))
    for label, d in runs.items():
        cells = []
        for lo, hi in bins:
            r = [(p, b) for p, b in d.values() if lo <= b['draws'] < hi and p['over'] / p['frames'] < 0.1 and 'busy' in p]
            cells.append('%5.1f (%4d)' % (st.median(p['busy'] for p, _ in r), len(r)) if len(r) >= 5 else '-')
        print('%-*s' % (width, label) + ''.join('%16s' % c for c in cells))

    print('\nseconds where half the frames overran a retrace period')
    for label, d in runs.items():
        slow = [v for v in d.values() if v[0]['over'] / v[0]['frames'] >= 0.5 and 'busy' in v[0]]
        if slow:
            print('%-*s %3d s  busy %5.1f + GXDrawDone wait %4.1f + idle %5.1f = work %5.1f ms; interval %5.1f ms; %7.0f draws/s' % (
                width, label, len(slow), wavg(slow, 'busy'), wavg(slow, 'wait'), wavg(slow, 'idle'), wavg(slow, 'work'), wavg(slow, 'iv'),
                st.median(b['draws'] for _, b in slow)))
        else:
            print('%-*s none' % (width, label))

    print('\nwhole run: median images/s, frames whose work overran a period')
    for label, d in runs.items():
        rows = list(d.values())
        frames = sum(p['frames'] for p, _ in rows)
        print('%-*s %5.1f images/s, %4.1f%% of the frames overran' % (width, label, st.median(b['fps'] for _, b in rows), 100.0 * sum(p['over'] for p, _ in rows) / frames))

    if a.timeline:
        d = load(dict(s.partition('=')[::2] for s in a.runs)[a.timeline])
        print('\n%s in 15 s blocks: images/s, draws/s, work = busy + wait + idle (ms), interval, %% of the frames over a period' % a.timeline)
        for t in range(0, int(max(d) // 15 * 15 + 15), 15):
            rows = [d[k] for k in d if t <= k < t + 15 and 'busy' in d[k][0]]
            if rows:
                frames = sum(p['frames'] for p, _ in rows)
                print('%3d-%3d %5.1f %8.0f  %5.1f = %5.1f + %4.1f + %5.1f  %5.1f  %4.0f%%' % (
                    t, t + 15, st.mean(b['fps'] for _, b in rows), st.mean(b['draws'] for _, b in rows), wavg(rows, 'work'), wavg(rows, 'busy'),
                    wavg(rows, 'wait'), wavg(rows, 'idle'), wavg(rows, 'iv'), 100.0 * sum(p['over'] for p, _ in rows) / frames))


if __name__ == '__main__':
    main()
