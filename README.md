# Tatsujin Redux (Mega Drive)

A ROM hack of Toaplan's *Tatsujin* / *Truxton* for the Sega Mega Drive / Genesis. Work in progress.

## Supported ROM

| Release | File | CRC32 | Header checksum |
|---|---|---|---|
| World (JP/US, `GM G-4020  -00`, region `JU`) | Truxton (World).md | `5BD0882D` | `$8B5D` (valid) |

No ROM is included in this repo. The patch is distributed as IPS only.

## Layout

- `tools/dis68k.py`: 68000 linear-sweep disassembler (`python3 tools/dis68k.py rom start end`)
- `tools/gg.py`: Genesis Game Genie decoder
- `tools/make_patcher.py` + `tools/patcher_template.html`: build `docs/index.html`, the in-browser patcher (`python3 tools/make_patcher.py "Truxton (World).md"`). It checks the input CRC, applies the embedded IPS, grows the ROM to 1 MB and verifies the output CRC; .zip input works.
- `tools/render_frames.py`: sprite renderer (from Toki Redux)
- `tools/redux_logo.py`: Eurostile-style pixel lettering for the REDUX title mark (not in the ROM yet)
- `build_patch.py`: settings at the top, every hook with its expected original bytes
- `tools/toki_build_patch_reference.py`: Toki Redux build script, kept as the skeleton for this game's `build_patch.py`

Tools carried over from [Toki-Going-Ape-Spit-Redux](https://github.com/YoAaronD/Toki-Going-Ape-Spit-Redux).
