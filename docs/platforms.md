# Platforms other than GameCube

GameCube is the only platform with a release (`dumps.toml`, seven releases: GQSE, GQSF, GQSD, GQSI, GQSP, GQSS, GTOJ). PlayStation 2, PlayStation 3 and Switch Remastered run on their own recompilers and run-times (`ps2recomp`, `ps3recomp`, `nxrecomp`) and play the first hours with scripted input, but have no release yet; the sequel on Wii is tracked in `tosdnw-recomp`. Windows (Steam), PlayStation 4 and Xbox One are not started.

## Releases of the game and what each needs

| Platform | Releases | Input the player provides | Engine needed |
| --- | --- | --- | --- |
| PlayStation 2 | Japan `SLPS-25400` (the only one) | the disc image (ISO 9660), read by `torecomp-disc` | `ps2recomp`: R5900, VU0/VU1, GS, IOP (in progress) |
| PlayStation 3, Symphonia Chronicles | USA, Europe, Europe with Graces f, Japan (Unisonant Pack) | decrypted ISO or `PS3_GAME` folder | `ps3recomp`: Cell PPU and SPU, RSX (in progress) |
| PlayStation 3, Dawn of the New World HD | USA, Europe | decrypted game folder | as above |
| Switch, Remastered | USA, Japan, Asia (Europe shares the US build) [INFERENCE] | extracted `exefs`/`romfs` | `nxrecomp`: AArch64, NVN (in progress) |
| Wii, Dawn of the New World (the sequel) | USA, Europe, Japan rev 0 and 1 | disc image (RVZ, WIA, ISO) | `gcrecomp` (branch `wii-mem2`: MEM2, IOS, WPAD); tracked in `tosdnw-recomp` |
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

## PlayStation 2: state of the run-time (`ps2recomp/`, Japanese release)

Observed on the Japanese disc with scripted input: Namco logo, memory card notice, option menus, the opening movie with its sound, the title screen, New Game, the Iselia classroom, walking in the village, a first battle (Lloyd, Colette and Genis against a zombie and a ghost) and a save to the virtual memory card followed by a load after a full restart. The executable and the three code overlays (`R_RD_OV_BTL/M1/SFD.BIN` in `TOSROOT.CVM`) are translated ahead of time from the player's disc with `ps2-gen - OUT --iso DISC --config config/SLPS_254.00.cfg`.

Speed work since then (`ps2recomp` M17 and M18): textures made on the GPU, the presenting window, VU1 on a thread of its own, one condition variable per EE thread.

Limits: the opening movie shows block artefacts that are not explained; the game still runs below full speed in heavy scenes (10 to 17 frames per second were measured before the speed work; not re-measured); US and PAL releases have other overlays and are not configured (no disc to test); the game has only been run on Linux (the code builds with MSVC in CI); the player has not confirmed any of this yet.

## PS3 Chronicles: findings on the data (USA disc)

- The disc holds Symphonia (`USRDIR/SYMPHONIA`) and Ratatosk (`USRDIR/RATATOSK`) side by side, each with `ARCHIVE/R01..R05/{FILEHEADER.TOFHDB, TLFILE.TLDAT}`, `RAWDATA/` (movies `.USM`, sound `.AWB`/`.ACB`) and `MODULE/<region>/` (`SYMPHONIA.SPRX`, `TL*.SPRX`); the main `EBOOT.BIN` is a small loader (SELF).
- `.AWB` is CRI AFS2 (read by `torecomp-pack`): `BGM.AWB` has 112 entries, aligned to 32 bytes, whose payloads start `80 00 .. 03 12 04` (ADX audio). Entry sizes add up to the file size.
- `TLFILE.TLDAT` is a pack of files indexed by `FILEHEADER.TOFHDB` (read by `torecomp-pack list-tldat|extract-tldat|check-tldat`). The index is big endian with 32-bit offsets on PS3 (the reader also accepts 64-bit and little-endian layouts, which other Tales of games use): a header of offsets and counts, a table of name hashes, then 40-byte entries (size, stored size, offset, name hash, extension). Files have a hash instead of a name. A stored file is raw; a smaller one is a `TLZC` container: 64 KiB blocks, each a raw LZMA stream (the 5 property bytes `5d 00 00 01 00` sit once in the header), with a `u16` size table in front; a size of 0 marks a stored block. `check-tldat` decodes every file of `SYMPHONIA/ARCHIVE/R01` (USA, 84 198 files, 2.4 GB) and of `R02` (1 755 files), and every decoded size equals the index. The commonest types in `R01` are `TOANMB` (27 329), `TOTEXP_P`/`TOTEXB_D` (texture pairs), `TOMDLP_P`/`TOMDLB_D` (model pairs), `PAC`, `MXD` and `BIN`; the file formats themselves are not decoded.
- Not done: a UDF reader (the image is read with existing tools such as 7-Zip), USM demuxing.

