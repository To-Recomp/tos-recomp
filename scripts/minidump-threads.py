#!/usr/bin/env python3
"""Read a Windows full-memory minidump (the hang-<pid>.dmp that packaging/windows/run-test.ps1 writes) and print what each
thread is doing: its instruction pointer, and the code addresses found on its stack, as module+offset and, for the game's
own executable, as function names from its PDB (public symbols, read with llvm-pdbutil).

    scripts/minidump-threads.py hang-1234.dmp [--exe bin/tos_game.exe] [--frames 40] [--stack-kb 64]

--exe is the game executable the dump came from, with its .pdb beside it (build-windows-game.sh keeps both in its pack/bin);
without it addresses stay module+offset. llvm-pdbutil (and c++filt, when present, for readable C++ names) must be on PATH. The
game's PDB holds public symbols only (the objects are built with -g0): names, no source lines. The generated functions are
named func_<guest address>, the guest PowerPC address they were recompiled from.

The stack listing is a scan, not an unwind: a word on the stack that points into a code section is printed whether or not it
is a real return address, so read it from the top and trust the first few lines of each thread most. It needs no debugger and
no Windows tools. The dump holds the game's memory: do not share it."""
import argparse
import bisect
import shutil
import struct
import subprocess
import sys


def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def u64(b, o): return struct.unpack_from('<Q', b, o)[0]


class Dump:
    def __init__(self, path):
        self.f = open(path, 'rb')
        self.data = memoryview(self.f.read())
        d = self.data
        if bytes(d[:4]) != b'MDMP':
            sys.exit(f'{path}: not a minidump')
        n, rva = u32(d, 8), u32(d, 12)
        self.streams = {}
        for i in range(n):
            t, size, off = struct.unpack_from('<III', d, rva + 12 * i)
            self.streams[t] = (off, size)
        self.modules = self._modules()
        self.ranges = self._memory()
        self.threads = self._threads()

    def _str(self, rva):
        n = u32(self.data, rva)
        return bytes(self.data[rva + 4:rva + 4 + n]).decode('utf-16-le')

    def _modules(self):
        off, _ = self.streams[4]
        out = []
        for i in range(u32(self.data, off)):
            o = off + 4 + 108 * i
            base, size = u64(self.data, o), u32(self.data, o + 8)
            out.append((base, size, self._str(u32(self.data, o + 20))))
        return sorted(out)

    def _memory(self):
        # Memory64ListStream (full dump): the descriptors, then the bytes back to back from BaseRva
        if 9 not in self.streams:
            sys.exit('this dump has no memory list: take it with "MiniDump <pid> <file> full"')
        off, _ = self.streams[9]
        n, base_rva = u64(self.data, off), u64(self.data, off + 8)
        out, rva = [], base_rva
        for i in range(n):
            start, size = struct.unpack_from('<QQ', self.data, off + 16 + 16 * i)
            out.append((start, size, rva))
            rva += size
        return sorted(out)

    def _threads(self):
        off, _ = self.streams[3]
        out = []
        for i in range(u32(self.data, off)):
            o = off + 4 + 48 * i
            tid = u32(self.data, o)
            ctx_size, ctx_rva = struct.unpack_from('<II', self.data, o + 40)
            ctx = self.data[ctx_rva:ctx_rva + ctx_size]
            out.append({'tid': tid, 'suspend': u32(self.data, o + 4), 'rip': u64(ctx, 0xF8), 'rsp': u64(ctx, 0x98)})
        return out

    def read(self, addr, size):
        starts = [r[0] for r in self.ranges]
        i = bisect.bisect_right(starts, addr) - 1
        if i < 0:
            return b''
        start, length, rva = self.ranges[i]
        if addr >= start + length:
            return b''
        n = min(size, start + length - addr)
        return bytes(self.data[rva + (addr - start):rva + (addr - start) + n])

    def module_of(self, addr):
        for base, size, name in self.modules:
            if base <= addr < base + size:
                return base, name
        return None


