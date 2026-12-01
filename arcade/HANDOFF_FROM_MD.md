# Handoff: bringing Tatsujin Ajax Rev. to the arcade version

For the Claude instance that ports this hack to the arcade *Tatsujin* / *Truxton* (Toaplan, 1988). Everything
below was designed, built and play-tested on the Mega Drive version in this repo
(YoAaronD/Tatsujin-Ajax-Rev, MD files in `md/`). Read `PLAYBOOK.md` first (how the playtester works, project
layout, testing traps), then this file. `md/NOTES.md` has every MD address and decision in detail, and `md/ASM_TOUR.md` shows the
original MD code for the systems discussed here.

**Important:** every address in this file is a *Mega Drive* address. The arcade program is a different binary
(same company, same design, different code). Use the MD addresses to know *what* to look for, never *where*.
Facts marked **(MD-verified)** were measured on the MD version; check each one on the arcade board before
relying on it.

---

## 1. Who you're working with and how

- The playtester (repo owner, YoAaronD) designs the hack and plays every build. He has played these games for
  years; when his play contradicts a measurement, he has been right (see blue, section 5).
- Workflow he expects (from PLAYBOOK.md, all still in force):
  - Commit and push after each meaningful change (`git pull --rebase` first).
  - Never claim something was tested in-game. Say what you checked (simulator, CRC, code reading) and what
    needs his eyes and ears.
  - Short replies: 2-3 options with a recommendation. Mock up anything visual before building it, using the
    game's own font and palette.
  - Every gameplay change is a switch, never a deletion, and an **Original rules** option turns them all off.
  - Experiments go into separately named trial builds; he picks after playing.
  - He has MiSTer FPGA projects of his own, so a MiSTer `.mra` may be a welcome delivery format; ask.
- Release identity: **Tatsujin Ajax Rev.** The ruleset is called **AJAX REV.** in menus. The subtitle "AJAX
  REV." appears on the title screen only (tried on every menu screen: too crowded). The name may still change,
  so keep it in one setting.

---

## 2. Final state of the MD release (what "everything" means)

Current MD build: `tatsujin ajax rev.bin`, CRC32 `8CA2E8F8` (from the World ROM `5BD0882D`). Settings are at
the top of `md/build_patch.py`.

### 2.1 Front end

| Feature | Final design | MD notes |
|---|---|---|
| Title subtitle | "AJAX REV." in the menu font, right-aligned under the logo, title screen only | Hooks the title setup and the PUSH START blink so it survives the blink |
| Title menu | Start on the title opens GAME START / TRAINING / MUSIC / OPTIONS. GAME START leads to the original difficulty screen | The difficulty-screen secret code (ending viewer) still works; GAME START waits for Start to be released |
| Options | RULES (AJAX REV. / ORIGINAL), HITBOX (SHOW / HIDE), MUSIC TEMPO (50HZ / 60HZ) | Kept until power-off, including through the pause menu's TITLE. A BOOSTER row existed and was removed (booster always on) |
| Music player | TRACK (every music track, named), MODE (ONE / ALL), TEMPO, PLAY / STOP / EXIT | Must go through the game's own sound queue (see PLAYBOOK traps) |
| Patcher page | In-browser IPS patcher (`docs/`) styled as a plain 90s NFO/warez page (black, monospace, ASCII box), lowercase terse text, fake "checking... patching... verifying..." steps | `tools/make_patcher.py` + `tools/patcher_template.html`; name and output filename set at the top |

### 2.2 Training mode