## PlayStation 3 Chronicles: state (`ps3recomp/`, USA disc)

Front end: `ps3-gen` translates the plain `EBOOT.elf` and the ten game PRX (27 452 functions, 2.3 million instructions); the PPC64/AltiVec translation was compared with Unicorn over about 1.1 million random cases with no mismatch. Run-time: lv2 kernel, cell library HLE, an RSX emulator (OpenGL) and an SPU interpreter with a SPURS kernel and job queues. Observed: the game boots its modules, runs the Edge LZMA and CRIWARE jobs on the SPU interpreter, draws the CRIWARE logo and the Chronicles title screen, and with scripted input starts Symphonia and plays the opening movie.

Verified with scripted input (accelerated clock, no pokes): New Game, the Iselia school and village, two battles won, a save at the Memory Circle (`cellSaveData`, directory `NPEB01389_000`), quit, relaunch and Continue back on the circle; the field outside the village shows battles against a wolf and a bird.

Not done or not verified: speed (30 frames per second in the school scene, other scenes not measured), black triangular holes in some 3D views and on the title background, the save file contents against a console, the other regions, a real controller. Windows: the two routes that start from a save (load, battle, save, reload) were run on the Windows machine, headless, and the save it wrote loads on Linux (`ps3recomp/docs/WINDOWS.md`); not checked there: the Memory Circle save, a long session, the audio device, the SDL window on a logged-in desktop.

## Nintendo Switch Remastered: state (`nxrecomp/`, USA base title)

Front end: `nx-gen` translates `rtld`, `main` and `sdk` (66 000 functions); the A64 translation was compared with Unicorn over 41 000 cases and the decoder with Capstone over all 2.8 million instruction words, no mismatch. Run-time: Horizon kernel (SVC, threads, IPC) and about twenty services, with NVN implemented by the run-time on OpenGL and the game's Maxwell shaders translated to GLSL (all 408 compile). Observed: the opening movie, title screen, EULA, main menu, New Game and the Iselia classroom with scripted input.

Verified with scripted input (accelerated clock, no pokes): New Game, the Iselia school and village, two battles (a zombie and a ghost, with experience and gald screen), a save at the Memory Circle (slot 1 shown with party levels and play time), quit, relaunch, Load Game, and resume at the circle. Save files land in the `--save` directory (`TOSSaveData0.dat`, 10 240 bytes).

Not done or not verified: the EULA button labels are garbled, a black speck near a character's hair, speed (about 28 game frames per second in the classroom; battle and field not measured), Asia and Japan releases, a real controller. Windows (i7-6700K, GTX 980): the same routes run headless at the game's 30 frames per second in real time (movie, classroom, battle); above 1.5x the Windows machine is CPU-bound. A leak of the NVN object registry (every `nvnBuffer` kept, about 0.4 MB per frame on both systems) was found and fixed, and the VP9 movies decode on NVDEC (`nxrecomp/docs/WINDOWS.md`).

## Wii, Dawn of the New World: state (`tosdnw-recomp/`, USA, Europe, Japan rev 0 and 1)

The executable is recompiled to C++ (8 468 functions) and links against `gcrecomp` (branch `wii-mem2`: MEM2, IPC, an IOS). It boots through OS, IOS, disc and heap initialisation, draws the first screen, and every release (USA, Europe, Japan rev 0 and 1) reaches the title screen. The Wii AX microcode is emulated (tones checked in a WAV dump, not by ear) and the host pad drives the Wii Remote reads. On Windows the first fight and the second one (Marta) were driven by script on the four releases; the first fight on Linux and Windows is in `tosdnw-recomp/docs/platforms.md`. Not verified: listening, a gamepad, the world map, saves, anything past the first chapter's fights.
