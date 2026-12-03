# Tatsujin Ajax Rev. — arcade (MiSTer)

The arcade *Tatsujin* (Toaplan, 1988; MAME set `truxton`) with the Ajax Rev. ruleset from the Mega
Drive version. In playtesting.

- Runs on MiSTer with a forked Toaplan V1 core: Truxton's program window is widened from 256 KB to
  512 KB (`mister/core_truxton_512k.diff`, one line), and the new code lives above the original ROM.
- Delivered as a `.mra` that loads your own `truxton.zip` and patches the program in memory: no ROM
  files are distributed.
- Controls (AJAX REV. rules): A focus shot, B bomb, C rapid shot.

## Playing it on MiSTer

You need three files:

| File | Where it goes | Where to get it |
|---|---|---|
| `Tatsujin Ajax Rev.mra` | `_Arcade/` | this folder: `release/` |
| `zerowing_ajaxrev_YYYYMMDD.rbf` (the core) | `_Arcade/cores/` | [Toaplan1-AjaxRev_MiSTer](https://gh.ali360.cloudns.ch/YoAaronD/Toaplan1-AjaxRev_MiSTer) `releases/` |
| `truxton.zip` (MAME set, not included) | `games/mame/` (or wherever your other arcade zips are) | your own dump |

The stock Toaplan V1 core (`zerowing_*.rbf`) will not run it: the patched program is 512 KB and the stock
core maps only 256 KB for Truxton. Your other Toaplan games keep using the stock core.

The `.mra` checks these files in `truxton.zip` by CRC32:

| File | CRC32 | | File | CRC32 |
|---|---|---|---|---|
| b65_11.7k | `1A62379A` | | b65_04.20c | `8C6FF461` |
| b65_10.7l | `AFF5195D` | | b65_03.20b | `58B1350B` |
| b65_08.13e | `D2315B37` | | b65_02.20ab | `1DD55161` |
| b65_07.11e | `FB83252A` | | b65_01.20a | `E974937F` |
| b65_06.10e | `36CEDCBE` | | b65_09.2f | `1BDD4DDC` |
| b65_05.8e | `81CD95F1` | | | |

Then pick **Tatsujin Ajax Rev.** from the Arcade menu. The region defaults to Japan (the title reads
TATSUJIN; the patch is made and tested for it); the other DIP switches in the core's menu work as on the
original board.

**Controls** (AJAX REV. rules; in ORIGINAL rules the buttons are the original game's):

| Button | Action |
|---|---|
| A | Focus shot (slow, fixed movement speed) |
| B | Bomb / back in menus |
| C | Rapid shot (full speed) |
| Start | Menu (after inserting a credit) / pause in play |
| A+B+C+Start (hold 2 s) | Restart (Training only) |

In the menus A or Start confirms, B goes back. **OPTIONS → RULES: ORIGINAL** turns every Ajax Rev. change
off (and uses the original score table).

## Playing it in MAME

A plugin for stock MAME (0.227 or newer) with your untouched `truxton.zip`: copy `release/mame/ajaxrev/`
into MAME's `plugins` folder, turn on **Tatsujin Ajax Rev.** under Plugins in MAME's settings, then start
Tatsujin as usual (or run `mame truxton -plugin ajaxrev`). It patches the loaded ROMs in memory and supplies
the extra 256 KB of program, so MAME shows no checksum warning, and it leaves other games alone. It is built
from the same patch as the `.mra`.

## Building
Release: `scripts/release.sh truxton.zip` writes `release/Tatsujin Ajax Rev.mra` (commit it only for a
build the playtester has approved). Trial builds: `NAME='Tatsujin Ajax Rev. (trial N)' python3 build_patch.py truxton.zip build`.
`python3 build_patch.py truxton.zip build` writes the `.mra`, a test set for the local MAME driver,
and per-chip IPS files. Settings are at the top of `build_patch.py`; every hook asserts the bytes it
replaces. The game checks its ROM at boot and with four hidden checksums during play; the build
recomputes all of them (`tools/checksums.py`).

## Testing
- `scripts/build_mame.sh`: headless MAME with only the Toaplan 1 driver, plus
  `patches/mame_truxton_ajaxrev.diff` (button 3 on `truxton`; a 512 KB clone `tatsujinar`).
- `scripts/mame.sh` + `tools/mame/run.lua`: scripted inputs, RAM pokes/peeks/dumps, screenshots,
  invulnerability, ROM read coverage. `tests/` holds input scripts.
- `NOTES.md`: everything known about the arcade program (addresses, checksums, RAM map, decisions).
- `HANDOFF_FROM_MD.md`: the Mega Drive team's handoff that started this port (MD addresses).
- The shared design is in `../RULESET.md`.

Credits: the MiSTer Toaplan V1 core is by Erin Olafson with atrac17 (`va7deo/zerowing`, GPLv2);
the `.mra` template is based on its Truxton `.mra`.
