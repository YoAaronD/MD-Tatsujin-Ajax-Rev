# Tatsujin Ajax Rev. (PC Engine)

Work in progress. The shared design is in `../RULESET.md`; reverse-engineering notes in `NOTES.md`.

`python3 pce/build_patch.py "Tatsujin (Japan) (En).pce" out.pce [patch.ips]` builds the ROM (and an IPS).
Supported ROM: `Tatsujin (Japan) (En).pce`, 512 KB, CRC32 `A6088275`.

- `tools/dis6280.py`: HuC6280 disassembler (`--cov` uses pcesim coverage for a whole-ROM listing).
- `tools/pcesim/`: headless PC Engine simulator (C core + Python driver) used for testing.
