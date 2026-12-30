#!/usr/bin/env bash
# src/lzx.cpp on cabinets built here (no game data): stored (uncompressed) LZX blocks, one and several frames, an odd block length (the pad byte), and a
# truncated frame, which has to be refused. The compressed paths (Huffman blocks, matches, the E8 translation) are checked against cabextract on every
# cabinet of a disc by scripts/verify-lzx.py.
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d /var/tmp/lzx-test.XXXXXX); trap 'rm -rf "$work"' EXIT
g++ -O1 -std=c++17 -Wall -Wextra -o "$work/lzx_check" "$here/tools/lzx_check.cpp" "$here/src/lzx.cpp"
python3 - "$work" <<'PY'
import os, struct, sys, random
work = sys.argv[1]
random.seed(7)

class Bits:
    def __init__(self): self.bits = []
    def put(self, v, n): self.bits += [(v >> (n - 1 - i)) & 1 for i in range(n)]
    def words(self):
        b = self.bits + [0] * (-len(self.bits) % 16)
        return b''.join(struct.pack('<H', int(''.join(map(str, b[i:i + 16])), 2)) for i in range(0, len(b), 16))

def stored_frame(data, first):
    """One frame holding a stored block of all `data` (the stream header only on the first frame of the folder)."""
    b = Bits()
    if first: b.put(0, 1)                       # no E8 translation
    b.put(3, 3); b.put(len(data) >> 8 & 0xFFFF, 16); b.put(len(data) & 0xFF, 8)   # block type 3, 24-bit length
    n = len(b.bits)
    b.put(0, 16 - n % 16)                       # pad to the next 16-bit boundary (a whole word when already on one)
    raw = b.words() + struct.pack('<III', 1, 1, 1) + data
    return raw + (b'\0' if len(data) & 1 else b'')

def cabinet(frames, sizes, name='T.BIN'):
    folder_off = 0x24 + 4
    files_off = folder_off + 8
    file_rec = struct.pack('<IIHHHH', sum(sizes), 0, 0, 0, 0, 0) + name.encode() + b'\0'
    data_off = files_off + len(file_rec)
    cfdata = b''.join(struct.pack('<IHH', 0, len(f), s) + f for f, s in zip(frames, sizes))
    total = data_off + len(cfdata)
    hdr = b'MSCF' + struct.pack('<IIIIIBBHHHHH', 0, total, 0, files_off, 0, 3, 1, 1, 1, 4, 0, 0) + struct.pack('<HBB', 0, 0, 0)
    folder = struct.pack('<IHH', data_off, len(frames), 0x0F03)
    return hdr + folder + file_rec + cfdata

cases = {}
a = bytes(random.randrange(256) for _ in range(1000))
cases['one'] = (cabinet([stored_frame(a, True)], [len(a)]), a)
b = bytes(random.randrange(256) for _ in range(999))      # odd length: a pad byte follows the block
cases['odd'] = (cabinet([stored_frame(b, True)], [len(b)]), b)
c1, c2 = bytes(random.randrange(256) for _ in range(32768)), bytes(random.randrange(256) for _ in range(500))
cases['two'] = (cabinet([stored_frame(c1, True), stored_frame(c2, False)], [len(c1), len(c2)]), c1 + c2)
for k, (cab, data) in cases.items():
    open(os.path.join(work, k + '.cab'), 'wb').write(cab)
    open(os.path.join(work, k + '.want'), 'wb').write(data)
cab = bytearray(cases['one'][0]); open(os.path.join(work, 'cut.cab'), 'wb').write(bytes(cab[:-40]))
PY
for k in one odd two; do
  "$work/lzx_check" "$work/$k.cab" "$work/$k.got"
  cmp "$work/$k.want" "$work/$k.got" || { echo "FAIL: $k differs"; exit 1; }
done
if "$work/lzx_check" "$work/cut.cab" "$work/cut.got" 2>/dev/null; then echo "FAIL: a truncated cabinet was accepted"; exit 1; fi
echo "lzx-test: ok"
