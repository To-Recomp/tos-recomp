#!/usr/bin/env python3
"""Summarise the [bench] lines of a game log: how many seconds ran at 60 fps, where it dropped, how heavy the frames were.

    summarize.py game.log
"""
import re
import statistics as st
import sys


def num(x):
    x = x.rstrip("%")
    scale = {"K": 1e3, "M": 1e6}
    return float(x[:-1]) * scale[x[-1]] if x and x[-1] in scale else float(x)


def main():
    rows = []
    for line in open(sys.argv[1], errors="replace"):
        if line.startswith("[bench]"):
            rows.append(dict(re.findall(r"(\w+)=([\d.]+[KM]?%?)", line)))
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
    if heavy:
        print(f"heavy seconds (more than 12 000 draws a frame): {len(heavy)}   mean fps {st.mean(num(r['fps']) for r in heavy):.1f}"
              f"   mean draws/frame {st.mean(num(r['draws']) / num(r['fps']) for r in heavy):.0f}")
        if all("cpu" in r for r in heavy):
            print(f"  process CPU {st.mean(num(r['cpu']) for r in heavy):.0f}%   parse {st.mean(per_frame(r, 'parse_ms') for r in heavy):.1f} ms/frame"
                  f"   draw {st.mean(per_frame(r, 'draw_ms') for r in heavy):.1f} ms/frame")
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
