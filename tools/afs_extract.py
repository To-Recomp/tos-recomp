#!/usr/bin/env python3
"""Extract the entries of an AFS archive; ADX/AHX audio entries become WAV files.

Usage: afs_extract.py ARCHIVE.afs OUTDIR [--first N] [--count N] [--raw]

The Tales of Symphonia voice archives (CV/cht_*.afs, BTL/btlvoice.afs) hold CRI
audio. Two header flavours are handled:
  * encoding 0x10 (AHX): MPEG-2 layer II frames with the fixed header FFF5E0C0
    whose padding was stripped, decoded as vgmstream does: every frame is padded back
    to 0x414 bytes, decoded with ffmpeg's mp2 decoder, then labelled with the sample
    rate stored in the CRI header (the MPEG header's rate is ignored by CRI).
  * anything else is written as the raw entry (.bin) so nothing is silently dropped.
Needs ffmpeg on PATH. Output is game-derived: never commit it.
"""
import argparse
import os
import struct
import subprocess
import sys
import wave

AHX_HEADER = bytes.fromhex("fff5e0c0")
AHX_FRAME = 0x414


def entries(data):
    if data[:4] != b"AFS\0":
        sys.exit("not an AFS archive")
    n = struct.unpack("<I", data[4:8])[0]
    for i in range(n):
        off, size = struct.unpack("<II", data[8 + 8 * i : 16 + 8 * i])
        yield i, data[off : off + size]


def ahx_frames(body):
    """Split the AHX payload on its fixed frame header and pad each frame."""
    pos = 0
    out = bytearray()
    while pos < len(body) and body[pos : pos + 4] == AHX_HEADER:
        nxt = body.find(AHX_HEADER, pos + 4)
        end = nxt if nxt != -1 else len(body)
        frame = body[pos : min(end, pos + AHX_FRAME)]
        out += frame + bytes(AHX_FRAME - len(frame))
        pos = end
    return bytes(out)


def decode_ahx(entry):
    """Return (rate, pcm16 mono bytes) or None when the entry is not valid AHX."""
    if len(entry) < 0x30 or entry[:2] != b"\x80\x00" or entry[4] != 0x10:
        return None
    start = struct.unpack(">H", entry[2:4])[0] + 4
    rate, samples = struct.unpack(">II", entry[8:16])
    frames = ahx_frames(entry[start:])
    if not frames:
        return None
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "mp3", "-i", "-", "-f", "s16le", "-ac", "1", "-"],
        input=frames, capture_output=True, check=True,
    )
    return rate, r.stdout[: samples * 2]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archive")
    ap.add_argument("outdir")
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--count", type=int, default=None)
    ap.add_argument("--raw", action="store_true", help="write every entry unconverted as .bin")
    a = ap.parse_args()
    data = open(a.archive, "rb").read()
    os.makedirs(a.outdir, exist_ok=True)
    done = 0
    for i, e in entries(data):
        if i < a.first:
            continue
        if a.count is not None and done >= a.count:
            break
        done += 1
        dec = None if a.raw else decode_ahx(e)
        if dec is None:
            open(os.path.join(a.outdir, "%04d.bin" % i), "wb").write(e)
            continue
        rate, pcm = dec
        with wave.open(os.path.join(a.outdir, "%04d.wav" % i), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm)
    print("%d entries written to %s" % (done, a.outdir))


if __name__ == "__main__":
    main()
