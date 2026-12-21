# Platforms other than GameCube

Only GameCube is recompiled today (`dumps.toml`, seven releases: GQSE, GQSF, GQSD, GQSI, GQSP, GQSS, GTOJ). Every other platform needs a new recompiler and runtime; none of it exists yet.

## Releases of the game and what each needs

| Platform | Releases | Input the player provides | Engine needed |
| --- | --- | --- | --- |
| PlayStation 2 | Japan `SLPS-25400` (the only one) | the disc image (ISO 9660), read by `torecomp-disc` | new: R5900, VU0/VU1, GS, IOP |
| PlayStation 3, Symphonia Chronicles | USA, Europe, Europe with Graces f, Japan (Unisonant Pack) | decrypted ISO or `PS3_GAME` folder | new: Cell PPU and SPU, RSX |
| PlayStation 3, Dawn of the New World HD | USA, Europe | decrypted game folder | as above |
| Switch, Remastered | USA, Japan, Asia (Europe shares the US build) [INFERENCE] | extracted `exefs`/`romfs` | new: AArch64, NVN |
| Wii, Dawn of the New World (the sequel) | USA, Europe, Japan rev 0 and 1 | disc image (`common` reads GameCube only) | gcrecomp plus Wii (IOS, WPAD) |
| Windows (Steam), PlayStation 4, Xbox One | Remaster and HD ports | not started | native x86-64 / AArch64 |

GameCube: USA, Japan, Germany, France, Italy, United Kingdom, Spain, two discs each. The catalog entry only names France, Japan and USA; the other four regions are in `dumps.toml` but not in the catalog.

## Policy: encrypted platforms

No repository of the collection contains decryption code or keys (`AGENTS.md`). For PS3 and Switch the player decrypts the game with existing third-party tools before running the prepare step, and gives `tos-prepare` the decrypted result (PS3: decrypted ISO or `PS3_GAME` folder; Switch: extracted `exefs`/`romfs`). Keys never enter a repository. A reader for those platforms only parses plain, already decrypted data.

## PlayStation 2 (Japan, `SLPS-25400`): what is done

- `common` reads the image: `iso9660::Image` (ISO 9660, 2048-byte sectors) and the CRI `CVMH` archives (`TOS*.CVM`, volume behind a 0x1800-byte header) that the disc stores as files. `torecomp-disc info|hash|list|identify|extract` accept PS2 images; `list <disc> TOSROOT.CVM` and `extract --unverified <disc> <out> TOSROOT.CVM` go inside a CVM.
- `dumps.toml` has the release (`status = "unsupported"`), matched by serial and whole-image SHA-1. `tos-prepare` still only accepts GameCube discs.

## PlayStation 2: findings

- Disc: `SYSTEM.CNF` (`BOOT2 = cdrom0:\SLPS_254.00;1`, NTSC), `SLPS_254.00` (3.5 MB), `IOPRP300.IMG` (standard IOP replacement image), `IRXARC.BIN` (IOP modules, `sio2man` first), nine CVM archives: ROOT, MAP, EV, CV, CHT, BTL, FIELD, SND, MOV (about 3.5 GB). The game reads them through its own `CDV:` layer.
- Executable: one static ELF32, MIPS III with R5900 flags (`0x20924000`), entry `0x100008`, one load segment `0x100000` (file size `0x369b00`, memory size `0x431600`) plus BSS. About 895 000 words, of which roughly 5 200 look like COP2 (VU0 macro mode) and 3 200 like MMI. Section headers carry no symbol table.
- It uses the Sony `libgraph`, `libpad`, `libmc`, SIF RPC and DMA to the GIF/VIF1/VU1 (`sceGsSyncPath` strings), so the runtime has to provide the EE kernel syscalls, SIF/IOP services (CD, pad, memory card, SPU2 sound through a game IOP module "nuSound"), DMA, VIF1/VU1 microcode execution and the GS.

## PlayStation 2: front end (done, `ps2recomp/`)

