# Italian release (GQSI): what differs from the French one

Discs: `DL-DOL-GQSI-0-ITA` / `DL-DOL-GQSI-1-ITA` (Redump 24749 / 24750), ISO. Header `GQSIAF`, disc 0/1, version 0.
Phase A of #52: symbols, REL list and the differences. Nothing here was needed beyond names and addresses.

## Files

| | French (GQSF) | Italian (GQSI) |
| --- | --- | --- |
| `sys/main.dol` | 2 895 744 bytes | 2 913 824 bytes (disc 1 and disc 2 hold the same DOL) |
| text sections | `0x80003100` (0x25C0), `0x800056C0` (0x175E20) | same addresses and sizes |
| data sections | `0x8017B520` (0x74800), `0x801EFD20` (0xD28C0), `0x80366820`, `0x80367640` | `0x8017B520` (0x78EE0), `0x801F4400` (0xD28E0), `0x8036AF20`, `0x8036BD40` |
| REL modules | `FR_m_Top2Btl.rel`, `FR_m_Top2field.rel` | `IT_m_Top2Btl.rel`, `IT_m_Top2field.rel` (the same two roles; the DOL names `/IT_m_top2btl.rel` and `/IT_m_top2field.rel`; disc 2 holds identical files) |
| other files of `files/` | | the same names as the French disc, apart from the two `.rel` |

The SDK is the same build: the OS, DVD, VI, PAD, AI, AR, ARQ, CARD, GX, DSP, EXI and SI version strings are identical (`Apr 17/21/22 2003`).

## Code: nearly the same, with a few words moved

Compared word by word after masking branch targets and data addresses (`scripts/port-symbols.py`), the two code
sections align completely: 385 272 words each, 385 180 equal under the mask, and all 20 420 `bl` of the French code
reach, through the alignment, the call target of the Italian code. The 92 words that differ are in game code:
`0x80072A0C-0x80074C8C` (the text/message code: one function there saves fewer registers, two words shorter),
`0x800AEAD8-0x800B3488`, `0x80005654`, `0x800EE030` and one word each at `0x80003328` and `0x801207AC`.
The shifts they cause, relative to the French address: Italian code is 8 bytes lower from `0x80072A0C`, and 4 bytes
higher from `0x800EE030` up to `0x80120718`, then at the same address again (the sections have equal sizes). The SDK
(`0x800F6B30` on) is therefore 4 bytes higher in the Italian DOL for most of its range. Every French name, hand name
and extra entry found its function; none was dropped.

## Symbols

`symbols/GQSI.csv`, `GQSI.manual.csv` and `GQSI.extra_funcs.txt` are the French lists ported (624 names, 20 hand names,
19 extra entries) with the first version of the porting tool (an alignment on masked 6-word runs that occur once
in each file, then a diff of the gaps, with a call-graph check; commit 237f327 of PR #57). The repository keeps
one tool, `scripts/port-symbols.py` (see `docs/DEVELOPING.md`), which does the same masked-word alignment and
checks. The evidence comments of `GQSI.manual.csv` quote French
addresses. `GQSI.rels.txt` lists the two modules above.

The extra entries are the French ones moved: the game's pointer-reached callbacks are the same code. Entries a
run of the Italian game finds beyond them are added with `scripts/add-unresolved.sh --extra-funcs`.

## What ran (experiment, game id patched locally)

`tos_boot` of this repository reads the game id from constants (#47), so the run used an out-of-git copy of
`src/main.cpp` with `GQSI`, the lists above, both `IT_m_*` modules passed to `--rel`, and the Italian disc 1 files.
The runtime then reports `Game ID: GQSIAF`. Observed, with `gcrecomp/tools/run-scripted.sh`:

- `tos-new-game.txt` (190 s): intro movie, title, new game, the classroom of Iselia with Italian text ("Lloyd: Ahi! Ahi!"),
  `map/isa_t02` opened at frame 6629 (French: about 6740). No `Unresolved call`, no `OSPanic`, 0 unknown GP commands.
- `tos-load-save.txt` with a card holding `maxdrive-9011` (a USA save) imported with `--game-code GQSI`: the game lists
  and loads it; the save point scene is drawn with the Italian "Salva" prompt.
- The same with `usb-6826-beginning-of-disc-2` (a disc 2 save): the game opens `change_disc.tpl`, then `map/isa_i06.bin`,
  and draws the Iselia save point with no panic: the `DVDChangeDiskAsync` replacement (`0x8010456C` in this release, see `GQSI.manual.csv`) works as in the French release.
- A story event of disc 2 (Zelos at the village arch) runs with Italian dialogue.

Not exercised: the field map and a battle (`IT_m_Top2field.rel`, `IT_m_Top2Btl.rel` never opened). `tos-battle.txt` needs
an early-game save made at the Iselia memorial circle, which the available saves do not provide (the disc 2 save is at
another story point: the village exit starts an event instead of the field), and a random battle from the Vindheim save
did not start within 300 s. The two REL modules were compiled and linked into the harness without error.
Other tests of the tool scripts: `tos-village-to-field.txt` waits for `FR_m_top2field.rel`; an Italian run needs `IT_m_top2field.rel`.

## Save cards for testing

The Italian disc has no save of its own. A card with a save of another release and the Italian game code is a test
aid: `card_gci CARD import FILE.gci --game-code GQSI` (the maker code of every release is `AF`).

## Reproducing the symbol files

`scripts/port-symbols.py --from-dol GQSF/sys/main.dol --to-dol GQSI/sys/main.dol --from-id GQSF --to-id GQSI --symbols DIR` with the `GQSF.csv`, `GQSF.manual.csv` and `GQSF.extra_funcs.txt` of commit 23c11ef (before the SDK names of #56 were added to the French files) writes `GQSI.csv`, `GQSI.manual.csv` and `GQSI.extra_funcs.txt` equal, entry for entry (names and addresses; the evidence comments differ in wording), to the committed ones: 624 names, 20 hand names, 19 extra entries, nothing left out. With today's French files the tool also carries the 37 names added by #56, which the committed `GQSI` files do not have yet.

## Refresh with the French names of #56

`python3 scripts/port-symbols.py --update` (French `main.dol` as source, this release's `main.dol`) added 35 names to `GQSI.csv` and `GQSI.manual.csv`; nothing existing was changed except the two labels that #56 corrected in the French files (`__GetImageTileCount`, `CompleteTransfer`: they pointed inside functions), moved here to the mapped function starts. The release was then rebuilt from these files and the new-game script run (`scripts/try-symbols.sh`, system compiler): it reached the classroom (`map/isa_t02` at frame 2754-2758, 2599 for GTOJ), no FATAL, no unresolved call.
