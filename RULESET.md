# Tatsujin Ajax Rev. — the ruleset

The design shared by every version (Mega Drive, arcade, PC Engine), and why each choice was made.
Platform specifics (addresses, hooks, measurements) live in each folder's `NOTES.md`.
Every change is a switch; the **ORIGINAL** rules option turns all of them off.

Status: **done** = in a release or approved build, **trial** = in a trial build awaiting the
playtester, **todo** = not started, **n/a** = not needed on that platform, **?** = open question.

## Controls and shot

| Rule | Design | Why | MD | Arcade | PCE |
|---|---|---|---|---|---|
| Layout | A focus shot, B bomb, C rapid shot | Modern focus/rapid split; same layout on every platform | done | trial (cab buttons 1/2/3) | todo |
| Focus shot (A) | Auto fire at rapid's rate; ship moves at a fixed slow speed 13 (the original start speed) whatever the speed level | Precise dodging without giving up speed chips | done | trial | todo |
| Rapid shot (C) | Auto fire every 5 frames, full speed | Nobody wants to mash; the arcade original repeats a held shot only every 25 frames | done (MD original) | trial | todo |
| Weapon bonus modes | +25% damage (one extra hit per 4) in one mode per weapon: red focus, green rapid, blue focus | DoDonPachi logic: spread wants a slow ship, a narrow shot a fast one; blue's lock-on makes speed matter less (playtester's call) | done | todo | todo |
| Bomb | Unchanged; repeats every 40 frames while held (arcade: 49) | | done | n/a | todo |

Rejected or off: blue -20% while focusing (built on a bad measurement), "speed down" (hold Down while
collecting S; focus replaced it), a last-life power boost.

## Ship and power-ups

| Rule | Design | Original | MD | Arcade | PCE |
|---|---|---|---|---|---|
| P chips per power level | 3 | 5 | done | trial | todo |
| Chip carriers | **in trial**. MD release: every other P-chip carrier drops nothing (with 3 chips per level that is about 6 carriers per level, slightly slower than the original's 5); MD trial: every carrier drops, with the useless-item rule below. Only P-chip carriers were ever halved | every time | release: halved; trial: every carrier | todo | todo |
| Chip stock once maxed | capped at 6; a chip at full stock gives the game's own 5000 bonus | uncapped | done | ? (the arcade keeps no stock: every chip after max already gives 5000) | todo |
| Starting speed | one level up (17) | 13 | done | trial | todo |
| Top speed | 29 (one level lower): 17 -> 22 -> 29, later S chips give the 5000 bonus. Original 38 felt like a joke; the softer 29 -> 33 step was tried and lost | 38 | done | todo | todo |
| Useless carrier items | become useful: S at top speed / P at full stock -> bomb, own-colour weapon -> P chip | 5000 bonus | trial (`SMART_DROPS`) | todo | todo |
| Bombs at start | 3 | 3 | done | n/a (already 3) | todo |
| Bomb blast | 54 frames | 48 | done | trial (arcade original 64 frames -> 72, the same +12.5%) | todo |
| Booster | the exhaust flame destroys weak enemies behind the ship and damages tougher ones | none | done | todo | todo |
| Bosses vs blue | 85% of their original HP against blue | 100% | done | todo (re-measure) | todo |

## Balance target

Measured as total firing time to kill all five bosses at full power, with the ship tracking the boss
(MD numbers in `md/NOTES.md`). The aim is the **order**, not the exact numbers, re-measured on each
platform: green first (safe and strong), red second (best when risking point-blank), blue last on
bosses (it wins on coverage instead). Measure time to kill with lock-on, never hit counts: a
hit-count measurement once made blue look strongest when it was the weakest.

## Hitbox

| Rule | Design | MD | Arcade | PCE |
|---|---|---|---|---|
| Size | 14 px disc (radius 7) centred on the ship | done | todo | todo |
| Marker | glowing core in the weapon's colour inside a "transparent dome" of rings with a black outline; HITBOX: HIDE hides the marker only | done | todo (redo art for the vertical screen) | todo |
| Banking | the dome narrows to an oval 14 -> 12 -> 10 px wide at slight / full bank; the core never changes | done | todo | todo |

## Front end and modes

| Feature | Design | MD | Arcade | PCE |
|---|---|---|---|---|
| Title subtitle | "AJAX REV." under the logo, title screen only (on every screen it clashed) | done | todo (no console title menu: mock up first) | todo |
| Title menu | GAME START / TRAINING / MUSIC / OPTIONS | done | ? (button code on the title, or test menu) | todo |
| Options | RULES (AJAX REV. / ORIGINAL), HITBOX (SHOW / HIDE), MUSIC TEMPO | done | todo | todo |
| Training | choose stage, respawn point (or boss), weapon, power, rules; hold A+B+C+Start 2 s to restart (countdown shown); B ignored after a restart until released | done | todo | todo |
| Pause menu | dimmed game, see-through text: RESUME (2, 1 countdown), MUSIC TEMPO, RESTART STAGE, TITLE (keeps options); nothing collides while paused | done | todo (the game has a DIP pause to build on) | todo |
| Rank on the HUD | ROUND / STAGE / RANK(nn), 01-24, under AJAX REV. rules | done | todo (mock up on the vertical HUD) | todo |
| Music player | every track named, ONE / ALL, through the game's own sound queue | done | todo | todo |
| Music tempo | 50HZ / 60HZ; skips 1 tick in 6, effects stay at 60 Hz | done | n/a (the board runs at 57.6 Hz, music at its own speed) | ? |

## Platform notes

- **MD**: 1 MB ROM (expanded); IPS + in-browser patcher (`docs/`).
- **Arcade**: MiSTer only. Forked Toaplan V1 core with a 512 KB program window; delivered as a
  `.mra` that patches the player's own `truxton.zip` in memory. Japanese region. The game has a boot
  ROM check and four hidden in-game checksums; the build recomputes them.
- **PC Engine**: planned; main extra goal is a music/effects balance so the weapon sounds stop
  drowning out the music.

## Release identity

Name **Tatsujin Ajax Rev.**; the ruleset shows as **AJAX REV.** in menus. The name may still change,
so each build keeps it in one setting. The playtester writes the feature descriptions; READMEs and
patchers carry no feature list.
