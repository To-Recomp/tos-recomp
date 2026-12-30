#!/usr/bin/env python3
"""How a captured sound track is laid out in time: duration, level per second, silences.

    scripts/audio-activity.py capture.wav [--silence-db -60] [--timeline]

`capture.wav` is what GCRECOMP_DUMP_AUDIO wrote (16-bit stereo, 32 kHz): everything the game played, whatever the host's sound card did. Prints the
duration, the share of seconds whose level is under the silence threshold, the longest silent run (start and length), the loudest second, and with
--timeline one character per second (`#` loud, `+` medium, `.` quiet, ` ` silent) in rows of 60, to see where the movies, the voices and the music are.
Used with the [script] lines of a run (frame / 59.94 is the time in seconds) to place a part of the game on the track. Needs only the standard library."""
import argparse
import array
import math
import sys
import wave


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('wav')
    ap.add_argument('--silence-db', type=float, default=-60.0)
    ap.add_argument('--timeline', action='store_true')
    a = ap.parse_args()
    w = wave.open(a.wav, 'rb')
    rate, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
    if width != 2:
        sys.exit('only 16-bit samples are read')
    levels = []
    while True:
        data = w.readframes(rate)
        if not data:
            break
        s = array.array('h')
        s.frombytes(data[:len(data) // 2 * 2])
        if sys.byteorder == 'big':
            s.byteswap()
        rms = math.sqrt(sum(x * x for x in s) / max(len(s), 1)) / 32768.0
        levels.append(20 * math.log10(rms) if rms > 0 else -120.0)
    n = len(levels)
    if not n:
        sys.exit('no samples')
    quiet = [x < a.silence_db for x in levels]
    longest = (0, 0, 0)
    start = None
    for i, q in enumerate(quiet + [False]):
        if q and start is None:
            start = i
        elif not q and start is not None:
            if i - start > longest[1]:
                longest = (start, i - start, 0)
            start = None
    print('%s: %d s at %d Hz, %d channel(s)' % (a.wav, n, rate, ch))
    print('  silent seconds (< %.0f dB): %d of %d (%.1f %%); longest silent run: %d s from second %d; loudest second: %.1f dB (at %d)' % (
        a.silence_db, sum(quiet), n, 100.0 * sum(quiet) / n, longest[1], longest[0], max(levels), levels.index(max(levels))))
    if a.timeline:
        row = ''.join('#' if x > -25 else '+' if x > -40 else '.' if x >= a.silence_db else ' ' for x in levels)
        for i in range(0, n, 60):
            print('  %4d | %s' % (i, row[i:i + 60]))


if __name__ == '__main__':
    main()
