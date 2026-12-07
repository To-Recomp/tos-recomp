#!/usr/bin/env python3
"""Are the late frames the game's own work, or time lost elsewhere? From the `[frame]` lines of a run (gcrecomp GCRECOMP_BENCH).

    scripts/late-frames.py LABEL=LOG [LABEL=LOG ...] [--from S]

A `[frame]` line is written for the late frames (work over a retrace period, at most six a second) and for one ordinary frame a second:
`t work busy wait idle iv ops sync`, times in ms, `ops` the guest memory operations executed from the retrace that released the guest to the end of the
frame's commands, `sync` the ms of busy time the guest spent waiting for the render pipeline. busy = work - wait - idle is the guest's wall time. So busy / ops is the wall time per unit of the guest's work: about the same in
a late frame as in an ordinary one means the frame had more to do (a slower processor is the limit); much longer means time was lost to the host or
the system (a preempted thread, a driver stall, a wait inside a synchronisation).
Per run and kind: frames, median and 90th percentile of work, busy and ops, then ms of busy time per million operations (median) and the late frames
with the longest busy time per operation."""
import argparse
import re
import statistics as st


def load(path, t0):
    rows = []
    for line in open(path, errors='replace'):
        m = re.match(r'\[frame\] t=([\d.]+) (late|ok) work=([\d.]+) busy=([\d.]+) wait=([\d.]+) idle=([\d.]+) iv=([\d.]+) ops=(\d+)(?: sync=([\d.]+))?', line)
        if m and float(m.group(1)) >= t0:
            t, kind, work, busy, wait, idle, iv, ops, sync = m.groups()   # older logs have no sync: 0
            rows.append(dict(t=float(t), kind=kind, work=float(work), busy=float(busy), wait=float(wait), idle=float(idle), iv=float(iv), ops=int(ops),
                             sync=float(sync or 0)))
    return rows


def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))] if v else 0.0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('runs', nargs='+', metavar='LABEL=LOG')
    ap.add_argument('--from', dest='t0', type=float, default=30)
    a = ap.parse_args()
    for spec in a.runs:
        label, _, path = spec.partition('=')
        rows = load(path, a.t0)
        print('== %s' % label)
        print('%-5s %5s  %-19s %-19s %-21s %-12s %s' % ('kind', 'n', 'work ms med/p90', 'busy ms med/p90', 'ops (M) med/p90', 'sync ms med', 'busy-sync ms per Mops (median)'))
        per = {}
        for kind in ('ok', 'late'):
            k = [r for r in rows if r['kind'] == kind and r['ops'] > 0]
            if not k:
                continue
            ratio = [(r['busy'] - r['sync']) / (r['ops'] / 1e6) for r in k]
            per[kind] = st.median(ratio)
            print('%-5s %5d  %7.1f / %-9.1f %7.1f / %-9.1f %8.2f / %-10.2f %-12.1f %6.2f' % (
                kind, len(k), st.median(r['work'] for r in k), q([r['work'] for r in k], .9), st.median(r['busy'] for r in k), q([r['busy'] for r in k], .9),
                st.median(r['ops'] for r in k) / 1e6, q([r['ops'] for r in k], .9) / 1e6, st.median(r['sync'] for r in k), per[kind]))
        if 'ok' in per and 'late' in per:
            print('late frames cost %.2fx the (busy - sync) time per operation of ordinary ones' % (per['late'] / per['ok']))
        worst = sorted((r for r in rows if r['kind'] == 'late' and r['ops'] > 0), key=lambda r: -(r['busy'] - r['sync']) / r['ops'])[:5]
        for r in worst:
            print('  t=%7.2f work %5.1f busy %5.1f (sync %4.1f) wait %4.1f idle %5.1f ops %5.2fM -> %5.1f ms/Mops' % (
            r['t'], r['work'], r['busy'], r['sync'], r['wait'], r['idle'], r['ops'] / 1e6, (r['busy'] - r['sync']) / (r['ops'] / 1e6)))


if __name__ == '__main__':
    main()
