#!/usr/bin/env python3
"""Summarise the [bench] lines of a game log: how many seconds ran at 60 fps, where it dropped, how heavy the frames were.

    summarize.py game.log [RUN_DIR]
"""
import re
import statistics as st
import sys


def num(x):
    x = x.rstrip("%")
    scale = {"K": 1e3, "M": 1e6}
    return float(x[:-1]) * scale[x[-1]] if x and x[-1] in scale else float(x)


def list_captures(run):
    """The F10 bundles, the F9 recordings and the periodic pictures of a run."""
    import os
    diag = os.path.join(run, "diag")
    items = sorted(os.listdir(diag)) if os.path.isdir(diag) else []
    bundles = [i for i in items if os.path.isdir(os.path.join(diag, i))]
    recs = [i for i in items if i.endswith(".gprec")]
    shots = os.listdir(os.path.join(run, "shots")) if os.path.isdir(os.path.join(run, "shots")) else []
    if not (bundles or recs or shots):
        return
    print("captures: " + f"{len(bundles)} F10 bundle(s), {len(recs)} F9 recording(s), {len(shots)} picture(s)")
    for b in bundles:
        print("  bundle " + b)
    for r in recs:
        print(f"  recording {r} ({os.path.getsize(os.path.join(diag, r)) / 1e6:.0f} MB)")


