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

`symbols/GQSI.csv`, `GQSI.manual.csv` and `GQSI.extra_funcs.txt` are the French lists ported with
`scripts/port-symbols.py` (624 names, 20 hand names, 19 extra entries; see the script for the method and its
checks, `scripts/test_port_symbols.py` for its tests). The evidence comments of `GQSI.manual.csv` quote French
addresses. `GQSI.rels.txt` lists the two modules above.

The extra entries are the French ones moved: the game's pointer-reached callbacks are the same code. Entries a
run of the Italian game finds beyond them are added with `scripts/add-unresolved.sh --extra-funcs`.

## Save cards for testing

The Italian disc has no save of its own. A card with a save of another release and the Italian game code is a test
aid: `card_gci CARD import FILE.gci --game-code GQSI` (the maker code of every release is `AF`).
