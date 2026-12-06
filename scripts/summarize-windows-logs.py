#!/usr/bin/env python3
"""One line per run of the logs fetched by scripts/fetch-windows-logs.sh: label, options, how long it ran, and the frame rate
the game measured itself (the [bench] lines of game.err.log), to compare modes played over the same route.

    scripts/summarize-windows-logs.py [LOGS_DIR] [--from SECONDS] [--to SECONDS] [--last N] [--min-draws N]

--from/--to keep only the samples between those game times (default from 20: the first seconds are the game loading), so that
two runs can be compared on the same part of the route. LOGS_DIR defaults to ~/.local/share/tos-recomp/windows-logs."""
import argparse
import os
import re
import statistics


def run_info(d):
    info = {}
    try:
        for line in open(os.path.join(d, 'machine.txt'), encoding='utf-8-sig'):
            k, _, v = line.partition(':')
            info[k.strip()] = v.strip()
    except OSError:
        pass
    return info


def samples(d):
    rows = []
    try:
        for line in open(os.path.join(d, 'game.err.log'), errors='replace'):
            if line.startswith('[bench]'):
                kv = dict(re.findall(r'(\w+)=(-?[\d.]+)', line))
                if 't' in kv and 'fps' in kv:
                    rows.append({k: float(v) for k, v in kv.items()})
    except OSError:
        pass
    return rows


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('logs', nargs='?', default=os.path.expanduser('~/.local/share/tos-recomp/windows-logs'))
    ap.add_argument('--from', dest='t0', type=float, default=20)
    ap.add_argument('--to', dest='t1', type=float, default=1e9)
    ap.add_argument('--last', type=int, default=0)
    ap.add_argument('--min-draws', type=float, default=0, help='keep only the samples with at least this many draws per second (a heavy scene)')
    a = ap.parse_args()
    runs = sorted(x for x in os.listdir(a.logs) if os.path.isdir(os.path.join(a.logs, x)))
    if a.last:
        runs = runs[-a.last:]
    print(f"{'run':<28} {'options':<34} {'vsync':<5} {'ran s':>6} {'n':>5} {'fps med':>7} {'p10':>5} {'min':>5} {'retrace':>7} {'draws/s':>9}")
    for r in runs:
        d = os.path.join(a.logs, r)
        rows = samples(d)
        info = run_info(d)
        sel = [x for x in rows if a.t0 <= x['t'] <= a.t1 and x.get('draws', 0) >= a.min_draws]
        ran = rows[-1]['t'] if rows else 0
        opt = info.get('options', '') or '-'
        vs = info.get('vsync', '') or '-'
        if not sel:
            print(f'{r:<28} {opt[:34]:<34} {vs:<5} {ran:>6.0f} {0:>5}')
            continue
        fps = [x['fps'] for x in sel]
        print(f"{r:<28} {opt[:34]:<34} {vs:<5} {ran:>6.0f} {len(sel):>5} {statistics.median(fps):>7.1f} {pct(fps, .1):>5.1f} {min(fps):>5.1f} "
              f"{statistics.median(x.get('retrace', 0) for x in sel):>7.1f} {statistics.median(x.get('draws', 0) for x in sel):>9.0f}")


if __name__ == '__main__':
    main()
