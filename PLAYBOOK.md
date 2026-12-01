# Redux playbook (for the next ROM hack)

Lessons from Toki Redux and Tatsujin Redux (Mega Drive), written for whichever Claude starts the next one
(first candidate: Tatsujin on PC Engine, where the weapon sound effects drown out the music).
Tatsujin's `md/build_patch.py`, `md/NOTES.md` and `md/tools/` are the working reference.

## The repo and the other instances
- Repo **YoAaronD/Tatsujin-Ajax-Rev** (push URL `https://github.com/YoAaronD/tatsujin-ajax-rev`). One folder
  per platform: `md/` (Mega Drive, released), `arcade/` (MiSTer, in progress), `pce/` (PC Engine, next).
  `docs/` at the root is the GitHub Pages patcher (MD only so far).
- Several Claude instances work in the repo at once, one per platform. Stay inside your own folder.
  `RULESET.md` at the root is the shared design: one column per platform; update only your own column, in
  the same commit as the build that decides it. README, PLAYBOOK and any other root file: ask the playtester
  first. Always `git pull --rebase` before committing.
- Release name: **Tatsujin Ajax Rev.** (that exact styling); the ruleset shows as **AJAX REV.** in menus.

## How the playtester works
- Every build goes to his test folder on the PC (MD: `C:\Games\MD\Tatsujin Redux Test`): the release as
  `tatsujin ajax rev.bin`, each trial as `tatsujin ajax rev (<what it tests>).bin`, one change per trial, the
  rest identical to the release. Remove a trial once it's decided, and check the CRC32 on the PC after every
  copy. He may also connect a MiSTer SD card share as a folder. Ask which folder your platform's builds go to.
- Commit and push to his GitHub repo after each meaningful change, with clear messages; `git pull --rebase`
  first. Pushing tags returned 403 here, so checkpoints went to branches.
- Never say something was tested in-game. Say what was checked (in the simulator, by CRC, by reading the code)
  and what still needs his eyes or ears.
- Short, decision-focused replies: 2-3 options with a recommendation. Mock up anything visual first, using
  the game's own font and palette (render from emulated VRAM/CRAM), and over the real screen it will sit on.
- Gameplay changes are switches, not deletions. Keep an Original rules option that turns all of them off,
  and put experiments in a "trial" build first.
- He knows the game far better than the logs do. When he says something doesn't work, believe him and
  find the test that missed it.

## Project layout that worked
- `build_patch.py`: settings at the top; a small assembler class (labels, short/word branch fixups,
  absolute-long fixups); new code in free ROM space; every hook listed with its address, the expected
  original bytes (asserted) and a note. It writes the ROM, fixes the header checksum, and writes an IPS
  (RLE records for padding), then round-trips the IPS.
- `NOTES.md`: reverse-engineering facts with addresses, a status section (CRCs in the test folder),
  open decisions, and a backlog. Update it with every commit; correct wrong notes rather than leaving them.
- A disassembler for the CPU, run over the whole ROM into a text file you can grep (`full.dis`).
- `tools/make_patcher.py` + `patcher_template.html` -> `docs/index.html`: drop-in browser patcher (CRC
  check, IPS apply incl. ROM growth, output CRC check, .zip input). Reusable as-is apart from look and text.
  For a claude.ai preview it needs the `downloads` capability declared.
- A per-game simulator (here `tools/mdsim`, C core + Python driver): run frames, press buttons, peek and
  poke RAM, save states, PC hit counters, screenshots, short MP4 clips with audio, sound-chip write logs.
  Building it early paid for itself many times over.

## Testing traps we fell into
- Hours of his play beat any single measurement. Blue looked strongest by hit count and was the weakest by
  time to kill (enemies get far more HP against blue); he had said so all along.
- A test that passes by luck: the speed-chip code divided a register whose upper word was never cleared.
  In the simulator it happened to be clear and the test passed; on his console one chip went straight to
  top speed. Clear the whole register before `divu`, and test with realistic register state (play into the
  situation rather than poking it).
- Measure through the game's own counters (damage taken, items dropped), not through proxies.
- Test through the same path the player uses. The music player looked fine because the test poked the
  sound mailbox directly; through the game's own sound queue it was silent (the queue drops music while
  the attract-demo flag is set, and the menu inherited that flag).
- Pick a measure that actually changes. FM key-on writes happened every frame whatever was playing; pitch
  register changes were the real signal of notes.
- Test every way into a screen: from boot AND after the attract demo has run. Leaving the demo carried a
  held Start into the new menu and picked the first item. The fix copied the game's own trick: mark Start
  as already held on entry.
- When a guess about the hardware is cheap to check in the simulator, check it before replying.
- Find the RAM the game clears at game start before choosing addresses for new flags; options should sit
  outside it so they survive until power-off.
- Text on a scrolled plane: work out the scroll before placing anything (the title plane here was scrolled
  40 px).

## Things that generalise
- Death and respawn: look for a rewind/checkpoint table. Its targets made a ready-made, curated set of
  Training start points.
- Sound tempo: many Japanese drivers tick on vblank. A 1-in-6 skip of the sequencer turns 60 Hz into
  50 Hz; detect PAL and leave it alone there. Spare bytes at the end of the sound-driver image may be
  untouched at runtime (check by comparing the driver RAM after a minute of play).
- Hitbox: a pixel mask that matches a visible marker, with the game's rectangle test kept as a pre-filter.
- Disc maths with y pointing up: the box needs one extra pixel on one side.

## PC Engine starting points (not verified, check everything)
- Read `RULESET.md` first: it is the design to port, with the MD status of every rule and why it was chosen.
  `pce/HANDOFF_FROM_MD.md` has the research and lessons behind it.
- CPU HuC6280 (65C02-based, banked memory through MPR registers), VDC for video, a 6-channel wavetable PSG.
  HuCard dumps usually have no header; some carry a 512-byte copier header to strip.
- For the "effects drown the music" problem: find where sound effects take a PSG channel and the volume
  they write (channel select, then the volume/balance registers). Likely fixes, cheapest first:
  scale effect volumes, lower only the shot sound, keep effects off the melody channels, and make it an
  option (music/effects balance).
- A small PCE simulator (CPU + VDC + PSG with a register log) is the first tool to build.
