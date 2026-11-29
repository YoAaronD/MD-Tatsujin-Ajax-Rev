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
- `tools/render_frames.py`, `tools/make_patcher.py`, `tools/patcher_template.html`: sprite renderer and web patcher generator, from Toki Redux (need adapting)
- `build_patch.py`: settings at the top, every hook with its expected original bytes
- `tools/toki_build_patch_reference.py`: Toki Redux build script, kept as the skeleton for this game's `build_patch.py`

Tools carried over from [Toki-Going-Ape-Spit-Redux](https://github.com/YoAaronD/Toki-Going-Ape-Spit-Redux).
