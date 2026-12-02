# German release (GQSD): what differs from the French one

Reference: PAL German discs (Redump 5079 / 5080, `DL-DOL-GQSD-0-NOE` / `-1-NOE`) against PAL French `GQSF`. Everything below was measured on the discs' own `sys/main.dol` and `.rel` files; nothing of the game is stored in the repository.

## main.dol

| | French (GQSF) | German (GQSD) |
| --- | --- | --- |
| size | 2 895 744 B | 2 881 408 B |
| entry point | `0x80003154` | `0x80003154` |
| text sections (`.init`, `.text`) | `0x80003100` + `0x25C0`, `0x800056C0` + `0x175E20` | the same addresses and sizes |
| data sections | `.data9` `0x74800`, `.data10` `0xD28C0`, small-data `0x3E0` / `0x35C0` | `0x70E60`, `0xD28C0`, `0x3E0`, `0x3760`: the data moves, so the small-data offsets (`r2`/`r13`) change |
| SDK builds (OS, GX, DVD, AI, AR, ARQ, CARD, DSP, EXI, PAD, SI, VI) | Apr 2003 | the same build strings, to the second |
| `boot.bin` | `GQSF` / `AF`, disc 1 name "TALES OF SYMPHONIA 1" | `GQSD` / `AF`, "TALES OF SYMPHONIA DISC 1"; region word 2 (PAL) like French |
| disc 1 vs disc 2 `main.dol` | identical | identical (same SHA-1) |

The SDK is the same code: all 663 entries of the three French symbol files (`GQSF.csv`, `GQSF.manual.csv`, `GQSF.extra_funcs.txt`) have a German function whose whole body, with branch targets and immediates masked, is equal. Only the game's own code differs, and only in two places:

* the function at `0x80072160` (the game's initialisation, up to about `0x80074CA0`) was compiled differently: a few instructions more at the start, so the code after it is 8 bytes further (the delta wanders by a few words inside the function itself) until `0x8012071C`, where the German code realigns;
* the data/small-data offsets used by every load and store.

So the German addresses are the French ones **plus 8** from about `0x80074CA0` to `0x8012071C` (the whole SDK lies in that range) and the **same** below `0x80072160` and from `0x8012071C` on.

## Symbols

`symbols/GQSD.csv`, `GQSD.manual.csv`, `GQSD.extra_funcs.txt` are not a fresh `tools/sdk-identify` run (the references, Wind Waker and Twilight Princess, are not needed: the French result is the reference). A first version of the porting tool (commit 770d5d6 of PR #58; the repository keeps one tool today, `scripts/port-symbols.py`, `docs/DEVELOPING.md`) moved the French files by code signature:

```
port-symbols.py (that version) --from-dol GQSF/sys/main.dol --to-dol GQSD/sys/main.dol \
    --csv symbols/GQSF.csv --csv symbols/GQSF.manual.csv --extra-funcs symbols/GQSF.extra_funcs.txt \
    --prefix GQSD --out-dir symbols --report report.tsv
```

Result: 663 of 663 addresses matched, every one `exact` (whole masked body equal); the delta is 0 or +8 as above. The evidence in `GQSD.manual.csv` (the `OSReport`, `OSPanic`, `DVDClose`, `PADInit`, `DVDChangeDiskAsync` ... hand names) is the French evidence with the addresses it quotes translated; the German function body being equal to the French one is the evidence that the hand name applies. The names bound to a gcrecomp replacement (`DVDClose`, `PADRead`, `OSPanic`, ...) were exercised by the run below (`[hle]` counts in its summary).

`GQSD.rels.txt`: `DE_m_Top2Btl.rel` and `DE_m_Top2field.rel`, the only two `.rel` files of either disc (the same on both discs, different from the French `FR_` ones: 787 672 and 453 312 bytes against 787 984 and 453 376, same module ids 16 and 17).

## Run (local harness, `scripts/try-symbols.sh` with `GQSD` picked from `boot.bin`)

Tested on disc 1 extracted from the ISO, code generated from the committed symbol files, built with the multi-release harness (`feat-multi-release`):

* new-game script (`tos-new-game.txt`): title screen, new game, the classroom at frame about 6784 (`map/isa_t02`), the scene `ev/sce_001_009.afs` plays; 10 519 presented frames in the 190 s run, `[gp]` shows 0 unknown commands, no `[FuncTable] Unresolved call`, so the French extra-function list is complete for this scenario.
* the German save (`usb-23702`, code `GQSD`, a cleared game) imported with `tools/card_gci` and loaded from the title menu with `tos-load-save.txt`: the German load screen ("Laden", "Steckplatz A") lists it in slot 3 with its play time, so the card and the directory entry are accepted without `--game-code`; after "Ja" the game shows its own "Glückwunsch! Das Spiel wurde erfolgreich beendet! ..." notice for cleared saves and waits for a button (the script's `wait-file d.d` then times out: it expects the field scene, which comes after the notice). The script loads the first slot of the list, so for this card two `press D` are needed before the load (slot 3). 8 908 frames, 0 unknown GP commands, no unresolved call.
* Not done in this phase: the first battle, disc 2 and the disc change, the 50 Hz mode (#45). `dumps.toml` is not changed: the release stays `unsupported` until the whole acceptance list of the issue was run.

## Reproducing the symbol files

`scripts/port-symbols.py --from-dol GQSF/sys/main.dol --to-dol GQSD/sys/main.dol --from-id GQSF --to-id GQSD --symbols DIR` with the `GQSF.csv`, `GQSF.manual.csv` and `GQSF.extra_funcs.txt` of commit 23c11ef (before the SDK names of #56 were added to the French files) writes `GQSD.csv`, `GQSD.manual.csv` and `GQSD.extra_funcs.txt` equal, entry for entry (names and addresses; the evidence comments differ in wording), to the committed ones: 624 names, 20 hand names, 19 extra entries, nothing left out. With today's French files the tool also carries the 37 names added by #56, which the committed `GQSD` files do not have yet.

## Refresh with the French names of #56

`python3 scripts/port-symbols.py --update` (French `main.dol` as source, this release's `main.dol`) added 35 names to `GQSD.csv` and `GQSD.manual.csv`; nothing existing was changed except the two labels that #56 corrected in the French files (`__GetImageTileCount`, `CompleteTransfer`: they pointed inside functions), moved here to the mapped function starts. The release was then rebuilt from these files and the new-game script run (`scripts/try-symbols.sh`, system compiler): it reached the classroom (`map/isa_t02` at frame 2754-2758, 2599 for GTOJ), no FATAL, no unresolved call.
