# Tatsujin Ajax Rev. — the ruleset

The design shared by every version (Mega Drive, arcade, PC Engine), and why each choice was made.
Platform specifics (addresses, hooks, measurements) live in each folder's `NOTES.md`.
Every change is a switch; the **ORIGINAL** rules option turns all of them off.

Status: **done** = in a release or approved build, **trial** = in a trial build awaiting the
playtester, **todo** = not started, **n/a** = not needed on that platform, **?** = open question.

## Controls and shot

| Rule | Design | Why | MD | Arcade | PCE |
|---|---|---|---|---|---|
| Layout | A focus shot, B bomb, C rapid shot | Modern focus/rapid split; same layout on every platform | done | trial (cab buttons 1/2/3) | done (b33) (III / II / I; 3-button via Select, 6-button via III) |
| Focus shot (A) | Auto fire at rapid's rate; ship moves at a fixed slow speed 13 (the original start speed) whatever the speed level | Precise dodging without giving up speed chips | done | trial | done (b33) (speed level 0) |
| Rapid shot (C) | Auto fire every 5 frames, full speed | Nobody wants to mash; the arcade original repeats a held shot only every 25 frames | done (MD original) | trial | done (b33) (PCE original) |
| Focus over rapid | A focuses even while C is held (hold C all the time, tap A to focus, as in modern STGs): slow speed and the focus bonuses apply; original Ajax Rev. v1.0: C held wins | done (approved 2026-12-03) | done: A is read before C, so A focuses while C is held (as since trial 1) | todo |
| Weapon bonus modes | +25% damage (one extra hit per 4) in one mode per weapon: red focus, green rapid, blue focus | DoDonPachi logic: spread wants a slow ship, a narrow shot a fast one; blue's lock-on makes speed matter less (playtester's call) | done | trial: +35% in the bonus mode, and +10% on every other shot (playtester: arcade big enemies too tough) | done (b33) |
| Bomb | Unchanged; repeats every 40 frames while held (arcade: 49) |  | done | n/a | n/a (repeats when the blast ends: 84 frames, 94 with the longer blast) |

Rejected or off: blue -20% while focusing (built on a bad measurement), "speed down" (hold Down while
collecting S; focus replaced it), a last-life power boost.

## Ship and power-ups

