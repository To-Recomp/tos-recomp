#!/usr/bin/env python3
"""What the game was doing around the moments marked with F8 (gcrecomp docs/DEBUGGING.md, "Marking a slowdown").

    scripts/marks.py game.err.log [--around 3]

For each `[mark] t=` line: the `[pace]` and `[bench]` seconds within `--around` seconds before it (the delay of a person pressing a key), and the frames of that
window that ran long, with the guest's memory operations (a frame of millions is the game computing) and its waits. Needs a run made with GCRECOMP_BENCH=1."""
import argparse
import re


def num(v):
    m = re.match(r'([\d.]+)([KM]?)$', v)
    return float(m.group(1)) * {'': 1, 'K': 1e3, 'M': 1e6}[m.group(2)] if m else 0.0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('log')
    ap.add_argument('--around', type=float, default=3.0)
    a = ap.parse_args()
    marks, pace, bench, frames, sguard = [], {}, {}, [], {}
    for line in open(a.log, errors='replace'):
        if line.startswith('[mark]'):
            marks.append(float(re.search(r't=([\d.]+)', line).group(1)))
        elif line.startswith('[pace]'):
            d = dict(re.findall(r'(\w+)=([\d.]+)', line))
            pace[float(d['t'])] = d
        elif line.startswith('[bench]'):
            d = {k: num(v) for k, v in re.findall(r'(\w+)=([\d.]+[KM]?)', line)}
            bench[d['t']] = d
        elif line.startswith('[frame]'):
            m = re.search(r'\[frame\] t=([\d.]+) (\w+) work=([\d.]+) busy=([\d.]+) wait=([\d.]+) idle=([\d.]+) iv=([\d.]+) ops=(\d+)', line)
            if m and int(m.group(8)) < 1 << 40:
                frames.append((float(m.group(1)), m.group(2), float(m.group(3)), float(m.group(4)), float(m.group(5)), float(m.group(6)), int(m.group(8))))
        elif line.startswith('[sguard] t='):
            m = re.search(r't=([\d.]+) stalls=(\d+)', line)
            sguard[float(m.group(1))] = int(m.group(2))
    if not marks:
        print('no [mark] line (F8 in the game window, run with GCRECOMP_BENCH=1)')
        return 1
    for i, t in enumerate(marks, 1):
        lo = t - a.around
        print('== mark %d at t=%.1f s' % (i, t))
        print('   t      fps  frames over  busy  idle  wait  draws/s efbmem readback_ms swap_ms stalls')
        for pt in sorted(pace):
            if lo <= pt <= t + 1.5:
                p, b = pace[pt], bench.get(pt, {})
                print('  %6.1f %5.1f %6s %4s %5.1f %5.1f %5.1f %8.0f %6.0f %11.0f %7.0f %6d' % (
                    pt, b.get('fps', 0), p['frames'], p['over'], float(p['busy']), float(p['idle']), float(p['wait']), b.get('draws', 0),
                    b.get('efbmem', 0), b.get('readback_ms', 0), b.get('swap_ms', 0), sguard.get(pt, 0)))
        long_frames = [f for f in frames if lo <= f[0] <= t + 1.5 and f[2] > 20]
        for f in long_frames[:12]:
            print('   frame t=%.3f work %.0f ms (busy %.0f, GXDrawDone wait %.0f, idle %.0f), %.1f M memory operations' % (f[0], f[2], f[3], f[4], f[5], f[6] / 1e6))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
