#!/usr/bin/env python3
"""The scenes of a scripted run (tests/input-scripts/gqsf-world-map-battle.txt), one row each: how the game and the host spent their time.

    scripts/route-phases.py LABEL=LOG [LABEL=LOG ...]

LOG is the game's stderr log of a run with GCRECOMP_BENCH and TOS_SCRIPT: the `[script] frame N: shot NAME` lines mark the scenes (frame N is
a retrace count, which the `[bench] retraces=` counter turns into a second), `[pace]` and `[bench]` give the per-second figures. Scenes:
village (field-start .. village-exit), world map (world-map .. battle-start), battle (battle-hud .. battle-end).
Per scene: images/s, share of frames over a period, and per frame in ms: work = busy (guest running) + wait (GXDrawDone) + idle (every guest
thread asleep); then the host's milliseconds per second: parse (command parser thread), draw (GL thread), pipe_sync (the guest waiting for the
renderer at an EFB copy), swap, apply+add+flush (state changes)."""
import re
import sys

SCENES = [('village', 'field-start', 'village-exit'), ('world map', 'world-map', 'battle-start'), ('battle', 'battle-hud', 'battle-end')]
# tests/input-scripts/gqsf-battles.txt: five battles, markers battle-N-start / -hud / -end
SCENES += [('battle %d' % n, 'battle-%d-hud' % n, 'battle-%d-end' % n) for n in range(1, 6)]


def load(path):
    marks, bench, pace = {}, {}, {}
    for line in open(path, errors='replace'):
        m = re.search(r'\[script\] frame (\d+): shot (\S+)', line)
        if m:
            marks[m.group(2)] = int(m.group(1))
        elif line.startswith('[bench]') or line.startswith('[pace]'):
            kv = {k: float(v.rstrip('/s')) for k, v in re.findall(r'(\w+)=(-?[\d.]+)', line)}
            (bench if line.startswith('[bench]') else pace)[round(kv['t'])] = kv
    return marks, bench, pace


def seconds_of(marks, bench):
    """second of the run at which the retrace counter reached each mark"""
    out = {}
    for name, frame in marks.items():
        for t in sorted(bench):
            if bench[t].get('retraces', 0) >= frame:
                out[name] = t
                break
    return out


def avg(rows, f, weight=None):
    if not rows:
        return 0.0
    if weight:
        n = sum(r[weight] for r in rows)
        return sum(r[f] * r[weight] for r in rows) / n if n else 0.0
    return sum(r[f] for r in rows) / len(rows)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    print('%-34s %-10s %4s %7s %6s  %5s = %5s + %4s + %5s   %5s %5s %6s %5s %6s' % (
        'run', 'scene', 's', 'img/s', 'late%', 'work', 'busy', 'wait', 'idle', 'parse', 'draw', 'psync', 'swap', 'state'))
    for spec in sys.argv[1:]:
        label, _, path = spec.partition('=')
        marks, bench, pace = load(path)
        at = seconds_of(marks, bench)
        for scene, a, b in SCENES:
            if a not in at and a.startswith('battle-'):
                continue   # the run is not the five-battle script
            if a not in at or b not in at:
                print('%-34s %-10s (marker %s or %s missing)' % (label, scene, a, b))
                continue
            ts = [t for t in sorted(pace) if at[a] + 1 <= t <= at[b] - 1 and t in bench]
            pr = [pace[t] for t in ts]
            br = [bench[t] for t in ts]
            if not pr:
                continue
            frames = sum(p['frames'] for p in pr)
            print('%-34s %-10s %4d %7.1f %6.1f  %5.1f = %5.1f + %4.1f + %5.1f   %5.0f %5.0f %6.0f %5.0f %6.0f' % (
                label, scene, len(ts), avg(br, 'fps'), 100.0 * sum(p['over'] for p in pr) / frames, avg(pr, 'work', 'frames'),
                avg(pr, 'busy', 'frames'), avg(pr, 'wait', 'frames'), avg(pr, 'idle', 'frames'), avg(br, 'parse_ms'), avg(br, 'draw_ms'),
                avg(br, 'pipe_sync_ms'), avg(br, 'swap_ms'), sum(avg(br, f) for f in ('apply_ms', 'add_ms', 'flush_ms'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