| Rule | Design | Original | MD | Arcade | PCE |
|---|---|---|---|---|---|
| P chips per power level | 3 | 5 | done | trial | done (b33) |
| Chip carriers | 3 of every 5 P-chip carriers drop a P chip (about 5 carriers per level, the original's pace); the other 2 drop a speed chip, so no carrier is empty. Other carriers unchanged | every time | done | trial | done (b33) (P,S,P,P,S) |
| Chip stock once maxed | uncapped, as in the original (a cap of 6 with a 5000 bonus at full was tried; the playtester saw no reason to cap). The HUD shows up to 10 | uncapped | done | n/a (no stock in the arcade original: chips after max give 5000) | n/a (PCE: chips after max give 5000) |
| Ship speed | chosen in Options (SHIP SPEED 1-5 = the original's five levels 13/17/22/29/38, default 3 = 22); the ship stays at that speed all game, and every S chip is a 5000 point item | 13, rising with S chips | done | trial: fixed, OPTIONS SHIP SPEED 1-5 (default 3 = 22); S chips = 5000 | done (b33) (SHIP SPEED 1-5 in Options, default 3 = 22) |
| Top speed | replaced by the SHIP SPEED option (a fixed 29 cap was tried first and approved, then superseded) | 38 | done (via SHIP SPEED) | trial (via ship speed) | done (b33) (via ship speed) |
| Useless carrier items | a weapon item of your own colour becomes a P chip while a P chip is still usable; otherwise the game's 5000 bonus. (Turning useless S and P chips into bombs was tried: far too many bombs) | 5000 bonus | done | trial | done (b33) |
| Bombs at start | 3 | 3 | done | n/a (already 3) | n/a (already 3) |
| Bomb blast | 54 frames | 48 | done | trial (arcade original 64 frames -> 72, the same +12.5%) | done (b33) (PCE 79 -> 89 frames) |
| Bomb coverage (arcade request) | the blast hits everything on screen with its normal damage; invincible from launch to the end; all enemy bullets cancelled for the whole bomb | arcade: blast area only; invincible for the first 24 frames | ? | trial (items can still be picked up during the bomb) | done (b33) (b27: invincible from the press to the end of the 89-frame bomb via the no-death contact path, hitbox and item pickups stay on; whole screen, bullets cleared every frame) |
| Booster | the exhaust flame destroys weak enemies behind the ship and damages tougher ones | none | done | trial: flame = the long flame graphic, every frame (13-21 px behind; the drawn flame still flickers long/short); 6 px wide (core + 1 px each side); rammers whose centre is 8+ px behind: small ones and big ones up to base HP 128 die, tougher ones 1 hit / 3 frames; ground targets untouched | done (b33) (HP <= 35 killed, tougher -1 HP / 3 frames) |
| Bosses vs blue | 85% of their original HP against blue | 100% | done | trial: 60% (measured blue focus 84 s < red rapid 91 s < blue rapid 108 s, the MD order) | done (b33) (as +17.6% blue damage during the boss music) |

## Balance target

Measured as total firing time to kill all five bosses at full power, with the ship tracking the boss
(MD numbers in `md/NOTES.md`). The aim is the **order**, not the exact numbers, re-measured on each
platform: green first (safe and strong), red second (best when risking point-blank), blue last on
bosses (it wins on coverage instead). Measure time to kill with lock-on, never hit counts: a
hit-count measurement once made blue look strongest when it was the weakest.

## Hitbox

| Rule | Design | MD | Arcade | PCE |
|---|---|---|---|---|
| Size | 14 px disc (radius 7) centred on the ship | done | trial | done (b33) (10 px, same centre as the original box, 2 px below its middle; matches the marker's white ring) |
| Marker | glowing core in the weapon's colour inside a "transparent dome" of rings with a black outline; HITBOX: HIDE hides the marker only | done | trial | done (b33) (playtester's round 10 px marker in the ship's palette; the hitbox is its white ring and inside) |
| Banking | the dome narrows to an oval 14 -> 12 -> 10 px wide at slight / full bank; the core never changes | done | off (trial 31, playtester: undecided, a hitbox that never changes shape for now). The trial 5-30 version is kept in build_patch.py: BANKING=1 builds it (14 -> 12 -> 10 px oval, marker follows) | dropped (b30 trialled an 8 px oval while banked; the playtester prefers a hitbox that never changes shape) |

## Front end and modes

| Feature | Design | MD | Arcade | PCE |
|---|---|---|---|---|
| Title subtitle | "AJAX REV." under the logo, title screen only (on every screen it clashed) | done | trial: "AJAX REV." tucked under the logo's right edge on every title logo (attract title, push-start screen), both rules | done (b33) (blue, letter-spaced, centred under the logo) |
| Title menu | GAME START / TRAINING / MUSIC / OPTIONS | done | trial: 1P Start on the push-start screen (credit in) opens GAME START / TRAINING / MUSIC / OPTIONS; A or Start confirms, B goes back a page (B on the first page closes the menu); while the menu is up the attract demo stays off (title only) | done (b33) AJAX REV. centred under the logo, 2x2 grid, TAITO logo kept; I / Run confirm, II back |
| Options | RULES (AJAX REV. / ORIGINAL), HITBOX (SHOW / HIDE), SHIP SPEED (1-5), MUSIC TEMPO; the copyright lines hide while Options is open | done | trial: RULES (AJAX REV. / ORIGINAL), HITBOX (SHOW / HIDE), SHIP SPEED (1-5, default 3); left/right or A changes; kept until power-off. No MUSIC TEMPO (n/a) | done (b33) LEVEL, EXTEND (from the hidden options screen), RULES, HITBOX, SHIP SPEED; no MUSIC TEMPO, no RAPID |
| Score table (arcade request) | separate tables for AJAX REV. and ORIGINAL; the AJAX REV. one is unmistakable even cropped: purple backdrop, pink headers, cyan ranks, "AJAX REV." in the bomb green, two bomb blast frames as a dimmed X behind the table | ? | trial | todo |
| Training | choose stage, respawn point (or boss), weapon, power, rules; hold A+B+C+Start 2 s to restart (countdown shown); B ignored after a restart until released | done | trial: TRAINING on the title menu (uses a credit): STAGE 1-5 (starts like a respawn: no launcher ship, no BRAVE MAN), POINT (the respawn points from the game's rewind table, 9/11/9/8/12, last = BOSS), WEAPON, POWER, RULES, START; score 0, never enters the table or the HUD high score, TRAINING on the HUD, game over or the end of loop 1 -> title (no continue, name entry or loop 2); hold A+B+C+Start 2 s to restart (RESTART 2 / 1 shown, no credit), B ignored after it until released | done (b33) stage, point (7/9/9/7/8, last = BOSS), weapon, power, rules; I or Run starts; hold I+II+Run 2 s to restart (countdown) |
| Pause menu | dimmed game, see-through text: RESUME (2, 1 countdown), MUSIC TEMPO, RESTART STAGE, TITLE (keeps options); nothing collides while paused | done | trial: RESUME (2, 1 countdown) / RESTART / TITLE (all sound off); RESTART goes back to the training point, or in a normal game to the start of the current stage as a training game (score 0, not recorded); nothing collides while paused. ORIGINAL: plain pause | done (b33) RESUME / RESTART STAGE / TITLE (no MUSIC TEMPO), selected orange, no arrow; ORIGINAL keeps the plain pause |
| Rank on the HUD | ROUND / STAGE / RANK(nn), 01-24, under AJAX REV. rules | done | trial: top right, "1-3" (round-stage) over "RANK nn" (the game's rank $81D22, 00-24), AJAX REV. only, during play only | dropped: rank is fixed per stage on PCE (4 x difficulty + stage + 1), so a counter adds little; its HUD redraw was linked to sprite corruption in Beetle |
| Training speed | Training gets a SPEED row under POWER (starts at the Options SHIP SPEED, applies to that training run only; shows '-' and is skipped under ORIGINAL rules, which use the original's speed). The EXIT row is gone: B backs out | done (approved 2026-12-03) | trial: SPEED row under POWER (starts at SHIP SPEED, this training run only; '-' and skipped by the cursor under ORIGINAL). The arcade training page never had an EXIT row | todo |
| Start sound | Picking the difficulty (Ajax rules, Training included) plays the power-level-up sound, and the black screen before launch is held 40 frames longer so it plays out | done (approved 2026-12-04) | n/a (playtester: not needed on the arcade, which has no difficulty screen) | todo |
| Values with Left/Right | Left/Right change values; Start/A/C only act (Options rows, pause TEMPO, music MODE/TEMPO). Training: confirm on any row starts | done (approved 2026-12-04) | trial: Left/Right change values; A/Start only act (Options: EXIT; music: TRACK/PLAY/STOP/EXIT, MODE does nothing). Training: Start on any row starts, A only on the START row (playtester) | todo |
| Music player modes | Changing MODE/TEMPO never restarts the track; ONE -> ALL moves on when the current pass ends | done (approved 2026-12-04) | trial: changing MODE never restarts the track; the frame count runs in ONE too (looping tracks wind back one loop at the ALL length), so ONE -> ALL moves on when the current pass ends | todo |
| Music player names | Official names (Toaplan Game Music Scene One / PC Engine pack), album order: BRAVE MAN, FAR AWAY, SALLY, HOPE, FRIEND, UNKNOWN, CRISIS, RECOLLECTION, DOWN FALL, AGAIN; MD adds MISS last (no official name) | trial (playtester verifying by ear) | done | todo |
| Music player switching | Picking another track (or the same one) while music plays stops the old one first, so the new pick always plays and copies never overlap | done (approved 2026-12-04) | done: every pick sends all-sound-off ($FE) first, then the track (trial 22) | todo |
| Menu buttons | Sega standard: A or C (pressed on its own) confirm like Start, B goes back a screen; in the pause menu B resumes (the bomb is ignored until B is released). The difficulty screen takes A or C too, and B on its own goes back (to the title menu or Training); the ending code still works. Title screen and continue screen stay Start only (original) | done (approved 2026-12-03) | trial (arcade convention, playtester): button 1 (A) or Start confirms, button 2 (B) goes back; C is not a menu button. Pause: B resumes and is no bomb until released | todo |
| Music player | every track named, ONE / ALL, through the game's own sound queue | done | trial: TRACK by official name, album order (BRAVE MAN flowing into Far Away, SALLY, HOPE, FRIEND, UNKNOWN, CRISIS, RECOLLECTION, DOWN FALL, AGAIN), MODE ONE / ALL, PLAY, STOP, EXIT; ALL moves on after 2 loops (jingles: end + 1.5 s); B or EXIT stops the music; the title/demo cycle behind the menu stays silent while the page is open | done (b33) (10 tracks, PLAYING line) |
| Music tempo | 50HZ / 60HZ; skips 1 tick in 6, effects stay at 60 Hz | done | n/a (the board runs at 57.6 Hz, music at its own speed) | n/a (PCE was 60 Hz only; the music was written for 60 Hz) |

## Platform notes

- **MD**: 1 MB ROM (expanded); IPS + in-browser patcher (`docs/`).
- **Arcade**: MiSTer only. Forked Toaplan V1 core with a 512 KB program window; delivered as a
  `.mra` that patches the player's own `truxton.zip` in memory. Japanese region. The game has a boot
  ROM check and four hidden in-game checksums; the build recomputes them.
- **PC Engine**: planned; main extra goal is a music/effects balance so the weapon sounds stop
  drowning out the music.

## Release identity

Name **Tatsujin Ajax Rev.**; the ruleset shows as **AJAX REV.** in menus. The name may still change,
so each build keeps it in one setting. The playtester writes the feature descriptions (the README's "Why play it" and change list);
patchers carry no feature list.
