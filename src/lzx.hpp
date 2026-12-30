// SPDX-License-Identifier: MIT
//
// LZX decoder for Microsoft Cabinet data (the compression of the game's .cab and BTL/*.dat packages): one frame per call, the state
// (window, repeated offsets, Huffman trees) kept between calls, as the game's own decoder (guest function 0x8015C30C) does.
//
// Written from the public description of the format (MS-PATCH / the CAB specification); checked against cabextract on every cabinet of the
// disc (scripts/verify-lzx.sh).
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace tos {

class LzxDecoder {
public:
    // window_bits: 15..21 (the cabinets of the game use 15). Resets everything.
    bool init(unsigned window_bits);

    // Decodes the next frame: `in` holds the frame's compressed bytes (a CFDATA block), `out` receives exactly `out_len` bytes
    // (at most 32768). Returns false on a corrupt stream (the output is then undefined). `e8_filesize_translation`: apply the
    // x86 call-operand translation the stream header asks for (cabextract does).
    bool decode_frame(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len, bool e8_translation = true);

    unsigned window_bits() const { return window_bits_; }

private:
    struct Huffman {
        std::vector<uint16_t> fast;   // 1 << kFastBits entries: symbol << 5 | length, 0 = longer than kFastBits
        std::vector<uint16_t> sorted; // symbols ordered by (length, symbol)
        uint16_t count[17] = {};      // symbols per length
        unsigned elements = 0;
        bool build(const uint8_t* lengths, unsigned n);
    };

    struct Bits;
    bool read_lengths(Bits& b, uint8_t* lengths, unsigned first, unsigned last);
    int read_symbol(Bits& b, const Huffman& h);

    unsigned window_bits_ = 0;
    unsigned posn_slots_ = 0;
    std::vector<uint8_t> window_;
    uint32_t wpos_ = 0;
    uint32_t r0_ = 1, r1_ = 1, r2_ = 1;
    unsigned block_type_ = 0;  // 0: none yet, 1 verbatim, 2 aligned, 3 uncompressed
    uint32_t block_remaining_ = 0, block_length_ = 0;
    bool header_read_ = false, intel_ = false, intel_started_ = false;
    uint32_t intel_filesize_ = 0, intel_curpos_ = 0, frames_ = 0;
    uint8_t main_len_[256 + 8 * 51] = {};
    uint8_t length_len_[249] = {};
    uint8_t aligned_len_[8] = {};
    Huffman main_, length_, aligned_;
    uint32_t position_base_[52] = {};
    uint8_t extra_bits_[52] = {};
};

}  // namespace tos
