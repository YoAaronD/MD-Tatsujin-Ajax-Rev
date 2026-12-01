# Tatsujin Ajax Rev. (Mega Drive/Genesis)

A reimagining of Toaplan's *Tatsujin* / *Truxton* for the Sega Mega Drive / Genesis.

![Title screen](docs/title.png)

## How to play

1. Open the **[patcher](https://yoaarond.github.io/Tatsujin-Ajax-Rev/)**.
2. Choose your ROM (see below). A `.zip` works too.
3. Save `tatsujin ajax rev.bin` and play it on hardware, a flash cart, MiSTer or an emulator.

Patching happens in your browser. Nothing is uploaded.

You can also apply `md/patch/tatsujin_ajax_rev.ips` with any IPS patcher. The result is a 1 MB ROM, CRC32 `F8C15FA5`.

## Supported ROM

| Release | File | CRC32 | Header checksum |
|---|---|---|---|
| World (JP/US, `GM G-4020  -00`, region `JU`) | Truxton (World).md | `5BD0882D` | `$8B5D` (valid) |

No ROM is included in this repo.

<!-- CONTROLS: paste the controls table here -->

<!-- CHANGES: paste the feature write-up here (folded <details> sections, see features_template.md) -->

## Credits

- Original game: Toaplan, 1988. Mega Drive version: Sega, 1989.
<!-- CREDITS: add names and thanks here -->

## Building from source

The Mega Drive version lives in `md/`, the arcade version in `arcade/`, the PC Engine version in `pce/`. The shared design is `RULESET.md`; the browser patcher is `docs/`.

`python3 md/build_patch.py "Truxton (World).md" out.bin md/patch/tatsujin_ajax_rev.ips` builds the ROM and the IPS.
Every setting sits at the top of `md/build_patch.py`, and every hook lists the original bytes it expects.
`md/NOTES.md` has the reverse-engineering notes.

- `md/tools/make_patcher.py` + `md/tools/patcher_template.html`: build `docs/index.html`, the in-browser patcher (`python3 md/tools/make_patcher.py "Truxton (World).md"`). It checks the input CRC, applies the embedded IPS, grows the ROM to 1 MB and verifies the output CRC; .zip input works.
- `md/tools/dis68k.py`: 68000 linear-sweep disassembler (`python3 md/tools/dis68k.py rom start end`)
- `md/tools/gg.py`: Genesis Game Genie decoder
- `md/tools/render_frames.py`: sprite renderer
- `md/tools/mdsim`: the Mega Drive simulator used for testing

Tools carried over from [Toki-Going-Ape-Spit-Redux](https://github.com/YoAaronD/Toki-Going-Ape-Spit-Redux).
