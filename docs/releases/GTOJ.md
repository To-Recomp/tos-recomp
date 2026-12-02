# Japanese release (GTOJ): what differs from the French one

Issue: To-Recomp/tos-recomp#50 (phase A: symbols, REL list, a first run; `main.cpp`, `prepare/` and the status in `dumps.toml` are not part of it). Measured on the Redump-verified discs (`DL-DOL-GTOJ-0-JPN`, `DL-DOL-GTOJ-1-JPN`, unpacked from `.7z`; the content hashes of the extracted files equal `dumps.toml`).

## The discs

| | GQSF (French) | GTOJ (Japanese) |
| --- | --- | --- |
| `sys/boot.bin` | `GQSF` `AF`, disc 0/1, version 0 | `GTOJ` `AF`, disc 0/1, version 0 |
| `sys/main.dol` | identical on both discs | identical on both discs |
| size / entry | 2 895 744 bytes, `0x80003154` | 2 801 920 bytes, `0x80003154` |
| `.text` (section 1) | `0x800056C0` + `0x175E20` | `0x800056C0` + `0x173FC0` |
| data sections | `0x8017B4E0` .. `0x80367640` | `0x80179680` .. `0x8034C680` |
| BSS | `0x802C25E0` + `0xA867C` | `0x802ABE80` + `0xA36FC` |
| SDK builds in `main.dol` | OS, VI, PAD, AI, AR, ARQ, CARD, DSP, EXI, SI: Apr 17 2003; DVD: Apr 22 2003; GX: Apr 21 2003 | the same strings, dates included |
| `.rel` files on the disc | `FR_m_Top2Btl.rel`, `FR_m_Top2field.rel` | eight, with the same pair under four prefixes: `Top2*`, `Top2*D`, `m_Top2*`, `r_Top2*` |
| `.rel` the DOL names | `FR_m_top2btl.rel`, `FR_m_top2field.rel` | `r_top2btl.rel`, `r_top2field.rel` (lower case in the DOL, in the format `/r_top2btl.rel` next to the message `relmodule is none` and `R_MultiModule.c`; the disc stores `r_Top2Btl.rel`, `r_Top2field.rel`; no other `.rel` name is in the DOL) |
| font files | `pal_fontb0.dat` ... | `fontb0.dat`, `fontb1.dat`, `dep_fontb0.dat` ... (Japanese glyph sets) |

The Japanese code is the French code rebuilt with the same SDK and almost the same game source: with the French symbol files as the reference, **all 642** entries (SDK names, the hand names and the 19 pointer entries) have their counterpart in the Japanese `main.dol`, 579 by their first 12 instructions alone and 63 by the same instructions found several times and chosen by the offset of their neighbours. The first 32 instructions (branch targets and immediates masked) of every one of them are equal. Independent checks of the hand names at the ported addresses: `OSReport` builds a `va_list` and calls `vprintf`; `OSPanic` is called with (file, line, message) by every caller; `DVDChangeDiskAsync` panics with line 2868 (`li r4,0xb34`) and has one caller, the disc-change code.

## Symbol files