On `SLPS_254.00`: 4 869 functions (1 entry, 3 424 by call, 116 by code pointer, 708 by data pointer, 620 by sweep), 458 163 instructions reached, 144 jump tables resolved, 5 `jr` unresolved, 858 `jalr`, no invalid word reached. The code occupies `0x100000` to about `0x2d0800`; the rest of the file is data. A comparison with LLVM's MIPS III disassembler over the whole file agrees on every instruction both decode (aliases aside). Not checked against a reference: MMI, FPU and COP2 operand details. `ps2-analyze sdk` identifies 259 SDK functions, 201 of them named: 157 of the 161 libkernel syscall wrappers by number (the other four have no ps2sdk name); `sceSifBindRpc` (13 call sites pass a `0x8000xxxx` server id in `a1` and 0 in `a2`) and `sceSifCallRpc` (67 call sites pass the address of a client bound that way in `a0` and a small number in `a1`); `sceGsSyncPath`, `sceGsSetDefLoadImage`, five `sceMtap*` and `sceCdChgSys` by strings that name them; and, by the command sent, 10 `scePad*` (the command constant libpad builds in the buffer), 14 `sceMc*` (`mcserv` RPC number) and 11 `sceCd*` (`cdvdman` S/N-command number), each only when no other function sends the same command and ps2sdk has one function for it. 58 more are tagged with their library only (stdio, sif, pad, mc, cdvd, libc, fileio, iopheap, loadfile). A function that binds an SDK server or sends a command to a bound client belongs to that server's library; the constants are propagated through branches and loops (`ps2-analyze sdk` prints the reason per function). Not named: `libgraph`, stdio, `loadfile`, `iopheap`, the pad calls that send no command constant (`scePadInfoAct`, `scePadInfoMode`, `scePadRead`) and the memory-card calls that share a command (`sceMcMkdir`/`sceMcOpen`, `sceMcSetFileInfo`/`sceMcRename`).

## PlayStation 2: what is left, in order

1. Names for the rest of the SDK functions (`libgraph`, stdio, the DMA and VU0 libraries, `loadfile`, `iopheap`). They have no RPC command to send; their evidence is code shape, which needs a reference binary of the same SDK release.
2. Done in `ps2recomp`: the C++ generator (`ps2-gen`; the whole PS2 executable translates and compiles with GCC, 460 068 instructions in 38 files, and a synthetic program passes end to end on Linux and Windows CI) and the EE side of the runtime (memory map without a TLB, integer/MMI/FPU/VU0-macro semantics, threads, semaphores, alarms, interrupts and the system calls). Also done: the SIF layer and the IOP as native services (command channel, RPC, disc reads, the file service of this SDK's libc with its completion commands, module loading by name, pad, memory-card stub), DMA with chain mode, timers, the GIF/GS rasterizer and VIF1/VU1. On the Japanese release the executable now boots, reboots the IOP, loads its IOP modules from the disc, mounts its nine archives and runs a frame loop at 60 Hz; the GS draws the loading frames, but their textures are still empty, so the picture stays black: the boot code waits for something that is not identified yet. Still missing: IOP code for the game's own sound modules, the SPU2, movie playback (IPU), a window with pad input and audio output, a real memory card.
3. IOP side: HLE of the SIF RPC services the game binds (CD, pad, mc, sound), reading the files from the extracted CVM tree.
4. VU1 microprograms (interpret or translate) and VIF1 unpacking, then a GS renderer on the host GPU.
5. SPU2 audio, movies (`TOSMOV.CVM`, 1.1 GB), saves as memory card images.

Each of these is a project of its own; a verdict is green only when the game state was observed (the rule of `recomp/AGENTS.md`).

## PS3 Chronicles: findings on the data (USA disc)

- The disc holds Symphonia (`USRDIR/SYMPHONIA`) and Ratatosk (`USRDIR/RATATOSK`) side by side, each with `ARCHIVE/R01..R05/{FILEHEADER.TOFHDB, TLFILE.TLDAT}`, `RAWDATA/` (movies `.USM`, sound `.AWB`/`.ACB`) and `MODULE/<region>/` (`SYMPHONIA.SPRX`, `TL*.SPRX`); the main `EBOOT.BIN` is a small loader (SELF).
- `.AWB` is CRI AFS2 (read by `torecomp-pack`): `BGM.AWB` has 112 entries, aligned to 32 bytes, whose payloads start `80 00 .. 03 12 04` (ADX audio). Entry sizes add up to the file size.
- `TLFILE.TLDAT` is a pack of files indexed by `FILEHEADER.TOFHDB` (read by `torecomp-pack list-tldat|extract-tldat|check-tldat`). The index is big endian with 32-bit offsets on PS3 (the reader also accepts 64-bit and little-endian layouts, which other Tales of games use): a header of offsets and counts, a table of name hashes, then 40-byte entries (size, stored size, offset, name hash, extension). Files have a hash instead of a name. A stored file is raw; a smaller one is a `TLZC` container: 64 KiB blocks, each a raw LZMA stream (the 5 property bytes `5d 00 00 01 00` sit once in the header), with a `u16` size table in front; a size of 0 marks a stored block. `check-tldat` decodes every file of `SYMPHONIA/ARCHIVE/R01` (USA, 84 198 files, 2.4 GB) and of `R02` (1 755 files), and every decoded size equals the index. The commonest types in `R01` are `TOANMB` (27 329), `TOTEXP_P`/`TOTEXB_D` (texture pairs), `TOMDLP_P`/`TOMDLB_D` (model pairs), `PAC`, `MXD` and `BIN`; the file formats themselves are not decoded.
- Not done: a UDF reader (the image is read with existing tools such as 7-Zip), USM demuxing.