def main():
    rows = []
    for line in open(sys.argv[1], errors="replace"):
        if line.startswith("[bench]"):
            rows.append(dict(re.findall(r"(\w+)=([\d.]+[KM]?%?)", line)))
    if len(sys.argv) > 2:
        list_captures(sys.argv[2])
    if not rows:
        print("no [bench] line in the log (did the game start?)")
        return
    fps = [num(r["fps"]) for r in rows]
    below = [r for r in rows if num(r["fps"]) < 55]
    print(f"seconds: {len(rows)}   mean fps: {st.mean(fps):.1f}   minimum: {min(fps):.1f}")
    print(f"seconds below 55 fps: {len(below)} ({100 * len(below) / len(rows):.1f}%)   below 30: {sum(1 for x in fps if x < 30)}")

    def per_frame(r, key):
        return num(r[key]) / max(1.0, num(r["fps"]))

    heavy = [r for r in rows if "draws" in r and num(r["draws"]) / max(1.0, num(r["fps"])) > 12000]

    def mean(rs, f):
        vals = [f(r) for r in rs]
        return st.mean(vals) if vals else 0.0

    # Where the time of a frame goes, per class of seconds: the milliseconds of each stage per presented frame (the bench line has
    # them per second), and the frame timeline fields of the newer builds (crit_*: the guest's time to write a frame's commands, how long
    # the guest waited for the GPU thread, how long the parse thread and the GL thread were still busy after the guest had finished).
    breakdown = [("parse", "parse_ms"), ("draw (GL thread)", "draw_ms"), ("  apply state", "apply_ms"), ("  add to batch", "add_ms"),
                 ("  flush (upload+GL)", "flush_ms"), ("guest wait (syncs)", "pipe_sync_ms"), ("swap", "swap_ms"), ("readback", "readback_ms"),
                 ("ring wait", "ringwait_ms")]
    timeline_fields = [("crit_guest_ms", "guest: commands of a frame"), ("crit_wait_ms", "guest: waiting in syncs"),
                       ("crit_parse_ms", "parse thread still busy after the guest finished"), ("crit_gl_ms", "GL thread still busy after the parse thread"),
                       ("overlap_ms", "parse and GL working on the same frame at once"), ("ahead_ms", "parse started before the guest finished"),
                       ("crit_swap_ms", "swap"), ("crit_lat_ms", "last command written -> frame submitted")]
    classes = [("heavy (>12000 draws/frame)", heavy), ("below 35 fps", [r for r in rows if num(r["fps"]) < 35]),
               ("57+ fps", [r for r in rows if num(r["fps"]) >= 57])]
    for name, rs in classes:
        if not rs:
            continue
        print(f"{name}: {len(rs)} seconds   mean fps {mean(rs, lambda r: num(r['fps'])):.1f}"
              f"   draws/frame {mean(rs, lambda r: num(r.get('draws', '0')) / max(1.0, num(r['fps']))):.0f}"
              f"   vertices/frame {mean(rs, lambda r: num(r.get('verts', '0')) / max(1.0, num(r['fps']))):.0f}"
              f"   GL draw calls/frame {mean(rs, lambda r: num(r.get('gldraws', '0')) / max(1.0, num(r['fps']))):.0f}"
              f"   process CPU {mean(rs, lambda r: num(r.get('cpu', '0'))):.0f}%   idle {mean(rs, lambda r: num(r.get('idle', '0'))):.0f}%")
        parts = [f"{label} {mean(rs, lambda r: per_frame(r, key)):.2f}" for label, key in breakdown if all(key in r for r in rs)]
        if parts:
            print("  ms per frame: " + ";  ".join(parts))
        # What a draw costs (the frames are made of 8-9 vertex draws, so the per-draw cost is what the threads add up): microseconds per draw.
        # The heavy class is the mean of the seconds' ratios, as before; the others are the sums over the seconds (a second with almost no draws
        # would otherwise dominate the mean of ratios).
        def per_draw_us(key):
            if name.startswith("heavy"):
                return mean(rs, lambda r: num(r[key]) * 1000 / max(1.0, num(r["draws"])))
            draws = sum(num(r["draws"]) for r in rs)
            return sum(num(r[key]) for r in rs) * 1000 / draws if draws else 0.0

        per_draw = [f"{label} {per_draw_us(key):.3f}" for label, key in
                    [("parse thread", "parse_ms"), ("GL thread (draw_ms)", "draw_ms"), ("  of which apply state (includes the flush it triggers)", "apply_ms"),
                     ("  add to batch", "add_ms"), ("  flush", "flush_ms"), ("guest waiting in syncs", "pipe_sync_ms")]
                    if all(key in r and "draws" in r for r in rs)]
        if per_draw:
            print("  microseconds per draw: " + ";  ".join(per_draw))
        if all("gpulight_draws" in r for r in rs):
            gl = sum(num(r["gpulight_draws"]) for r in rs)
            fb = sum(num(r["gpulight_fallback_draws"]) for r in rs)
            draws = sum(num(r["draws"]) for r in rs)
            if gl or fb:
                print(f"  GPU lighting (experimental): {gl:.0f} draws lit by the vertex shader ({100 * gl / max(1.0, draws):.0f}% of the draws), "
                      f"{fb:.0f} lit draws stayed on the CPU path")
        if all("gpuxform_draws" in r for r in rs):
            xf = sum(num(r["gpuxform_draws"]) for r in rs)
            fb = sum(num(r["gpuxform_fallback_draws"]) for r in rs)
            if xf or fb:
                reasons = ", ".join(f"{label} {sum(num(r.get(key, '0')) for r in rs):.0f}" for label, key in
                                    [("per-vertex texture matrix", "gpuxform_fb_tex_matrix_index"), ("lines/points", "gpuxform_fb_primitive"), ("other", "gpuxform_fb_other")])
                print(f"  GPU transform (experimental): {xf:.0f} draws transformed by the vertex shader ({100 * xf / max(1.0, xf + fb):.0f}% of the draws), "
                      f"{fb:.0f} stayed on the CPU path ({reasons})")
        gpu = [num(r["gpu_ms"]) for r in rs if "gpu_ms" in r]
        if gpu:
            print(f"  GPU time of a frame's draws (timer query): {st.mean(gpu):.2f} ms")
        timed = [r for r in rs if num(r.get("crit_frames", "0")) > 0]  # seconds in which the timeline matched at least one frame
        crit = [f"{label}: {st.median(num(r[key]) for r in timed):.2f}" for key, label in timeline_fields if timed and all(key in r for r in timed)]
        if crit:
            print("  frame timeline (ms per frame, median of the seconds):")
            for c in crit:
                print("    " + c)
    timeline = "".join("3" if x < 35 else ("6" if x >= 57 else "m") for x in fps)
    print("timeline (6 = 57+ fps, m = between, 3 = under 35):")
    for i in range(0, len(timeline), 100):
        print("  " + timeline[i:i + 100])
    worst = sorted(rows, key=lambda r: num(r["fps"]))[:8]
    print("slowest seconds (t, fps, draws/frame, cpu%, idle%):")
    for r in worst:
        print("  t=%s fps=%s draws/frame=%.0f cpu=%s idle=%s" % (r["t"], r["fps"], num(r.get("draws", "0")) / max(1.0, num(r["fps"])), r.get("cpu", "?"), r.get("idle", "?")))


if __name__ == "__main__":
    main()
