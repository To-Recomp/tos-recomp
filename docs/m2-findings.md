# M2 findings: recompiling main.dol with gcrecomp

Reference: PAL French disc 1 (`GQSF`), `sys/main.dol` extracted with `torecomp-disc`. `main.dol` is identical on disc 2.

## What works (verified on Linux, GCC 16)

- `gcrecomp_recompiler` builds on Linux and parses the DOL: 8 sections, entry `0x80003154`, 1.5 MB of code, BSS `0x802C25E0-0x8036AC5C`.
- Control-flow analysis finds 4 346 functions, 122 472 basic blocks, 830 191 instructions, in 0.16 s. No symbol map was supplied.
- Code generation writes 22 C++ files (about 66 MB) in 0.3 s.
- All 22 generated files compile at `-O0` in 11 s on 16 cores, once `recomp_common.h` includes `<cmath>` (fixed in the gcrecomp fork).
- The runtime libraries (`gcrecomp_runtime`, `_gx`, `_audio`, `_input`) compile on Linux. `gcrecomp_gx` has a Direct3D 11 backend only; graphics on Linux come from the new `gcrecomp_gp` (below).

## What does not exist yet

1. **Audio** (AI, DSP, AX).
2. **Guest threads.** The runtime does not run them: `OSCreateThread` only fills the structure and the scheduler calls (`OSSuspendThread`, `OSDisableScheduler`, ...) are no-ops, because the SDK's scheduler spins when nothing is runnable. A game whose logic needs its other threads (the CRI ADX audio library does) will not get past that point.
3. **A memory card.** `CARDProbeEx` reports no card. The card functions that remain are stubs that report success without storing anything. Saves in the console's own format (a memory card image) are not implemented.
4. **Unnamed hardware-touching SDK code**: done for the functions the game enters (#41, `docs/sdk-names.md`); four SDK names stay unnamed on purpose because their HLE cannot replace the recompiled code.
5. **GP features**: everything the French game uses is implemented (lighting, palette textures with 14-bit indices, EFB-to-texture copies, fog, mipmaps, indirect texturing). Not implemented, and not used by the game as far as measured ("GP features the game uses" below): fog range adjustment, indirect bump alpha, the S / T-type indirect matrices. The renderer is OpenGL 3.3 through SDL3 and has only been run on Linux (Mesa, AMD).

## First boot (`src/main.cpp`, `tos_boot`)

`tos_boot` loads `main.dol` into emulated RAM, registers the recompiled functions and calls `__start` (`0x80003154`). The recompiler now emits, in every function that has a symbol-map name, a check for a native replacement (`lookup_os_func`) before the recompiled body, so direct calls reach the HLE.

Observed on the real disc 1, in order: `__OSInitSystemCall`, `CARDInit`, `VIInit`, three `OSCreateHeap` calls with the game's own sizes (2.5 MB, 6 MB, 5 MB), `ARInit`, `ARQInit`, `VIConfigure`, GX initialization, `VISetBlack`, `VISetNextFrameBuffer`, `VIFlush`, then the first disc access: `DVDOpen("pal_fontb0.dat")`, a real file of the extracted disc.

Each stall was a function waiting for hardware that does not exist, and each fix was one HLE or one recompiler fix:

| Stall | Cause | Fix |
| --- | --- | --- |
| `__ARChecksize` | probes ARAM size through DMA registers | `ar_funcs.cpp`: ARAM as a host buffer, immediate DMA and ARQ |
| `OSReport` (EXI UART) | unnamed variadic function writing to the EXI UART | named by hand in `symbols/GQSF.manual.csv`, bound to the existing HLE |
| SIGFPE in a GX function | `divw` by zero traps on x86 | recompiler emits the Gekko result (`-1` or `0`) |
| DVD status loop | driver state machine driven by DI interrupts | `dvd_funcs.cpp`: idle drive, disc present, immediate async reads |
| spin in `DVDCancel` | `DVDClose` was unnamed, so the raw driver ran | named by hand |
| `GXDrawDone` | waits for the GP "draw done" interrupt | replaced in `gx_funcs.cpp`; see the next section |

## Graphics: the GP module (`gcrecomp/src/gp`)

The SDK's GX functions only encode commands into the write-gather pipe at `0xCC008000`. Instead of replacing each GX function, the recompiled SDK code runs unchanged and `gcrecomp_gp` consumes the stream it writes: it parses CP/XF/BP loads and draw commands, keeps the register state, decodes vertices (all component formats, indexed arrays, display-list calls), transforms them with the XF matrices, and draws through an OpenGL fragment shader that implements up to 16 TEV stages from uniforms. A copy to the external frame buffer presents a frame. Only `GXDrawDone` is replaced (it must not wait for an interrupt).

Four bugs stood between the first draw and the first correct picture; none was visible from the GP side:

| Symptom | Cause | Fix |
| --- | --- | --- |
| garbage BP state, NaN projection | the game records display lists by pointing the CPU FIFO away from the GP FIFO (PI vs CP registers); the data was executed instead of stored | `wgp_write` stores into memory at the PI write pointer when the FIFOs differ |
| projection built from zeros | `load_dol` cleared BSS after copying sections, but the BSS range spans the small-data sections (`.sdata2` constants) | clear first, then copy |
| viewport width 0 | `fsubs` rounded its operands to single before subtracting; the int-to-float trick (`2^52 + n - 2^52`) gave 0 | single-precision ops compute in double, then round |
| second element of `psq_st` lost | paired stores advanced the address, but the write-gather pipe is a single address | `psq_next_addr` |

Result: with `TOS_SCREENSHOT_DIR` set, `tos_boot` saves presented frames; `TOS_SCRIPT="150:U,175:A"` scripts controller input (a frame number and a button, held five frames). About 58 frames per second are presented, with no unknown command in the stream.

What the game shows, in order, on black: an animated bar (a loading indicator), then its own dialog **"Aucune carte mémoire détectée. Tales of Symphonia nécessite 1 fichier et 3 blocs pour être sauvegardé. Continuer sans sauvegarder / Réessayer"**, with the font drawn from palette textures. Pressing a button through the PAD replacement moves the game to the next screen ("Insérez carte mémoire." with a "Retour" prompt), so input works end to end. After Up then A the game stops presenting frames (178 in total): backtraces show it in functions at `0x8016xxxx`-`0x8017xxxx`, polling `DVDGetDriveStatus` tens of millions of times and printing through an `OSReport`-like function. The `ADXGCSDK` string in the DOL makes the CRI ADX audio library the likely owner of that code (inference, not checked). The Namco logo has not been reached.

The dialog was never drawn twice: that was a bug of the harness's screenshot code (`write_screenshot` read the EFB with the window's pitch). Fixed in gcrecomp (#7). Earlier positions measured from those screenshots were wrong.

### The stall after the dialog: three causes in a row (found with gdb and the game's own error messages)

| Observation | Cause | Fix |
| --- | --- | --- |
| `E0041303: illigal parameter 'ptid' (ADXF_GetPtStat)` printed in a loop; `GCSYS.c` assertions | the game's heap allocator returned NULL for every allocation (`ADXT_Create: parameter error`, work area NULL). gcrecomp's HLE `OSCreateHeap` builds its own heap layout, but `OSAllocFromHeap` is the recompiled SDK function, which reads the SDK's heap array | `OSCreateHeap` is no longer bound (commented in `GQSF.csv`); the SDK code creates the heaps |
| the heap list was walked into code bytes (`Bad address 0x40820010`), `OSAllocFromHeap` looped | the harness set the arena low bound to `0x80400000`; the game hard-codes a heap at `0x804E4000` and its own arena allocations reached `0x8054F000`, overlapping it | `config.arena_lo = 0`: as on a console, `OSInit` derives it from the end of the DOL |
| `[Poll] Read16 0xCC005000 = 0x80F3` forever (`func_8015BA88`, the SDK's DSP boot task) | no DSP: the boot task sends mails to the DSP and waits for it to take them; the game then needs the DSP to answer | open: gcrecomp needs a DSP device (mailboxes, control register, interrupts). The game ships its own microcode (0x19E0 bytes at `0x802B7B40`), so a complete answer needs a DSP interpreter |

After the first two fixes the game loads all the character data (`regal*.bin`, `kratos*.bin`, ... `BTL/btlusual.dat`, `field_sil.so`) and the sound files, then reaches the DSP boot task. No frame is presented after the dialog yet.

Further bugs found on the way: a missing function entry for every address reached only through a function pointer (`symbols/GQSF.extra_funcs.txt`, found by running the game and adding each "unresolved call"), and `PADInit`/`PADRead` being unnamed (named by hand).

### After the DSP: the ADX threads (fixed in gcrecomp)

With a DSP device (mailboxes, ROM handshake, interrupt) and an AX command-list HLE, the game reached `BTL/BTLvoice.afs` and looped waiting for its partition to load. The cause was the scheduler: the CRI ADX library does its DVD reads from its own guest threads (one wakes up each retrace, then wakes the file-system thread), and they never ran because (1) `OSEnableScheduler` (`0x800FE2B0`) was unnamed while `OSDisableScheduler` was replaced, so the scheduler stayed disabled, and (2) a sleeping thread only ran at a switch point, which the main thread, spinning on `DVDGetDriveStatus`, never reached. `sched::poll()` now stands in for the decrementer and retrace interrupts.

Result at that stage (screenshots compared with Dolphin on the same disc): after "Continuer sans sauvegarder" the game showed **LICENSED BY NINTENDO**, **namco Produced by NAMCO**, **NAMCO TALES STUDIO LTD.**, then started the intro movie, which was garbled (fixed below). About 1 800 frames in 45 s, 0 unknown GP commands.

### The intro movie and the title screen (fixed in gcrecomp)

Four more root causes, none visible from where the symptom was:

| Symptom | Cause | Fix |
| --- | --- | --- |
| intro movie never opened; `strtod`/`sprintf("%f")` looped | `DVDFastOpen` ran recompiled SDK code with no FST; the recompiler dropped the record bit (cr0 update) of `adde.`, `subfe.`, `slw.`, `rlwimi.` ..., so the Metrowerks 64-bit divide was wrong | `DVDFastOpen` HLE; record bit emitted (#29) |
| every SDK matrix wrong (stretched bands on the title scene) | the recompiler kept ps0 in a separate array from the scalar `f[i]`: `fmadds` wrote one, `psq_l` the other; `ps_*` aliasing; `psq` saturation; `fctiw` | one register file, `ps_*`/`psq_*` fixed (#30), `stfiwx` (#31) |
| title scene black | the GX cull mode mapped to the wrong GL face (GX screen y is down) | faces swapped (#33) |
| VI and alarms | `sched::poll()` heuristics | real 59.94 Hz VI retrace interrupt (#27) |

Result (screenshots on Linux, compared with Dolphin): after the card dialog, **LICENSED BY NINTENDO**, namco logo, **NAMCO TALES STUDIO LTD.**, the intro movie (HVQM4, played by the game's own code), then the **title screen** with the logo and the menu "Nouvelle partie / Charger partie / Configurer"; the demo movie restarts after idle. The music is audible. (An earlier version of this line said the title BGM had a silent right channel, unexplained: it was the sound mode and the AX mixer-control meaning, fixed in gcrecomp #37; the title, field, battle and movie audio were measured stereo afterwards, see "Right channel check" below.) M2 (Namco logo and title screen) is met.

### From the title to the first battles

Played by hand (`scripts/play.sh`) by the owner and replayed by script (`gcrecomp/tools/run-scripted.sh`), checked on screenshots:

| Symptom | Cause | Fix |
| --- | --- | --- |
| right audio channel silent, movie mono | `OSGetSoundMode` read mono (SRAM all zero because `OSInit` is HLE); the AX HLE used the later microcode's mixer-control meaning, but the game uploads the first GameCube AX (crc `4E8A8B21`) | stereo default, AX conversion selected by the microcode crc (#37) |
| permanent black field scene after "Nouvelle partie" | `DVDReadAsyncPrio` ran its callback inside the call; the loader sets "loading" after it returns and overwrote "loaded" | callbacks deferred (#38) |
| hang after the first save, hang at battle start | tiny completion callbacks reached through pointers (`0x8000AC08`, `0x8000AC14`, `0x80080320`, ...) not discovered statically | listed by hand, then pointer discovery in the recompiler (#45) |
| first battle: unresolved call into the heap | the battle code is not in `main.dol`: `FR_m_Top2Btl.rel` (and `FR_m_Top2field.rel`) are relocatable modules loaded and linked at run time | REL modules recompiled as position-independent code with a run-time registry (#46) |
| 15-37 fps in battle | two 512x512 C4 textures decoded 5-6 times per frame (palette conversion per texel) | palette-table decoder (#48); battles hold 59.6 fps |
| `VIConfigure(): Tried to change mode ... forbidden` | `OSTVFormat` was never written, so `VIInit` took the VI for a cold start | the console video standard and a configured VI at boot (#49) |

Result: the first two battles, the Iselia field, the menu and the save screen work (the card image validated by `tools/card-check.py`: two saves). The owner played them with no display problem and found the speed right. Not done: disc 2, the other REL-using scenes (only the Iselia battle module was exercised), the D3D11 backend, the VI clock for PAL (50 Hz mode, 59.94 Hz clock).

**Right channel check** (French release built from `v0.1.0-rc.8`, scripted runs with `GCRECOMP_DUMP_AUDIO`, `gcrecomp/tools/wav-channels.py`, windows placed with `script-clock.log`; issue #39). Every track measured is stereo (L and R RMS of the same order, L-R RMS far from zero, under 1% of samples with L == R):

| Scene | File the game opened | Window (s) | L rms | R rms | L-R rms | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| intro movie | `mov/op.h4m` | 20-58 | 5424 | 6011 | 7571 | stereo |
| title BGM | `s/bgm_etc000.song` | 62-108 | 3781 | 4409 | 1597 | stereo |
| Iselia village BGM | `s/bgm_t001.song` | 36-98 | 2439 | 2553 | 1975 | stereo |
| field (world map) BGM | `s/bgm_f000.song` | 36-46 | 3388 | 3382 | 1292 | stereo |
| dungeon (temple) BGM | `s/bgm_d000.song` | 48-54 | 2333 | 2276 | 614 | stereo |
| event BGM | `s/bgm_e001.song` | 56-80 | 2992 | 3129 | 2118 | stereo |
| battle BGM | `s/bgm_b000.song` | 82-99 | 10640 | 9722 | 4454 | stereo |
| boss battle BGM | `s/bgm_b006.song` | 105-187 | 8720 | 7535 | 4926 | stereo |
| victory fanfare | `s/bgm_b010.song` | 193-205 | 3579 | 3607 | 1207 | stereo |

Not covered: disc 2 areas (no save of the French release past the temple), the other releases.

## GP features the game uses (issue #40)

The two features the renderer lacked when #40 was opened were indirect texturing and fog range adjustment. What the game does with them, from its code and from runs (French release, `gcrecomp` `tools/feature-survey.sh`, the diagnostic bundle `summary.txt` of `docs/DEBUGGING.md`):

| Feature | Game code (`main.dol`, and the REL modules) | Runs | State |
| --- | --- | --- | --- |
| Indirect texturing | `GXSetTevIndWarp` + `GXSetIndTexMtx` + `GXSetIndTexOrder` + `GXSetNumIndStages` are called from two places only (`0x8000BA48-0x8000BAA4`, `0x8003F454-0x8003F494`), with identical arguments: one indirect stage, TEV stage 0, ITF_8, bias on S, T and U (`IND_CMD` `0x270`), matrix 0 = `[0.5 0 0; 0 0.5 0]` with scale exponent 1 (an identity: offset = the biased bytes), no wrap, no bump alpha. No REL module calls any of the `GXSet*Ind*` functions. | The effect is a ring that expands from the character when a save loads (a 64x64 IA8 noise texture displaces a copy of the screen drawn in a quad that grows over about 30 frames). It showed in 27 of the 48 saves of the USA series loaded with the French game: the saves made in towns, dungeons, ranches and at the Tower of Salvation; in none of the saves made on the world map, nor in four others (the start of the game, the completed game, the debug room, outside Flanoir). No bundle taken during the walks that followed the loads (8 per run) listed it. | **implemented** (full matrices, formats, bias, wrap, previous-stage add, coordinate scales); bump alpha and the S / T-type matrices are not, and no draw used them |
| Fog range adjustment (`GXSetFogRangeAdj`) | Seven call sites (six in `main.dol`: `0x80026428`, `0x80026594`, `0x80026D98`, `0x80029770`, `0x8009F4F0`, `0x80113210` in `GXInit`; one in `FR_m_Top2Btl.rel`), every one with `r3 = 0` (disabled). | No draw enabled it (`fog range adjust` never listed in any bundle; the renderer's own once-per-run line `fog range adjustment enabled` never printed in the 11 runs made after it was added). | **not implemented, unused**: the game never turns it on |

Coverage of the survey: the saves of the USA series (48; `gameshark-*`, `maxdrive-*` 001-030, `usb-*`; their game code changed to `GQSF` with `card_gci --game-code`, a test aid), each loaded and walked for about 40 seconds. A run does not cover the whole game: the static call sites above are what makes "never used" a statement about all of it. Indirect texturing was compared with Dolphin (headless Software renderer, same save, same frames after the load): the ring changes the picture by about 3 % over a region of a few hundred pixels, far below the difference between the two renderers (RMSE about 30 on the same region), so the comparison does not confirm the displacement scale; the unit (offset = matrix x biased bytes x 2^exponent, in texels of the stage's texture) follows from the identity setup the game uses, and the arithmetic is pinned by `gp_decode_test` and by golden pixels in `gp_render_check`.

## SDK identification (decided: identify by signature)

`main.dol` carries the *Dolphin SDK* of April 2003 (OS `Apr 17 2003`, GX `Apr 21 2003`, DVD `Apr 22 2003`). Reference games whose decompilation projects published symbol maps (CC0) use other builds: Wind Waker PAL `GZLP01` (Sep 2002) and Twilight Princess PAL `GZ2P01` (Apr and Nov 2004). Symphonia sits between them.

`tools/sdk-identify/identify.py` builds masked signatures (addresses and immediates removed) of each reference SDK function, matches them against the 4 346 functions of `main.dol`, keeps the matches that are consistent with the SDK's source-file link order, and pairs the functions in between when counts agree.

Result (`symbols/GQSF.csv`, details in `symbols/GQSF.matches.tsv`):

- 499 functions named out of about 800 reference SDK functions: 163 exact, 274 fuzzy, 62 by layout.
- 436 entries in the CSV: those whose first instructions equal the reference's (start verified), or that both references name identically.
- Covered: OS (threads, alarms, heap, context), DVD, VI, PAD, AI, AR, CARD, GX (init, FIFO, textures, TEV, transform), MTX.
- Not found: EXI, SI, DSP, most of OSMutex/OSMessage, `OSReport`, `DVDRead`. Their code changed between builds or is too short to match.

How far to trust it:

- The two references, independent, name the same address identically for 354 of the 357 addresses both name (99.2%).
- `OSInit` at `0x800F6F00` is named by Wind Waker only (fuzzy, 0.84). It is also the function that loads the `Dolphin SDK - OS` version string, which is independent evidence. It is not in the CSV because its start is not verified.
- Fuzzy matching can name an address that lies inside the real function. The start check and the agreement rule exist for that reason. Names that are in `.matches.tsv` but not in the CSV have not been confirmed this way and must not be bound to the runtime yet.
- Nothing here has been run. A wrong name bound to the HLE would replace the wrong function.

## Next

1. Bind the GX functions to guest calls (`GXDrawDone` first), with a Linux backend behind them (Vulkan or OpenGL through SDL3).
2. Continue the stall-and-fix loop: PAD, then the audio path (AI, DSP, AX), then the remaining DVD and CARD functions.
3. Name the SDK functions that no signature matched, from their behavior, each with its evidence in `symbols/GQSF.manual.csv`.

### Disc 2, first look

A save made at the start of disc 2 (a USA save, whose game code `GQSE` was changed to `GQSF` with `gcrecomp/tools/card_gci` so that the French game sees it) loads on the merged `game/` tree: the load screen lists the party (level 53, 24:35 of play), and the game opens `map/isa_i06.bin` and draws the Iselia save point. The save is accepted by the game although it is from another region, which is a test aid only.

The first run stopped on `OSPanic dvd.c:2868` ("DVDChangeDiskAsync(): You can't specify NULL to company name"): loading a disc 2 save makes the game ask for the other disc. `DVDChangeDiskAsync` (0x80104568) was unnamed, so the recompiled driver ran: its waiting queue is never initialised (`DVDInit` is replaced), so the push stored through a null pointer into the first bytes of RAM and zeroed the company code of the disc ID the game had just copied. It is now named and replaced (`dvd_funcs.cpp`): the requested disc ID becomes the current one, the command ends, the callback runs. The rest of disc 2 is still untested.

