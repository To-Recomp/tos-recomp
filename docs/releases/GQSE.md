# Tales of Symphonia, USA release (GQSE)

Issue [#49](https://github.com/To-Recomp/tos-recomp/issues/49). What differs from the French release (GQSF) and how the
symbol files of this release were made. Phase A: static work and an experiment on a hand-made harness; the
`tos-prepare` path (game id from the disc, per-release symbols, REL list) comes with #47/#48.

## The discs

Redump ids 1279 / 1280, serials `DL-DOL-GQSE-0-USA` / `-1-USA`, read as RVZ. `sys/boot.bin` starts `GQSE` `AF` (the same
maker code as the French disc), disc number 0 / 1, version 0.

- Both discs hold the same `main.dol` and the same 14 `.rel` files (byte for byte), as the French ones do.
- Disc 1 alone has 17 files (`EV/sce_001_009.afs` ... `sce_071_083.afs`, the movies `as1 s01 s03 s07 s08`,
  `ndog01..03.bin` and `u_f_fontb0.SFV`), disc 2 alone has 9 (`EV/sce_084_090.afs` ... `sce_121_132.afs`, the movies
  `as2 as3 s09 s10`). `MOV/op.h4m` and `opening.bnr` differ between the discs. The merged tree of `tos-prepare`
  (disc 1 whole plus the disc 2 files) is the same shape as the French one.
- The USA disc also carries the `US_*`, `m_*` and `r_*` variants of the REL modules and of a few text files
  (`US_end.txt`, `USTOP2RMS.str` ...); the game's font file is `u_f_fontb0.dat` (French: `pal_fontb0.dat`).

## main.dol against the French one

| | GQSF | GQSE |
| --- | --- | --- |
| size | 2,895,744 | 2,846,240 |
| entry | `0x80003154` | `0x80003154` |
| `.text` sections | `0x80003100` (0x25C0), `0x800056C0` (0x175E20) | `0x80003100` (0x25C0), `0x800056C0` (0x174A40) |
| BSS | `0x802C25E0` + 0xA867C | `0x802B64E0` + 0xA7F1C |
| SDK builds | OS Apr 17 2003, DVD Apr 22 2003, GX Apr 21 2003, PAD Apr 17 2003 | **OS Jul 23 2003, DVD Jul 23 2003, GX Jul 23 2003, PAD Aug 6 2003** |
| other SDK modules | VI, AI, AR, ARQ, CARD, DSP, EXI, SI: Apr 17 2003 | the same |

So the USA game links a later SDK (July/August 2003) than the French one for OS, DVD, GX and PAD: the SDK region moves
by 0x2300 to 0x2400 bytes, most bodies are equal after masking the addresses, a few are changed (PAD: prologues of
`PADRead` are `stwu -0x40` / `stmw r22` instead of `-0x50` / `r20`). All the game code of the DOL has the same
`__start` and the same layout of the small-data areas, only moved.

## Symbols: `symbols/GQSE.*`

Made with a first version of the porting tool built on `tools/sdk-identify` (commit 1634f68 of PR #61; the repository keeps one tool today, `scripts/port-symbols.py`, see `docs/DEVELOPING.md`): the French `GQSF.csv` and `GQSF.matches.tsv` become a reference
for `tools/sdk-identify` (the French function bodies, with the names that were verified on the running French game),
which is run against the USA `main.dol`. Names that sdk-identify leaves out of its CSV (one-instruction leaves such as
`OSGetArenaHi`, only one reference) are kept when the match is an in-order alignment with a verified start, and
unique exact-word hits place the rest.

- `GQSE.csv`: all 624 names of `GQSF.csv` (the exclusions of `docs/sdk-names.md` stay out) at their USA addresses,
  1,431 functions matched (1,095 exact, 277 aligned, 24 fuzzy, 10 by SDK version string). `GQSE.matches.tsv` has the
  method and the score of every name.
- `GQSE.manual.csv`: the names the French file needed (`OSReport`, `OSPanic`, `DVDClose`, `PADInit`, `PADRead`,
  `DVDChangeDiskAsync`, `OSEnableScheduler`, `__VIRetraceHandler`, the interrupt and AR leaves ...) at the USA addresses,
  each with the evidence at the USA address (same words as the French function, caller shapes, the panic string of
  `DVDChangeDiskAsync`). Thirteen of them were not placed by sdk-identify (nine leaves with no caller, three functions
  of the PAD module whose build changed, `DecrementerExceptionHandler` whose layout guess was wrong) and were found by
  hand: the evidence says how.
- `GQSE.extra_funcs.txt`: the entries reached through pointers. Five of the 19 French ones were found by body
  (the others are too short to be placed by content); the recompiler's own pointer discovery
  (`--discover-pointers safe`, on by default) finds the rest, see "Experiment".
- `GQSE.rels.txt`: the modules the game loads. The DOL's string table (`R_MultiModule.c`, `0x801DCAFC`) names exactly
  `/US_r_top2btl.rel` and `/US_r_top2field.rel`, the French one `/FR_m_top2btl.rel` and `/FR_m_top2field.rel`: the other
  twelve `.rel` files on the disc are never opened by this DOL, so `tos-prepare` compiles 2 modules, not 14 (#48).

`GQSE.matches.tsv` is the evidence of that run; the one tool of the repository aligns the masked instruction words instead and does not write it.

## Experiment (what runs)

A local harness only (the files stay out of git): the repository's `src/main.cpp` with the game id constant set to
`GQSE` (the maker code `AF` is the same), gcrecomp `9e90928`, the recompiler run on the USA `main.dol` with
`GQSE.csv`, `GQSE.extra_funcs.txt` and the two `GQSE.rels.txt` modules (40 generated files, 95 MB, against 98 MB for the
French build), the discs extracted to the harness's files folder (disc 1, plus the disc 2 files for the disc 2 save).
Driven with gcrecomp's `tools/run-scripted.sh` and the scripts of `tests/input-scripts/`.

| Check | Result |
| --- | --- |
| `tools/input-scripts/tos-new-game.txt` (blank card, intro movie, title, New Game) | Reaches the classroom scene in English ("Lloyd: Gahh!") at frame 8428; the corridor map (`map/isa_t02`) loads at frame 2757 (French: 2776); 8,839 frames presented in 150 s; 0 unresolved calls, 0 unknown GP commands, no panic |
| `gqse-load-battle.txt`, MaxDrive "start at the world map outside of Dirk's house" (`maxdrive-9012`, imported with `card_gci`, game code GQSE as it is) | The load menu lists the save (Lloyd Lv 112, 401:48), it loads, a battle starts on the world map at frame 3311, the HUD is drawn, the victory screen (EXP 70, GALD 48) appears at frame 4061; 0 unresolved calls, 0 unknown GP commands |
| `gqse-load-save.txt`, `usb-6826` "beginning of disc 2" (game code GQSE) | Loads; the game opens `change_disc.tpl`, then `map/isc_t02.bin` and `map/isa_i06.bin`, and shows its village scene with a save point (frame 3815); no panic: `DVDChangeDiskAsync` is bound by name at `0x80102238` and the gcrecomp replacement answers |

No `Unresolved call` appeared in any run: the five ported entries and the recompiler's pointer discovery were enough.
No hand-written entry in `GQSE.extra_funcs.txt` was needed beyond them.

Not done in this phase: the real `tos-prepare` path (needs #47/#48 merged: the game id from the disc, `GQSE.*` picked by
`dumps.toml` `id`), a play session by a person, sound and movie quality, the other 46 saves, a new game to the first
story battle (the new-game script stops in the classroom), a second disc change in the other direction, a Windows
build. `dumps.toml` is not changed: `gqse` stays `unsupported` until the path above has been run.

## Reproducing the symbol files

`scripts/port-symbols.py --from-dol GQSF/sys/main.dol --to-dol GQSE/sys/main.dol --from-id GQSF --to-id GQSE --symbols DIR` with the French files of commit 23c11ef places 615 of the 624 names of `GQSE.csv` and 18 of the 32 hand names, all at the committed address; it refuses the functions whose body changed in the later SDK of the USA build (for instance `OSInitAlarm`, 65 % of the words equal, `PADOriginUpdateCallback`, 50 %). The remaining names and the hand names whose evidence is in this file come from the sdk-identify run described above, which is why the committed files are kept as they are.

## Refresh with the French names of #56

`python3 scripts/port-symbols.py --update` (French `main.dol` as source, this release's `main.dol`) added 33 names to `GQSE.csv` and `GQSE.manual.csv`; nothing existing was changed except the two labels that #56 corrected in the French files (`__GetImageTileCount`, `CompleteTransfer`: they pointed inside functions), moved here to the mapped function starts. 13 pointer-reached entries of the French list that GQSE did not have were added to `GQSE.extra_funcs.txt` too (the recompiler's pointer discovery had found them at build time; 11 French entries, mostly PAD functions of the later SDK, do not map and stay as hand-found in this release's own files). The release was then rebuilt from these files and the new-game script run (`scripts/try-symbols.sh`, system compiler): it reached the classroom (`map/isa_t02` at frame 2754-2758, 2599 for GTOJ), no FATAL, no unresolved call.
