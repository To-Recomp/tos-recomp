# Spanish release (GQSS): what differs from the French one

Issue: [To-Recomp/tos-recomp#54](https://github.com/To-Recomp/tos-recomp/issues/54), part of the multi-release work (#47). This is phase A: the symbol files and the evidence. `dumps.toml` is not changed here (the release stays `unsupported` until `tos-prepare` has built it from the discs).

## The code

`sys/main.dol` of disc 1 and of disc 2 are identical (2 874 304 bytes), and differ from the French one (2 895 744 bytes) as follows:

- Same section layout and same entry point (0x80003154); the text section is 0x20 bytes shorter, the data sections moved (the second data section starts at 0x801EA6A0 instead of 0x801EFD20, the BSS at 0x802BCF00 instead of 0x802C25E0).
- Same SDK builds (the `<< Dolphin SDK - X release build` strings are equal: OS Apr 17 2003, DVD Apr 22 2003, GX Apr 21 2003, the others Apr 17 2003). The SDK code did not change; it only moved.
- The game's own code is the French code with a few instructions added or removed around 0x80072168-0x80074460 (the game text and message code) and 0x800AEAE4-0x800B1FAC, so the SDK sits 16 bytes lower than in the French DOL (`OSReport` 0x800F9498, French 0x800F94A8). 385 272 text words, 26 945 of them differ unmasked (data addresses in `lis`/`addi` pairs and the branches that cross the shifts); with the immediates masked, the two sections align word for word except for 47 French words that have no Spanish counterpart.

## The symbols

`symbols/GQSS.csv`, `GQSS.manual.csv` and `GQSS.extra_funcs.txt` are the French files carried over by `scripts/port-symbols.py` (see `docs/DEVELOPING.md`): it aligns the two text sections, and writes a name only when the mapped function has the same first words, at least 90 % of its first 256 words equal (immediates masked) and `bl` targets that agree with the alignment. Result: 642 of 642 entries (625 names of the CSV, the 19 hand names, the extra function entries) ported, every one with 100 % of the words equal. The evidence comments of `GQSS.manual.csv` are the French ones with the code addresses they quote remapped; the French address is appended in brackets. Spot checks on the Spanish DOL: the only caller of `DVDChangeDiskAsync` (0x80104558) is at 0x800F05D0, the same place in the code as in the French DOL, and every `OSPanic` caller (0x800F9518) passes file, line and message.

`sdk-identify` was not run for this release: it needs the reference games' DOLs (Wind Waker, Twilight Princess), which are not part of the test material, and the French names already carry the result.

## The REL modules

The disc has the two modules the French disc has, with the prefix of the language: `ES_m_Top2Btl.rel` (battle) and `ES_m_Top2field.rel` (field), the only `.rel` files on either disc. The battle one is 787 728 bytes (French 787 984), the field one 453 376 bytes as in French but with different content. `symbols/GQSS.rels.txt` lists both.

## What was run

Method: the French harness with the game id changed to `GQSS` (a local change outside git, the entry point is the same), the code recompiled from the Spanish DOL with these symbol files and both REL modules, `tools/run-scripted.sh` from gcrecomp. Nothing derived from the discs is in git.

- New game (`tos-new-game.txt`, unchanged: the menus are in the same order): blank card formatted, opening movie skipped, title screen, new game, `mov/s01`, the school corridor and the classroom dialogue with Lloyd's first line in Spanish ("¡Auuu!"): `wait-file map/isa_t02` starts at frame 2759 and the scene file is opened at frame 6603, the `field` screenshot is taken at frame 8429 (French: 2776 and 8533 in `docs/sdk-names.md`), 13 036 presented frames over the 220 s run, no `FATAL`, no unresolved call.
- The text is Spanish and renders with the game's own font files, no glyph problem seen on that screen.

- Save load, with a card made by `card_gci ... --game-code GQSS` from USA saves (the game accepts a save of another region, a test aid only; the game lists the saves by their slot number `TOS_nnn`, so a save made in slot 2 sits on the second line of the list and the first line reads "Archivo sin datos"). The save of the start of disc 2 (`usb-6826`) loads on disc 1: the load screen, then `change_disc.tpl`, then the Iselia village with the "Guardar" prompt. No `OSPanic dvd.c:2868`: the ported `DVDChangeDiskAsync` (0x80104558) is bound and replaced as in the French release.
- Field and first battle: a save on the world map (`maxdrive-9012`) loads `/ES_m_top2field.rel`; walking a square starts a battle (`BTL/BTLlloyd.cab`, then `/ES_m_top2btl.rel`), the battle HUD is drawn with the four party members, and the victory music `s/bgm_b010.song` is opened after the scripted attacks, with no `FATAL` and no unresolved call. The modules are opened under the lower-case names `es_m_top2*.rel`: the lookup ignores case, as for the French ones.

Not tested: the disc 2 files of the second disc (`es2`) with a disc 2 save, a start from `tos-prepare` (this phase does not touch `prepare/` or the harness), the 50 Hz mode (#45), and long play. The game's own message buffer address (French 0x80365270) was not looked up for this release.

## Reproducing the symbol files

`scripts/port-symbols.py --from-dol GQSF/sys/main.dol --to-dol GQSS/sys/main.dol --from-id GQSF --to-id GQSS --symbols DIR` with the `GQSF.csv`, `GQSF.manual.csv` and `GQSF.extra_funcs.txt` of commit 23c11ef (before the SDK names of #56 were added to the French files) writes `GQSS.csv`, `GQSS.manual.csv` and `GQSS.extra_funcs.txt` equal, entry for entry (names and addresses; the evidence comments differ in wording), to the committed ones: 624 names, 20 hand names, 19 extra entries, nothing left out. With today's French files the tool also carries the 37 names added by #56, which the committed `GQSS` files do not have yet.

## Refresh with the French names of #56

`python3 scripts/port-symbols.py --update` (French `main.dol` as source, this release's `main.dol`) added 35 names to `GQSS.csv` and `GQSS.manual.csv`; nothing existing was changed except the two labels that #56 corrected in the French files (`__GetImageTileCount`, `CompleteTransfer`: they pointed inside functions), moved here to the mapped function starts. The release was then rebuilt from these files and the new-game script run (`scripts/try-symbols.sh`, system compiler): it reached the classroom (`map/isa_t02` at frame 2754-2758, 2599 for GTOJ), no FATAL, no unresolved call.