- Choose STAGE, POINT (the game's own respawn points, plus BOSS), WEAPON, POWER (1-3), RULES, then START.
- Hold **A+B+C+Start for 2 s** to restart from the same setup; "RESTARTING IN 2 / 1" counts down while held.
- After a restart, B is ignored until released, so a held B doesn't fire bombs on respawn.

### 2.3 Pause menu (AJAX REV. rules)

- Start pauses: the game dims, and a menu with see-through text (1 px outline) shows RESUME, MUSIC TEMPO,
  RESTART STAGE, TITLE.
- RESUME counts down 2, 1 (M2-style) before play continues.
- RESTART STAGE restarts the current stage from zero: no power-ups, score reset.
- TITLE is a soft reset that keeps options.
- Fix: nothing collides while paused (the original MD let a bomb keep hitting during pause).

### 2.4 Controls and focus shot

| Button | AJAX REV. |
|---|---|
| A | **Focus shot**: C's fire rate, ship moves at a fixed slow speed (13, the original starting speed) regardless of speed level |
| B | Bomb (unchanged; repeats every 40 frames while held) |
| C | Rapid fire, full speed (unchanged) |

Each weapon has a "bonus mode" that gets +25% damage (implemented as one extra hit per 4 hits):

| Weapon | Bonus on | Reasoning (playtester's, DoDonPachi: narrow shot = fast ship, spread = slow ship) |
|---|---|---|
| Red (spread fan) | focus | get close slowly; red only fully connects point-blank |
| Green (straight beam) | rapid | dart into a lane at speed, hit, get out |
| Blue (homing lightning) | focus | lock-on makes speed matter less; his call |

Rejected or off: blue −20% while focusing (built on a bad measurement, removed); blue +25% on rapid (moved to
focus); "speed down" (hold Down while collecting S: off, focus replaced it); a last-life power boost (no).

### 2.5 Hitbox

- **14 px disc** (radius 7) centred on the ship, exactly matching a marker painted on the ship.
  Original MD hitbox: a 22×23 px box (11 left/right, 10 up, 13 down).
- **Marker:** a glowing core in the current weapon's colour inside a "transparent dome" of rings with a black
  outline. HITBOX: HIDE in Options hides it; the hitbox stays the same.
- **Banking:** the dome narrows to an oval while banking: 14 → 12 → 10 px wide (slight / full bank), height
  unchanged; the core never changes. The playtester chose this "stronger" oval over a gentler 14 → 12 → 12.
- MD implementation: the game's rectangle test is kept as a pre-filter (1 px bigger than the disc), then a
  per-bank-stage pixel mask decides. The ship graphics are copied to expansion ROM with the marker painted in.
- Arcade: the screen is vertical and the sprites differ; redo the marker art, and keep the disc and oval sizes
  in pixels.

### 2.6 Weapons, power-ups and scoring

| Change | Value | Original (MD) |
|---|---|---|
| P chips per power level | 3 | 5 |
| Chip carriers | drop a chip every other time | every time |
| P chip stock once maxed | capped at 6; a chip collected at full stock gives the game's 5000-point bonus | uncapped |
| Starting speed | one level up (17 instead of 13) | 13 |
| Top speed | **undecided** (see section 6) | 38 |
| Bombs at start | 3 | 3 |
| Bomb blast | 54 frames | 48 |
| Booster | the exhaust flame destroys weak enemies behind the ship and damages tougher ones; flame hitbox size kept as is | none |
| Bosses' HP against blue | 85% of the original blue value | 100% |

The "5000 bonus" is the original game's "you can't use this" reward: an S chip at max speed, or a weapon item
of the colour you already hold. Keep using the game's own routine for it.

### 2.7 HUD

- **Rank shown live** under AJAX REV. rules: the sidebar reads ROUND / STAGE / RANK(nn) on consecutive rows
  (STAGE moved up one row to make room), two digits with a leading zero, 01-24. Orange "RANK" letters made in
  the HUD's style (the game has no K, so one was drawn).
- Lives and bombs: the HUD shows at most 10 icons each, but more stack invisibly (original behaviour, kept).

### 2.8 Music tempo (probably MD-only)

The MD port runs its music driver once per 60 Hz frame, but the music was written for 50 Hz, so on NTSC MD the
music plays 1.2× fast (Hardcore Gaming 101 notes this too). Ajax Rev. skips one music tick in six by default
(MUSIC TEMPO 50HZ), with **sound effects kept at 60 Hz**: the playtester said 50 Hz effects sounded wrong. The
arcade music presumably already plays at the intended speed; **check before porting this**, it may be moot.

---

## 3. What we learned about the game (MD-verified; confirm on arcade)

### 3.1 Rank (dynamic difficulty)

- Rank 0-24, recomputed whenever the scroll progresses one unit, and again after a death rewind:
  `rank = (progress + 64*loop + (4 on a Japanese console)) >> shift`, shift = 1 HARD, 2 NORMAL, 3 EASY;
  HARD on a Japanese console adds 4 more; capped at 24.
- It is **not** performance-based: score, lives and kills don't affect it. Dying only lowers it by the steps
  the checkpoint rewind costs.
- Progress resets to 0 at each loop, so rank drops at a loop start and climbs again (NORMAL: 24 at the end of
  loop 1, 17 at the start of loop 2, maxed by stage 2).
- What rank changes: enemy fire interval (shorter as rank rises, and also shorter the higher **your** power
  level is), bullet speed (table indexed by rank / 2), and whether enemies fire at point-blank range.
- NORMAL, Japanese console, loop 1: stage 1 boss 5, stage 2 boss 10, stage 3 boss 15, stage 4 boss 20,
  stage 5 boss 24. The playtester reached ~22 just before the last boss, matching this.
- Arcade: difficulty comes from DIP switches, and there is no console region. Find the rank variable and
  formula again; the "Japanese console +4" parts may not exist at all.

### 3.2 Difficulty settings (MD)

- Stored as 3 EASY, 2 NORMAL, 1 HARD (reversed from what you'd expect; it is a shift amount).
- At max rank the three play identically for enemies. Other differences: continues (NORMAL 6, HARD 3, EASY
  unlimited "FREE PLAY"), and EASY turns a same-colour weapon item into a P chip.
- Each loop gives +1 life and +10 continues; the game ends after the fifth loop.

### 3.3 Enemy HP depends on your weapon (the key balance fact)

- Each enemy type has **three HP values, one per weapon**, chosen when it spawns (× 3/4 on MD). Small enemies
  (one-hit kills) are the same for all; bigger enemies and bosses get far more HP against blue, and less
  against green.
- Boss HP also scales with the player's power level: 2 : 3 : 4 for power 1 / 2 / 3, for every weapon. So
  powering up can make a boss *slower* to kill if your extra shots don't connect.
- MD power-3 boss HP (red / green / blue): 576/336/6144, 1248/624/9216, 1440/576/9216, 1152/576/10752,
  1344/576/9216. Blue mid-size enemies are 5-13× red's.
- Toaplan clearly balanced blue's many hits against much higher HP, and overshot: blue was the weakest weapon,
  exactly as the playtester had found by playing.

### 3.4 Weapons

- Red: a fan; only fully connects point-blank (point-blank boss kills about twice as fast as at range).
- Green: a straight beam; damage doesn't depend on distance.
- Blue: 1 / 3 / 5 lightning streams at power 1 / 2 / 3. **Lock-on:** a stream that touches an enemy stores
  that enemy as its target and steers to it. Sweeping across a boss locks all five streams; without that, the
  two outer power-3 streams never touch the boss. Each stream touching a target lands 2 hits per frame.

### 3.5 Boss kill times, the balance target

Total firing time to kill all five bosses at power 3, AJAX REV. rules, ship tracking the boss (MD, simulated):

| Mode | Total |
|---|---|
| Green rapid (bonus) | 38.3 s |
| Green focus | 47.7 s |
| Red focus (bonus), at range | 51.6 s |
| Blue focus (bonus), locked on | 61.5 s |
| Red rapid, at range | 63.8 s |
| Blue rapid, locked on | 74.6 s |
| (Red focus point-blank) | 26.5 s |

Original game for comparison: red 64 s at range / 32 s point-blank, green 48 s, blue 87 s locked / 118 s
without lock-on. The playtester's verdict: "about right on paper". The intended order is green first (safe and
strong), red second (best when risking point-blank), blue last on bosses (it wins on coverage instead).
**Re-measure on the arcade before tuning**: aim for this order, not these exact numbers.

### 3.6 Other facts

- Lives from items (+1 / +2), score extends at 70,000 then every 200,000, and +1 per loop. There is no
  1UP/10UP item (that's Zero Wing).
- The MD ROM contains no developer comments (assembly strips them). A full read-coverage sweep found only:
  the TRUXTON title logo (overseas consoles only), two never-seen middle frames of an armoured-pod sprite
  animation, and about 2 KB of sound data never played. See md/NOTES.md, "ROM coverage sweep".

---

## 4. How we measured (replicate on the arcade)

- **Simulator:** MD work used `md/tools/mdsim` (C core + Python): run frames, press buttons, peek/poke RAM, save
  states, screenshots, sound logs, and ROM read coverage. For the arcade, MAME's debugger plus Lua scripting
  is the obvious equivalent: script the inputs, read RAM each frame, and log.
- **Boss kill times:** start at each boss (training mode makes this easy, so build training early), hold the
  ship under the biggest-HP enemy each frame at a fixed distance, keep the player invincible by clearing the
  hit flag each frame, and time first hit to death. For blue, sweep 64 px left to right across the boss in the
  first 2 s so all streams lock.
- **HP survey:** record each spawned enemy's HP with each weapon and power level through every stage.
- **Rank:** read the rank variable each frame through a whole loop on each difficulty.
- Validate every measurement against the game's own damage counter. Counting hits instead of damage is
  exactly the mistake that made blue look strong.

---

## 5. Lessons specific to this project

- **Blue:** the playtester said for hours that blue was weakest; a hit-count measurement said it was strongest;
  he was right. Measure **time to kill**, with lock-on, on real bosses.
- **Sound effects** must keep their original timing even if the music tempo changes.
- **Track 1C** isn't unused: it's the launch music before stage 1. Don't call anything unused without
  hearing or seeing it.
- **Bombs after a restart:** buttons held through a restart carry into the new game. Ignore B until released.
- **Text in play:** title-screen font tiles aren't in VRAM during gameplay. The pause menu copies the glyphs
  into borrowed tiles and restores them afterwards.
- **Spare VRAM:** check that a gap is really unused. On MD, the space after the sprite table looked free but
  the sprite DMA fills it; the rank letters live in never-displayed window rows instead.
- **Crowded screens:** a subtitle on every menu clashed with the first menu row. Title only.

---

## 6. Open items as of handoff

- **Top speed** (MD trial builds made; playtester undecided): original 17 → 22 → 29 → 38 felt "a joke" at the
  top. Option 1 caps at 29 (later S chips give 5000); option 2 makes the last step 29 → 33. Setting:
  `SPEED_TOP`.
- Release: the playtester is writing the feature descriptions himself; the README and patcher deliberately
  carry no feature list.
- Backlog: a vertical (TATE) MD build; then the PC Engine Tatsujin (mainly so the weapon sound effects stop
  drowning out the music).

## 7. Arcade-specific questions to settle early

1. Which arcade ROM set and region (Tatsujin / Truxton), and how the playtester runs it (MAME, MiSTer).
2. How patches are delivered: IPS per ROM chip, a MAME romset, or a MiSTer `.mra`. Check whether the program
   ROMs are split into even/odd bytes and whether there is a checksum test at boot.
3. Free space for new code and data (the MD build used expansion ROM to 1 MB). The arcade board may have no
   spare ROM space without a bigger chip.
4. Inputs: the arcade has two buttons per player plus start. **Focus shot needs a button.** Options: a third
   button where the cabinet or MiSTer allows it, or a hold or tap scheme on the existing buttons. Ask the
   playtester before deciding.
5. Menus: there's no console-style title menu. Options could live behind a button code on the title, in the
   service/test menu, or in DIP-switch-style settings. Mock up first.
6. HUD: a vertical screen with a different HUD layout, so redo the rank display placement as a mock-up first.
