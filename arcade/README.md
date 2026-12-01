# Tatsujin Ajax Rev. — arcade (MiSTer)

The arcade *Tatsujin* (Toaplan, 1988; MAME set `truxton`) with the Ajax Rev. ruleset from the Mega
Drive version. Work in progress.

- Runs on MiSTer with a forked Toaplan V1 core: Truxton's program window is widened from 256 KB to
  512 KB (`mister/core_truxton_512k.diff`, one line), and the new code lives above the original ROM.
- Delivered as a `.mra` that loads your own `truxton.zip` and patches the program in memory: no ROM
  files are distributed.
- Controls (AJAX REV. rules): A focus shot, B bomb, C rapid shot.

## Building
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