`symbols/GTOJ.csv`, `GTOJ.manual.csv`, `GTOJ.extra_funcs.txt`, `GTOJ.rels.txt` (contract of #47) and `GTOJ.matches.tsv` (the rule that found each entry) were made with a first version of the porting tool (prefix match, neighbour offsets, commit 9aad7ca of PR #65; the repository keeps one tool today, `scripts/port-symbols.py`, see `docs/DEVELOPING.md`):

```
port-symbols.py (that version) --ref-dol extracted/disc1/sys/main.dol --target-dol GTOJ/main.dol \
    --ref-csv symbols/GQSF.csv --ref-manual symbols/GQSF.manual.csv --ref-extra symbols/GQSF.extra_funcs.txt \
    --out-prefix symbols/GTOJ --report
```

It matches every reference address by the masked instruction prefix (branch targets and immediates removed), resolves repeated prefixes by the offset of the unambiguous neighbours, falls back to the common offset of two anchors, and drops entries that break the link order. `--report` lists what could not be matched and the entries whose first 32 words are less than 80 % alike. The tool replaces `tools/sdk-identify` for a release that has a named sibling (it needs no decompilation project); `sdk-identify` stays the way to name a first release. `tests/test_port_symbols.py` tests it on synthetic DOLs.

`GQSF.csv` has names for the SDK part of the DOL only, so `GTOJ.csv` has the same 624 names, no more: the names of the game's own functions are not known for either release. The `OSInit`, `OSCreateHeap`, `OSSetCurrentHeap`, `DSPInit`, `OSCreateAlarm` exclusions of `docs/sdk-names.md` apply unchanged (same code, same HLE data layout).

The recompiler on the Japanese DOL with these files (no code generated, `--stats`): 4 466 functions against 4 459 for the French DOL with its files, 42 pointer entries promoted by pointer discovery in both.

## Run

Local, out-of-git build: the harness of `main` with the game id changed to `GTOJ` (the harness still hard-codes `GQSF`; making it follow `sys/boot.bin` is #47), code generated from `GTOJ.csv`, `GTOJ.extra_funcs.txt` and the two `.rel` of `GTOJ.rels.txt`, discs 1 and 2 extracted from the unpacked ISOs, `tools/run-scripted.sh` of gcrecomp, a blank card for the new game and a card made with `card_gci` for the saves.

| What | Result |
| --- | --- |
| Boot, opening movie, title | works: the Japanese fonts (`fontb0.dat`, `fontb1.dat`) load, the title and the movie subtitles are drawn |
| Blank card | `CARDMount` -6 (no format), the game's own format dialog, `CARDFormat`, then `TOS_999` is created: the French input script (menu order, `wait-file` markers) runs unchanged |
| New game | to the classroom scene ("Lloyd, wake up", Japanese text box), 13 037 frames in 220 s, no unresolved call, no panic |
| Load a save | both saves of `JPN/saves` (code `GTOJ`, no rewrite) are listed with party and play time and load; the 73:46 save shows the game-clear message, the 84:02 one the world map |
| Field module | `r_Top2field` linked, 254 functions registered, the world map is drawn |
| Disc change | the 84:02 save belongs to disc 2: the game opens `change_disc.tpl` and goes on to the world map with no `OSPanic` (the replaced `DVDChangeDiskAsync` at its Japanese address) |
| Battle module | `r_Top2Btl` linked, 1 490 functions registered; a random battle on the world map runs to the result screen (EXP, grade, `BTLwin.bfp` and the victory song opened) |
| Unresolved calls | none in any run: the 19 pointer entries ported from GQSF are enough for what was played |

Not done: the new game up to the first battle (that is ~20 minutes of input in Iselia; the Japanese saves are of the end of the game, so the battle was reached from a save), the start of disc 2 from the disc itself (the disc-2 save was loaded with the files of disc 1; the merged tree of `tos-prepare` was not used), the other scenes (movies other than the opening, the ending, the minigames), sound.

`tests/input-scripts/gtoj-load-second-save.txt` and `gtoj-battle-from-save.txt` are the two inputs used (the JP card: `card_gci CARD import` of the two `.gci`; the list shows slot 1 = 73:46, slot 2 empty, slot 3 = 84:02). The walk pattern of the battle script found a battle in its second version: the first square never met an enemy in 560 s. The `stick-until-file` marker never appeared in the script log although the battle ran; [INFERENCE] the pattern did not match the path the game opened (`./Btl/...`), so the later `shot` lines did not run and the run ended at its time limit, which is why the battle pictures are the periodic ones.

## Video, card, saves

- **Video**: `os_tv_format_for_region` (gcrecomp) gives NTSC for the region letter `J`, as it does for `E`; the picture is 640x480 as in the French run. No 60 Hz timing difference was measured.
- **Card encoding**: the card layer of gcrecomp formats with `FormatParams.encoding = 0` (ANSI) and its `CARDMount` does not compare the card's encoding with the one the console would use (`kEncoding`, -13, is never returned); a Japanese console formats with Shift-JIS (1). Observed: the game formats, saves to and loads from a card of encoding 0 without a complaint (the save names are ASCII: `TOS_nnn`; the DOL's own Japanese strings are Shift-JIS). `CARDGetEncoding` was not seen in the call counts. [INFERENCE] the game never checks the encoding, so formatting with 0 is harmless for this release; `do_format` could take the encoding from the game's region if it ever matters.
- **Saves**: `JPN/saves` has two `.gci` files, both with game code `GTOJ`.

## Reproducing the symbol files

`scripts/port-symbols.py --from-dol GQSF/sys/main.dol --to-dol GTOJ/sys/main.dol --from-id GQSF --to-id GTOJ --symbols DIR` with the French files of commit 23c11ef (before the SDK names of #56) writes the same 624 names and 20 hand names, entry for entry, as the committed `GTOJ.csv` and `GTOJ.manual.csv`. Of the 19 extra function entries it places 17: it refuses the two the committed file has at `0x8007F708` (the words are equal but a `bl` target disagrees with the alignment) and `0x80080320` (32 % of the words equal). These two are still found by the recompiler's pointer discovery. With today's French files the tool also carries the 37 names added by #56, which the committed `GTOJ` files do not have yet.

## Refresh with the French names of #56

`python3 scripts/port-symbols.py --update` (French `main.dol` as source, this release's `main.dol`) added 35 names to `GTOJ.csv` and `GTOJ.manual.csv`; nothing existing was changed except the two labels that #56 corrected in the French files (`__GetImageTileCount`, `CompleteTransfer`: they pointed inside functions), moved here to the mapped function starts. Two extra entries (`0x8007F708`, `0x80080320`) are refused by the tool, as before; the committed ones are unchanged. The release was then rebuilt from these files and the new-game script run (`scripts/try-symbols.sh`, system compiler): it reached the classroom (`map/isa_t02` at frame 2754-2758, 2599 for GTOJ), no FATAL, no unresolved call.
