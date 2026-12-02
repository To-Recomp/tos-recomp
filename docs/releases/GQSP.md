# The UK release (GQSP): what differs from the French one

Phase A of #53: the release's symbol files, found by comparing its `main.dol` with the French one, and the first run
with them. Not wired into `tos-prepare` (that is #47/#48), and `dumps.toml` still says `unsupported`: the checks of the
"done" list are listed below with what was observed.

## The discs

| | French (GQSF) | UK (GQSP) |
| --- | --- | --- |
| `sys/boot.bin` | `GQSFAF`, disc 0/1, version 0 | `GQSPAF`, disc 0/1, version 0 |
| `bi2.bin` region word | 2 (PAL) | 2 (PAL) |
| `sys/main.dol` | 2 895 744 bytes | 2 846 432 bytes (identical on both discs) |
| `.rel` modules on the disc | `FR_m_Top2Btl.rel`, `FR_m_Top2field.rel` | `UK_m_Top2Btl.rel`, `UK_m_Top2field.rel` |
| other files | same names | same names |

The DOL names the same two modules (`/UK_m_Top2btl.rel`, `/UK_m_Top2field.rel`), so `symbols/GQSP.rels.txt` has those two.
The French and UK DOLs carry the same SDK build strings (OS `Apr 17 2003`, DVD `Apr 22 2003`, GX `Apr 21 2003`, and
every other module), the same entry point `0x80003154` and the same code size within 32 bytes (`0x175E20` and
`0x175E40`): the UK program is the French one with the text in another language and a few changed functions. Only the
data sections differ in size (text and fonts of the other language: `.data` `0x74800` against `0x69A40`; BSS `0xA867C`
against `0xA88BC`, starting at `0x802B6300` instead of `0x802C25E0`).

## Symbols

A first version of the porting tool (commit bde7a83 of PR #63; the repository keeps one tool today, `scripts/port-symbols.py`, `docs/DEVELOPING.md`) placed every function of the French files in the UK DOL by its first
words with the relocated fields masked, never by address. All 624 names of `GQSF.csv` (446 found uniquely, 178 by the
address shift of their neighbours, the short leaf functions with the words around them checked), the 20 hand-named
entries and the 19 pointer-reached function entries were placed; the shift is not constant:

| French address | UK address minus French |
| --- | --- |
| up to about `0x8000AC14` | 0 |
| about `0x8007F66C` | `+0x20` |
| from `PPCMfmsr` `0x800F6B30` | `+0x28` |
| from `0x8015B250` (EXI, SI, DSP) | `+0x20` |

The hand-named functions were re-checked on this DOL with `scripts/dol-disasm.py`: `OSReport` `0x800F94D0` (callers pass
a printf format in r3), `OSPanic` `0x800F9550` (callers pass file, line number `0xBA5`/`0x13C`..., message), and
`DVDChangeDiskAsync` `0x80104590` (the same `NULL` company-name check at its start, its only caller `0x800F0608` is the
one that follows `DVDGetCurrentDiskID`). The small-data offsets of the globals differ (for example the callbacks that
set a flag: `-0x78D0(r13)` in French, `-0x78D0 - ...` elsewhere), which is why a name is never moved by address.

## What was run

Out-of-git harness: the French `src/main.cpp` with the game id changed to `GQSP` (the only change), code generated from
the UK DOL, `GQSP.csv`, `GQSP.extra_funcs.txt` and the two UK modules, discs extracted with `torecomp-disc`.

- New game from a blank card (`gcrecomp/tools/input-scripts/tos-new-game.txt`): the card dialog, the intro movie, the
  title, the opening scene in the classroom in English ("Lloyd: Gahh!"), 8 400 frames in 190 s, 0 `[FuncTable] Unresolved
  call` lines, 0 unknown GP commands. No function entry had to be added to `GQSP.extra_funcs.txt` beyond the ported ones.
- A save of another region on a card with its game code rewritten (`card_gci import ... --game-code GQSP`, the USA
  "beginning of disc 2" save, a test aid): the UK game lists it (level 53, 24:35), loads it, opens `change_disc.tpl`,
  `map/isa_i06.bin` and draws the Iselia save point with its English `Save` prompt; no `OSPanic`. The disc change goes
  through the ported `DVDChangeDiskAsync` replacement (`0x80104590`); the harness used the files of both discs merged into
  one tree, as for the French release.
- Saving: pressing A on the save point wrote the save ("Save successful."); the card image passes
  `gcrecomp/tools/card-check.py` (one file `GQSPAF TOS_000`, 3 blocks, checksums ok).

## Not done (needs a player or a better script)

- The first battle (so `UK_m_Top2Btl.rel` and `UK_m_Top2field.rel` running): three scripted attempts did not reach one.
  The French walk (`tos-battle.txt`: up through the arch, `Sortir`, field, walk until an encounter) starts from a French
  save at the memorial circle; the disc 2 save used here stands at another spot, and the A presses of the walk landed on
  the save point. The modules were recompiled without error (255 functions in the field module) and linked into
  `tos_boot`; whether they run is untested.
- Playing past the Iselia save point on disc 2, a real disc change with a disc 1 -> disc 2 swap in a launched instance,
  the 50 Hz mode (#45), the language-specific text and fonts beyond the screens seen (menus, dialogue box, save dialog:
  all English, no glitch noticed).
- `tos-prepare` / `dumps.toml`: `status` stays `unsupported` until #47/#48 select these files and the battle is checked.

## Reproducing the symbol files

`scripts/port-symbols.py --from-dol GQSF/sys/main.dol --to-dol GQSP/sys/main.dol --from-id GQSF --to-id GQSP --symbols DIR` with the `GQSF.csv`, `GQSF.manual.csv` and `GQSF.extra_funcs.txt` of commit 23c11ef (before the SDK names of #56 were added to the French files) writes `GQSP.csv`, `GQSP.manual.csv` and `GQSP.extra_funcs.txt` equal, entry for entry (names and addresses; the evidence comments differ in wording), to the committed ones: 624 names, 20 hand names, 19 extra entries, nothing left out. With today's French files the tool also carries the 37 names added by #56, which the committed `GQSP` files do not have yet.

## Refresh with the French names of #56

`python3 scripts/port-symbols.py --update` (French `main.dol` as source, this release's `main.dol`) added 35 names to `GQSP.csv` and `GQSP.manual.csv`; nothing existing was changed except the two labels that #56 corrected in the French files (`__GetImageTileCount`, `CompleteTransfer`: they pointed inside functions), moved here to the mapped function starts. The release was then rebuilt from these files and the new-game script run (`scripts/try-symbols.sh`, system compiler): it reached the classroom (`map/isa_t02` at frame 2754-2758, 2599 for GTOJ), no FATAL, no unresolved call.
