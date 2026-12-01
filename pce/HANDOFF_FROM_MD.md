# Handoff: Tatsujin Ajax Rev. on the PC Engine

For the Claude instance starting the PC Engine version of *Tatsujin* (Taito, 1992, Japan only; converted by
Sting). Read in this order:

1. `PLAYBOOK.md` (repo root): how the playtester works, repo rules for several instances, project layout,
   testing traps.
2. `RULESET.md` (repo root): **the design to port**. Every rule, why it was chosen, and its status per
   platform. Fill in the PCE column as you go, in the same commit as each build.
3. This file: what the Mega Drive work learned that a PCE port needs.

`md/NOTES.md` has every MD address and decision; `md/ASM_TOUR.md` shows annotated MD code for the hitbox,
rank, enemy HP and difficulty. **The PCE game is different code on a different CPU (HuC6280).** Use MD
addresses to know *what* to look for, never *where*, and treat every MD fact below as a hypothesis to
check.

---

## 1. Why the PC Engine version

The playtester's original reason: **the soundtrack is great, but the weapon sound effects drown it out.**
So the PCE version's own headline feature is a music/effects balance (see PLAYBOOK, "PC Engine starting
points"). Everything else is the shared Ajax Rev. ruleset.

## 2. What the MD release has (as of Mega Drive CRC `F8C15FA5`)

The full list with reasons is in RULESET.md. In short:

- **Controls:** A focus shot (C's fire rate, fixed slow speed 13 = the original start speed), B bomb,
  C rapid. +25% bonus mode per weapon: red focus, green rapid, blue focus.
- **Hitbox:** 14 px disc matching a painted marker (glowing core in the weapon's colour inside a dome of
  rings); the dome narrows to 12 / 10 px wide when banking. Original MD box: 22×23 px.
- **Power and items:**
  - 3 P chips per level
  - 3 of every 5 P-chip carriers drop a P chip, the other 2 drop a speed chip
  - an own-colour weapon item becomes a P chip
  - P stock uncapped (as original)
- **Speed:** chosen in Options (SHIP SPEED 1-5 = 13/17/22/29/38, default 22) and fixed all game; every S chip
  is a 5000 point item.
- **Other gameplay:**
  - bombs at start 3, bomb blast 54 frames (from 48)
  - booster: the exhaust flame hurts enemies behind the ship
  - bosses take 85% of their HP against blue
- **Front end and HUD:**
  - title subtitle "AJAX REV."
  - title menu: GAME START / TRAINING / MUSIC / OPTIONS
  - Options: RULES / HITBOX / SHIP SPEED / MUSIC TEMPO
  - Training: stage, respawn point, weapon, power, rules; hold A+B+C+Start to restart
  - pause menu: RESUME with a 2-1 countdown, MUSIC TEMPO, RESTART STAGE, TITLE
  - rank shown on the HUD (01-24)
  - an ORIGINAL rules option turns every gameplay change off
- **Patcher:** in-browser IPS patcher at `docs/` (MD only so far), styled as a plain 90s NFO page.

## 3. PCE-specific questions to settle early (ask the playtester)

1. **ROM:** which dump (CRC32), headered or not, and how he plays it (MiSTer TurboGrafx core, Analogue Duo,
   flash card, emulator). Ask which folder test builds should go to.
2. **Buttons:** the standard pad has only I, II, Select and Run. **The focus shot needs a third input.**
   Options: Select as focus, a 6-button Avenue Pad mode, or a tap/hold scheme. Mock it up and ask; the
   arcade instance faced the same problem (see `arcade/NOTES.md`).
3. **Pause and menus:** Run is the usual pause; Select may be taken by focus. Find out what the PCE port
   already has: the PCE conversion added an options menu of its own (see Hardcore Gaming 101 / Wikipedia),
   which may be the natural home for Ajax Rev. options.
4. **Sound:** whether MUSIC TEMPO applies at all. The MD music played 1.2× fast because its driver ticks at
   60 Hz; check what the PCE driver does. The PCE music was rearranged (credited to Tsukasa Masuko), so
   compare against the arcade tempo before assuming anything.
5. **Free space:** the MD build grew the ROM to 1 MB. Check HuCard size limits for his setup before
   planning new code and graphics.

## 4. Game research from the MD version (verify on PCE)

- **Rank** (dynamic difficulty, 0-24): grows with scroll progress and loop, not with player performance.
  MD formula: `(progress + 64*loop [+4 on a Japanese console]) >> shift`, shift 1 HARD / 2 NORMAL / 3 EASY,
  capped at 24, recomputed after a death rewind. It shortens the enemy fire interval (which also shortens
  with *your* power level), raises bullet speed, and allows point-blank fire. NORMAL loop 1: stage 1 boss
  about 5, stage 5 boss 24.
- **Enemy HP depends on your weapon.** Each enemy has one HP value per weapon. Big enemies and bosses get far
  more against blue (MD bosses: 6-11× red's) and less against green. Boss HP also rises 2:3:4 with your
  power level. Measure this on the PCE early: it drives the whole weapon balance.
- **Blue lock-on:** a stream that touches an enemy stores it as its target and steers to it. Sweep across a
  boss to lock all five streams.
- **Balance target** (from RULESET.md): green first on bosses, red second (best point-blank), blue last
  (it wins on coverage). Measure total *time to kill* the five bosses at full power with lock-on. Never
  count hits.
- **Items:** the MD carriers take items from one fixed 60-entry rotation (speed 17, P 15, red 8, green 7,
  blue 6, bomb 6, extra life 1). Look for the same on PCE; the item-drop rules in RULESET.md are written
  against it.
- **Lives and loops:** lives stack past what the HUD shows. Each loop gives +1 life (and +10 continues on
  MD), and the game ends after five loops.

## 5. Lessons from the MD project

- His play beat the measurements more than once: blue was weakest, and a speed chip went straight to top
  speed when every simulator test passed. When he reports something, reproduce it by *playing into* the
  situation in the simulator, not by poking RAM.
- Sound effects must keep their timing if you change the music's.
- Build a simulator or scripted emulator harness early (MD: `md/tools/mdsim`). Use it for screenshots,
  mock-ups, boss timing, item logs and ROM read coverage.
- Ship trials one change at a time, named for what they test. Combine them only once approved.
- Before using "spare" video memory, prove nobody writes it. On MD the space after the sprite table looked
  free but was overwritten every frame.
