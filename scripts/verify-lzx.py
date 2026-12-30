#!/usr/bin/env python3
"""Checks src/lzx.cpp against cabextract on every Microsoft Cabinet of a disc's files folder.

    scripts/verify-lzx.py [FILES_DIR] [--no-e8]        (default extracted/disc1/files)

Each file that starts with MSCF is split into its cabinets (a package such as BTL/BTLbg.dat holds many, one after the other); every cabinet is decoded
by tools/lzx_check.cpp and the result compared byte for byte with what cabextract writes. Needs g++ and cabextract. Prints the cabinets that differ or
fail and a count; exit status 1 if there were any. Work files go under /var/tmp."""
import concurrent.futures
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def cabinets(path):
    """(offset, length) of each cabinet of the file: the next starts where cbCabinet ends, after any padding."""
    data = open(path, 'rb').read()
    out, off = [], 0
    while off + 0x24 <= len(data) and data[off:off + 4] == b'MSCF':
        size = struct.unpack_from('<I', data, off + 8)[0]
        out.append((off, size))
        nxt = data.find(b'MSCF', off + size)
        if nxt < 0:
            break
        off = nxt
    return data, out


def check(args):
    tool, work, path, index, blob, e8 = args
    d = tempfile.mkdtemp(dir=work)
    cab, mine, ref = os.path.join(d, 'c.cab'), os.path.join(d, 'mine'), os.path.join(d, 'ref')
    open(cab, 'wb').write(blob)
    r = subprocess.run([tool] + e8 + [cab, mine], capture_output=True, text=True)
    if r.returncode:
        return '%s #%d: %s' % (path, index, r.stderr.strip() or 'lzx_check failed')
    os.mkdir(ref)
    if subprocess.run(['cabextract', '-q', '-d', ref, cab], capture_output=True).returncode:
        return '%s #%d: cabextract failed' % (path, index)
    files = os.listdir(ref)
    if len(files) != 1 or open(os.path.join(ref, files[0]), 'rb').read() != open(mine, 'rb').read():
        return '%s #%d: DIFFERENT' % (path, index)
    return None


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    e8 = ['--no-e8'] if '--no-e8' in sys.argv else []
    files = args[0] if args else os.path.join(ROOT, 'extracted/disc1/files')
    work = tempfile.mkdtemp(dir='/var/tmp', prefix='lzx-verify.')
    tool = os.path.join(work, 'lzx_check')
    subprocess.check_call(['g++', '-O2', '-std=c++17', '-o', tool, os.path.join(ROOT, 'tools/lzx_check.cpp'), os.path.join(ROOT, 'src/lzx.cpp')])
    jobs, total = [], 0
    for r, _, fs in os.walk(files):
        for f in fs:
            p = os.path.join(r, f)
            with open(p, 'rb') as fh:
                if fh.read(4) != b'MSCF':
                    continue
            data, cabs = cabinets(p)
            for i, (off, size) in enumerate(cabs):
                jobs.append((tool, work, os.path.relpath(p, files), i, data[off:off + size], e8))
                total += 1
    bad = []
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        for res in ex.map(check, jobs):
            if res:
                bad.append(res)
                print(res)
    subprocess.run(['rm', '-rf', work])
    print('%d cabinets, %d differ or fail' % (total, len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
