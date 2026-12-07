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


def stamp(text):
    """Seconds since midnight-less epoch of 'YYYY-MM-DD[T ]HH:MM:SS.fff' (the local wall clock of the Windows machine; only differences are used)."""
    from datetime import datetime
    t = text.strip().replace('/', '-').replace('T', ' ')[:23]
    for fmt in ('%Y-%m-%d %H:%M:%S.%f', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(t, fmt).timestamp()
        except ValueError:
            pass
    return None


def hardware(d, t0, t1):
    """What the graphics card and the processor did (gpu.csv, threads.csv of run-test.ps1) between game seconds t0 and t1, or []."""
    started = stamp(run_info(d).get('date', ''))
    if started is None:
        return []
    out = []
    try:
        gpu = []
        for line in open(os.path.join(d, 'gpu.csv'), errors='replace').read().splitlines()[1:]:
            c = [x.strip() for x in line.split(',')]
            if len(c) >= 8 and stamp(c[0]) is not None and t0 <= stamp(c[0]) - started - 1 <= t1:
                gpu.append((c[1], float(c[2].split()[0]), float(c[4].split()[0]), float(c[6].split()[0])))
        if gpu:
            states = {}
            for g in gpu:
                states[g[0]] = states.get(g[0], 0) + 1
            out.append('  gpu    n=%d  use med %.0f%% p90 %.0f%%  clock med %.0f MHz (min %.0f max %.0f)  power med %.0f W  states %s' % (
                len(gpu), statistics.median(g[2] for g in gpu), pct([g[2] for g in gpu], .9), statistics.median(g[1] for g in gpu),
                min(g[1] for g in gpu), max(g[1] for g in gpu), statistics.median(g[3] for g in gpu), states))
    except OSError:
        pass
    try:
        busiest, total = [], []
        for line in open(os.path.join(d, 'threads.csv'), errors='replace').read().splitlines():
            c = line.split(';')
            when = stamp(c[0]) if c else None
            if when is None or not (t0 <= when - started - 1 <= t1):
                continue
            top = [int(x.split(':')[1]) for x in c[2].split(',') if ':' in x]
            if top:
                busiest.append(top[0])
                total.append(float(c[1]))
        if busiest:
            out.append('  cpu    n=%d  busiest thread med %.0f%% p90 %.0f%% (a core is %d%%) at/over 90%% in %.0f%% of the samples  whole process med %.0f%% of a core' % (
                len(busiest), statistics.median(busiest), pct(busiest, .9), 100, 100.0 * sum(b >= 90 for b in busiest) / len(busiest), statistics.median(total)))
    except OSError:
        pass
    return out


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
        for line in hardware(d, a.t0, a.t1):
            print(line)


if __name__ == '__main__':
    main()