class Symbols:
    """Public symbols of the game's PDB, looked up by RVA; only code addresses of the executable's code sections count."""

    def __init__(self, exe):
        pdb = exe.rsplit('.', 1)[0] + '.pdb'
        self.sections = self._sections(exe)
        self.rvas, self.names = [], []
        if not shutil.which('llvm-pdbutil'):
            print('llvm-pdbutil not found: no function names', file=sys.stderr)
            return
        out = subprocess.run(['llvm-pdbutil', 'dump', '--publics', pdb], capture_output=True, text=True).stdout
        found, name = [], None
        for line in out.splitlines():
            line = line.strip()
            if 'S_PUB32' in line:
                name = line.split('`')[1] if '`' in line else None
            elif name and line.startswith('flags =') and 'addr =' in line:
                sec, off = line.split('addr =')[1].strip().split(':')
                sec, off = int(sec, 10), int(off, 10)
                if 1 <= sec <= len(self.sections):
                    found.append((self.sections[sec - 1][0] + off, name))
                name = None
        found.sort()
        self.rvas = [f[0] for f in found]
        self.names = self._demangle([f[1] for f in found])

    @staticmethod
    def _sections(exe):
        b = open(exe, 'rb').read(4096)
        pe = u32(b, 0x3C)
        nsec = struct.unpack_from('<H', b, pe + 6)[0]
        opt = struct.unpack_from('<H', b, pe + 20)[0]
        out = []
        for i in range(nsec):
            o = pe + 24 + opt + 40 * i
            name = b[o:o + 8].rstrip(b'\0').decode()
            vsize, rva, _, _, _, _, _, _, ch = struct.unpack_from('<IIIIIIHHI', b, o + 8)
            out.append((rva, vsize, name, ch))
        return out

    @staticmethod
    def _demangle(names):
        tool = shutil.which('llvm-cxxfilt') or shutil.which('c++filt')
        if not tool:
            return names
        r = subprocess.run([tool], input='\n'.join(names) + '\n', capture_output=True, text=True)
        out = r.stdout.splitlines()
        return out if len(out) == len(names) else names

    def is_code(self, rva):
        return any(r <= rva < r + v and name == '.text' for r, v, name, _ in self.sections)

    def name(self, rva):
        i = bisect.bisect_right(self.rvas, rva) - 1
        if i < 0:
            return None
        return f'{self.names[i]}+{rva - self.rvas[i]:#x}'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('dump')
    ap.add_argument('--exe', help='the game executable (its .pdb beside it) to name functions')
    ap.add_argument('--frames', type=int, default=40)
    ap.add_argument('--stack-kb', type=int, default=64)
    a = ap.parse_args()
    d = Dump(a.dump)
    exe_name = a.exe.replace('\\', '/').rsplit('/', 1)[-1].lower() if a.exe else None
    syms = Symbols(a.exe) if a.exe else None
    print('modules:')
    for base, size, name in d.modules:
        print(f'  {base:#018x} {size:>10} {name}')

    def is_game(name): return exe_name and name.replace('\\', '/').rsplit('/', 1)[-1].lower() == exe_name

    def code_label(addr):
        """module+offset (and the function for the game); None for an address that is not code of the game / not in a module."""
        m = d.module_of(addr)
        if not m:
            return None
        base, name = m
        short = name.replace('\\', '/').rsplit('/', 1)[-1]
        off = addr - base
        if is_game(name):
            if not syms.is_code(off):
                return None
            return f'{short}+{off:#x}  {syms.name(off) or ""}'.rstrip()
        return f'{short}+{off:#x}'

    for t in d.threads:
        stack = d.read(t['rsp'], a.stack_kb * 1024)
        print(f"\nthread {t['tid']}  suspend={t['suspend']}  rip: {code_label(t['rip']) or hex(t['rip'])}")
        shown, prev = 0, None
        for i in range(0, len(stack) - 7, 8):
            lab = code_label(u64(stack, i))
            if not lab or lab == prev:
                continue
            prev = lab
            print(f'    {lab}')
            shown += 1
            if shown >= a.frames:
                break


if __name__ == '__main__':
    main()
