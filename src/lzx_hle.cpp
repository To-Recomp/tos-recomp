// SPDX-License-Identifier: MIT
#include "lzx_hle.hpp"

#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "gcrecomp/runtime.h"
#include "lzx.hpp"

namespace tos {
namespace {

LzxDecoder g_decoder;

// void lzx_init(void* window, int window_bits): the game hands the decoder its window buffer; the native decoder keeps its own.
void lzx_init(gcrecomp::PPCContext* ctx, gcrecomp::Memory*) {
    if (!g_decoder.init(ctx->r[4])) {
        std::fprintf(stderr, "[lzx] window of %u bits is not supported\n", ctx->r[4]);
        std::abort();
    }
}

// int lzx_decode_frame(u8* dst, u32 out_size, const u8* src, u32 in_size): one frame of a cabinet's folder (a CFDATA block); 0 on success.
void lzx_decode_frame(gcrecomp::PPCContext* ctx, gcrecomp::Memory* mem) {
    const uint32_t dst = ctx->r[3], out_size = ctx->r[4], src = ctx->r[5], in_size = ctx->r[6];
    static const bool trace = [] {
        const char* v = std::getenv("TOS_LZX_TRACE");
        return v && *v && *v != '0';
    }();
    mem->guard_range(dst, out_size);  // the GL thread may still be reading what this overwrites (docs/GP_THREADING.md, the store guard)
    uint8_t* out = mem->translate(dst);
    const uint8_t* in = mem->read_ptr(src);
    if (!out || !in || !g_decoder.decode_frame(in, in_size, out, out_size)) {
        std::fprintf(stderr, "[lzx] cannot decode the frame at 0x%08X (%u -> %u bytes)\n", src, in_size, out_size);
        std::abort();
    }
    mem->mark_written(dst, out_size);  // the textures decoded from this memory are stale
    if (trace) std::fprintf(stderr, "[lzx] %u -> %u bytes\n", in_size, out_size);
    ctx->r[3] = 0;
}

}  // namespace

void register_lzx_hle() {
    // TOS_LZX_NATIVE=0: the game's own (recompiled) decoder runs instead, the A/B check for a picture that looks wrong after a load.
    if (const char* v = std::getenv("TOS_LZX_NATIVE"); v && std::strcmp(v, "0") == 0) return;
    gcrecomp::register_game_hle("lzx_init", &lzx_init);
    gcrecomp::register_game_hle("lzx_decode_frame", &lzx_decode_frame);
}

}  // namespace tos
