// SPDX-License-Identifier: MIT
#include "lzx.hpp"

#include <algorithm>
#include <cstring>

namespace tos {

namespace {
constexpr unsigned kFastBits = 10;
constexpr unsigned kMinMatch = 2;
constexpr unsigned kNumChars = 256;
constexpr unsigned kPretreeSymbols = 20;
constexpr unsigned kLengthSymbols = 249;
constexpr unsigned kFrameSize = 32768;

// Position slots of a window of 2^bits bytes.
unsigned slots_for(unsigned bits) {
    static const unsigned table[] = {30, 32, 34, 36, 38, 42, 50};  // 15..21
    return table[bits - 15];
}
}  // namespace

// MSB-first bit reader over 16-bit little-endian words, as the format defines. `pos` counts the bytes taken into the buffer.
struct LzxDecoder::Bits {
    const uint8_t* in;
    size_t len;
    size_t pos = 0;
    uint32_t buf = 0;
    int left = 0;

    void ensure(int n) {
        while (left < n) {
            uint32_t w = 0;
            if (pos < len) w = in[pos] | (pos + 1 < len ? uint32_t(in[pos + 1]) << 8 : 0u);
            pos += 2;
            buf |= w << (16 - left);
            left += 16;
        }
    }
    uint32_t peek(int n) const { return n ? buf >> (32 - n) : 0; }
    void remove(int n) {
        buf <<= n;
        left -= n;
    }
    uint32_t read(int n) {
        if (!n) return 0;
        ensure(n);
        const uint32_t v = peek(n);
        remove(n);
        return v;
    }
    // Bit position in the frame.
    size_t logical() const { return pos * 8 - size_t(left); }
    bool overrun() const { return logical() > len * 8; }
};

bool LzxDecoder::Huffman::build(const uint8_t* lengths, unsigned n) {
    elements = n;
    std::memset(count, 0, sizeof count);
    for (unsigned i = 0; i < n; ++i) {
        if (lengths[i] > 16) return false;
        ++count[lengths[i]];
    }
    count[0] = 0;
    int left = 1;  // Kraft: an over-subscribed set of lengths is corrupt, an incomplete one is allowed
    for (int l = 1; l <= 16; ++l) {
        left <<= 1;
        left -= count[l];
        if (left < 0) return false;
    }
    sorted.assign(n, 0);
    uint16_t offs[18] = {};
    for (int l = 1; l <= 16; ++l) offs[l + 1] = uint16_t(offs[l] + count[l]);
    for (unsigned i = 0; i < n; ++i)
        if (lengths[i]) sorted[offs[lengths[i]]++] = uint16_t(i);
    fast.assign(size_t(1) << kFastBits, 0);
    uint32_t code = 0;
    unsigned idx = 0;
    for (unsigned l = 1; l <= 16; ++l) {
        for (unsigned k = 0; k < count[l]; ++k, ++idx, ++code) {
            if (l > kFastBits) continue;
            const uint32_t first = code << (kFastBits - l), span = 1u << (kFastBits - l);
            for (uint32_t j = 0; j < span; ++j) fast[first + j] = uint16_t((sorted[idx] << 5) | l);
        }
        code <<= 1;
    }
    return true;
}

int LzxDecoder::read_symbol(Bits& b, const Huffman& h) {
    b.ensure(16);
    const uint32_t v = b.peek(kFastBits);
    const uint16_t e = h.fast[v];
    if (e) {
        b.remove(e & 31);
        return e >> 5;
    }
    // Longer codes: canonical decoding one bit at a time.
    const uint32_t bits16 = b.peek(16);
    int code = 0, first = 0, index = 0;
    for (int len = 1; len <= 16; ++len) {
        code |= int((bits16 >> (16 - len)) & 1);
        const int cnt = h.count[len];
        if (code - cnt < first) {
            b.remove(len);
            return h.sorted[size_t(index + (code - first))];
        }
        index += cnt;
        first += cnt;
        first <<= 1;
        code <<= 1;
    }
    return -1;
}

bool LzxDecoder::read_lengths(Bits& b, uint8_t* lens, unsigned first, unsigned last) {
    uint8_t pre_len[kPretreeSymbols];
    for (unsigned i = 0; i < kPretreeSymbols; ++i) pre_len[i] = uint8_t(b.read(4));
    Huffman pre;
    if (!pre.build(pre_len, kPretreeSymbols)) return false;
    for (unsigned x = first; x < last;) {
        int z = read_symbol(b, pre);
        if (z < 0) return false;
        if (z == 17 || z == 18) {
            const unsigned y = z == 17 ? b.read(4) + 4 : b.read(5) + 20;
            if (x + y > last) return false;
            std::memset(lens + x, 0, y);
            x += y;
        } else if (z == 19) {
            const unsigned y = b.read(1) + 4;
            int s = read_symbol(b, pre);
            if (s < 0 || x + y > last) return false;
            int v = lens[x] - s;
            if (v < 0) v += 17;
            std::memset(lens + x, v, y);
            x += y;
        } else {
            int v = lens[x] - z;
            if (v < 0) v += 17;
            lens[x++] = uint8_t(v);
        }
    }
    return true;
}

bool LzxDecoder::init(unsigned window_bits) {
    if (window_bits < 15 || window_bits > 21) return false;
    window_bits_ = window_bits;
    posn_slots_ = slots_for(window_bits);
    window_.assign(size_t(1) << window_bits, 0);
    wpos_ = 0;
    r0_ = r1_ = r2_ = 1;
    block_type_ = 0;
    block_remaining_ = block_length_ = 0;
    header_read_ = intel_ = intel_started_ = false;
    intel_filesize_ = intel_curpos_ = frames_ = 0;
    std::memset(main_len_, 0, sizeof main_len_);
    std::memset(length_len_, 0, sizeof length_len_);
    std::memset(aligned_len_, 0, sizeof aligned_len_);
    unsigned j = 0;
    for (unsigned i = 0; i < 52; i += 2) {
        extra_bits_[i] = extra_bits_[i + 1] = uint8_t(j);
        if (i != 0 && j < 17) ++j;
    }
    uint32_t base = 0;
    for (unsigned i = 0; i < 52; ++i) {
        position_base_[i] = base;
        base += 1u << extra_bits_[i];
    }
    return true;
}

bool LzxDecoder::decode_frame(const uint8_t* in, size_t in_len, uint8_t* out, size_t out_len, bool e8_translation) {
    if (window_.empty() || out_len > kFrameSize) return false;
    Bits b{in, in_len};
    const uint32_t mask = uint32_t(window_.size()) - 1;
    if (!header_read_) {
        intel_ = b.read(1) != 0;
        if (intel_) {
            const uint32_t hi = b.read(16), lo = b.read(16);
            intel_filesize_ = (hi << 16) | lo;
        }
        header_read_ = true;
    }
    size_t produced = 0;
    while (produced < out_len) {
        if (block_remaining_ == 0) {
            if (block_type_ == 3 && (block_length_ & 1)) {  // an uncompressed block is padded to a 16-bit boundary
                b.pos += 1;
                b.buf = 0;
                b.left = 0;
            }
            block_type_ = b.read(3);
            const uint32_t hi = b.read(16), lo = b.read(8);
            block_remaining_ = block_length_ = (hi << 8) | lo;
            if (block_type_ < 1 || block_type_ > 3 || block_length_ == 0) return false;
            if (block_type_ == 2) {
                for (unsigned i = 0; i < 8; ++i) aligned_len_[i] = uint8_t(b.read(3));
                if (!aligned_.build(aligned_len_, 8)) return false;
            }
            if (block_type_ == 1 || block_type_ == 2) {
                if (!read_lengths(b, main_len_, 0, kNumChars) || !read_lengths(b, main_len_, kNumChars, kNumChars + posn_slots_ * 8)) return false;
                if (!main_.build(main_len_, kNumChars + posn_slots_ * 8)) return false;
                if (main_len_[0xE8]) intel_started_ = true;
                if (!read_lengths(b, length_len_, 0, kLengthSymbols) || !length_.build(length_len_, kLengthSymbols)) return false;
            } else {
                intel_started_ = true;
                // Back to a byte position: the bit stream skips to the next 16-bit boundary (a whole word when it is on one), then 3 x 32 bits.
                const size_t aligned = (b.logical() / 16 + 1) * 16;
                b.pos = aligned / 8;
                b.buf = 0;
                b.left = 0;
                if (b.pos + 12 > in_len) return false;
                auto le32 = [&](size_t at) { return uint32_t(in[at]) | uint32_t(in[at + 1]) << 8 | uint32_t(in[at + 2]) << 16 | uint32_t(in[at + 3]) << 24; };
                r0_ = le32(b.pos), r1_ = le32(b.pos + 4), r2_ = le32(b.pos + 8);
                b.pos += 12;
            }
        }
        size_t run = std::min<size_t>(block_remaining_, out_len - produced);
        const size_t run_start = run;
        if (block_type_ == 3) {
            if (b.pos + run > in_len) return false;
            for (size_t i = 0; i < run; ++i) {
                const uint8_t c = in[b.pos + i];
                window_[wpos_] = c;
                out[produced + i] = c;
                wpos_ = (wpos_ + 1) & mask;
            }
            b.pos += run;
            run = 0;
        }
        while (run > 0) {
            int sym = read_symbol(b, main_);
            if (sym < 0) return false;
            if (sym < int(kNumChars)) {
                window_[wpos_] = uint8_t(sym);
                out[produced + (run_start - run)] = uint8_t(sym);
                wpos_ = (wpos_ + 1) & mask;
                --run;
                continue;
            }
            sym -= kNumChars;
            unsigned length = unsigned(sym) & 7;
            const unsigned slot = unsigned(sym) >> 3;
            if (length == 7) {
                const int footer = read_symbol(b, length_);
                if (footer < 0) return false;
                length += unsigned(footer);
            }
            length += kMinMatch;
            uint32_t offset;
            if (slot == 0) {
                offset = r0_;
            } else if (slot == 1) {
                offset = r1_;
                r1_ = r0_;
                r0_ = offset;
            } else if (slot == 2) {
                offset = r2_;
                r2_ = r0_;
                r0_ = offset;
            } else {
                if (slot >= posn_slots_) return false;
                const unsigned extra = extra_bits_[slot];
                uint32_t v;
                if (block_type_ == 2 && extra >= 3) {
                    v = b.read(int(extra) - 3) << 3;
                    const int a = read_symbol(b, aligned_);
                    if (a < 0) return false;
                    v += uint32_t(a);
                } else {
                    v = b.read(int(extra));
                }
                offset = position_base_[slot] - 2 + v;
                r2_ = r1_;
                r1_ = r0_;
                r0_ = offset;
            }
            if (length > run || offset == 0 || offset > window_.size()) return false;  // a match does not cross a frame or a block
            uint8_t* o = out + produced + (run_start - run);
            uint32_t src = (wpos_ - offset) & mask;
            for (unsigned i = 0; i < length; ++i) {
                const uint8_t c = window_[src];
                window_[wpos_] = c;
                o[i] = c;
                src = (src + 1) & mask;
                wpos_ = (wpos_ + 1) & mask;
            }
            run -= length;
        }
        produced += run_start;
        block_remaining_ -= uint32_t(run_start);
        if (b.overrun()) return false;
    }
    if (e8_translation && intel_ && intel_started_ && intel_filesize_ && frames_ < 32768 && out_len > 10) {
        int32_t curpos = int32_t(intel_curpos_);
        const int32_t filesize = int32_t(intel_filesize_);
        uint8_t* data = out;
        uint8_t* const end = out + out_len - 10;
        while (data < end) {
            if (*data++ != 0xE8) {
                ++curpos;
                continue;
            }
            const int32_t abs_off = int32_t(uint32_t(data[0]) | uint32_t(data[1]) << 8 | uint32_t(data[2]) << 16 | uint32_t(data[3]) << 24);
            if (abs_off >= -curpos && abs_off < filesize) {
                const int32_t rel = abs_off >= 0 ? abs_off - curpos : abs_off + filesize;
                data[0] = uint8_t(rel), data[1] = uint8_t(rel >> 8), data[2] = uint8_t(rel >> 16), data[3] = uint8_t(rel >> 24);
            }
            data += 4;
            curpos += 5;
        }
    }
    intel_curpos_ += uint32_t(out_len);
    ++frames_;
    return true;
}

}  // namespace tos
