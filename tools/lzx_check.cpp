// SPDX-License-Identifier: MIT
//
// lzx_check CAB [--no-e8] OUT: decodes the one folder of a Microsoft Cabinet (LZX) with src/lzx.cpp and writes the folder's data to OUT.
// scripts/verify-lzx.sh compares that with cabextract's output for every cabinet of a disc.
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "../src/lzx.hpp"

static uint32_t le32(const uint8_t* p) { return uint32_t(p[0]) | uint32_t(p[1]) << 8 | uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24; }
static unsigned le16(const uint8_t* p) { return unsigned(p[0]) | unsigned(p[1]) << 8; }

int main(int argc, char** argv) {
    bool e8 = true;
    std::vector<const char*> args;
    for (int i = 1; i < argc; ++i) {
        if (!std::strcmp(argv[i], "--no-e8")) e8 = false;
        else args.push_back(argv[i]);
    }
    if (args.size() != 2) {
        std::fprintf(stderr, "usage: lzx_check [--no-e8] CAB OUT\n");
        return 2;
    }
    FILE* f = std::fopen(args[0], "rb");
    if (!f) return std::perror(args[0]), 2;
    std::vector<uint8_t> d;
    uint8_t chunk[1 << 16];
    for (size_t n; (n = std::fread(chunk, 1, sizeof chunk, f)) > 0;) d.insert(d.end(), chunk, chunk + n);
    std::fclose(f);
    if (d.size() < 0x24 || std::memcmp(d.data(), "MSCF", 4) != 0) return std::fprintf(stderr, "not a cabinet\n"), 1;
    const unsigned flags = le16(&d[0x1E]), folders = le16(&d[0x1A]);
    size_t at = 0x24;
    unsigned cb_folder = 0, cb_data = 0;
    if (flags & 4) {
        const unsigned cbh = le16(&d[at]);
        cb_folder = d[at + 2], cb_data = d[at + 3];
        at += 4 + cbh;
    }
    if (folders != 1) return std::fprintf(stderr, "%u folders\n", folders), 1;
    const uint32_t data_off = le32(&d[at]);
    const unsigned frames = le16(&d[at + 4]), type = le16(&d[at + 6]);
    (void)cb_folder;
    if ((type & 0xF) != 3) return std::fprintf(stderr, "compression type %04X is not LZX\n", type), 1;
    tos::LzxDecoder dec;
    if (!dec.init((type >> 8) & 0x1F)) return std::fprintf(stderr, "window bits %u\n", (type >> 8) & 0x1F), 1;
    FILE* o = std::fopen(args[1], "wb");
    if (!o) return std::perror(args[1]), 2;
    size_t p = data_off;
    std::vector<uint8_t> out(32768);
    for (unsigned i = 0; i < frames; ++i) {
        if (p + 8 + cb_data > d.size()) return std::fprintf(stderr, "frame %u: truncated\n", i), 1;
        const unsigned cb = le16(&d[p + 4]), cu = le16(&d[p + 6]);
        p += 8 + cb_data;
        if (p + cb > d.size() || cu > 32768) return std::fprintf(stderr, "frame %u: bad sizes\n", i), 1;
        if (!dec.decode_frame(&d[p], cb, out.data(), cu, e8)) return std::fprintf(stderr, "frame %u: decode error\n", i), 1;
        std::fwrite(out.data(), 1, cu, o);
        p += cb;
    }
    std::fclose(o);
    return 0;
}
