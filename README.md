# Tatsujin Ajax Rev. (Mega Drive/Genesis)

An arrange of Toaplan's *Tatsujin* / *Truxton* for the Sega Mega Drive / Genesis.

![Title screen](docs/title.png)

## How to play

1. Open the **[patcher](https://yoaarond.github.io/Tatsujin-Ajax-Rev/)**.
2. Choose your ROM (see below). A `.zip` works too.
3. Save `tatsujin ajax rev.bin` and play it on hardware, a flash cart, MiSTer or an emulator.

Patching happens in your browser. Nothing is uploaded.

You can also apply `md/patch/tatsujin_ajax_rev.ips` with any IPS patcher. The result is a 1 MB ROM, CRC32 `F8C15FA5`.

## Supported ROM

| Release | File | CRC32 | Header checksum |
|---|---|---|---|
| World (JP/US, `GM G-4020  -00`, region `JU`) | Truxton (World).md | `5BD0882D` | `$8B5D` (valid) |

No ROM is included in this repo.

## Why play it

*Tatsujin* (*Truxton* in the West) is a landmark 1988 vertical shooting game from legendary STG house Toaplan. It's got a ton of charm, but it's a hard game to love today. The various versions of the game all bring something a bit different to the table, none more so than the Mega Drive version.

Your ship starts out crawling, power-ups trickle in, and when you die, it's all gone. Your hitbox is massive and of course invisible. The only way to practice certain segments of the game is to grind it out the old-fashioned way.

Ajax Rev. keeps the stages, enemies and music but adds the following:

- **Focus and rapid shot.** Hold A for a focused shot that slows the ship for threading through bullets, or C for full-speed rapid fire. Each weapon does extra damage in the mode that suits it.
- **Pick your speed.** Choose one of the original five ship speeds in Options.
- **Faster power-ups.** 3 P chips per level instead of 5, and every chip carrier drops something useful.
- **A hitbox you can see.** A much smaller hitbox (a 14 px disc; the original is 22 px wide) with a visual marker in your weapon's color.
- **Music the way it was meant to be heard.** The MD Tatsujin soundtrack was famously composed at 50 Hz, so it sounds like it's on speed on an NTSC system. Choose 50 Hz or 60 Hz in the menu, even on the fly.
- **Training mode.** Start at any stage, checkpoint or boss with any weapon and power level. Hold A+B+C+Start to restart instantly.
- **Pause menu, music player and real time rank display.**
- **A handful of other gameplay tweaks and balances.** 

Set **RULES: ORIGINAL** in Options to turn every Ajax Rev. gameplay change off and go back to original MD mode.

<details>
<summary><b>Controls and full list of changes</b></summary>

## Controls

| Button | Action |
|---|---|
| A | Focus shot (slow, precise movement) |
| B | Bomb |
| C | Rapid shot (full speed movement) |
| Start | Pause menu |
| A+B+C+Start (hold 2 s) | Restart (Training only) |

### Shooting
- A = focus shot: auto fire at rapid's rate, but the ship moves at a fixed slow speed regardless of your speed setting. Not unlike DDP or Mushi or scores of other modernish STGs.
- C = rapid shot: auto fire at full movement speed.
- Weapon damage bonuses (+25%): red and blue in focus, green in rapid.
- Bosses have 85% of their HP against blue, so the lock-on laser stays worth taking.
- Bombs are slightly more destructive: the blast lasts 54 frames instead of 48.

### Ship and power-ups
- **SHIP SPEED** in Options: levels 1-5 (the original's five speeds, default 3). Speed chips become 5000-point items.
- 3 P chips per power level (was 5).
- Every P-chip carrier drops something: 3 in 5 drop a P chip, the rest a speed chip.
- A weapon item of your current color turns into a P chip while you still need one.
- The booster flame burns small enemies behind the ship and damages tougher ones, so you can worry slightly less about enemies coming up from the bottom of the screen.

### Hitbox
- 14 px disc in the center of the ship.
- Marker: a glowing core in your weapon's color inside a see-through dome that narrows as the ship banks. **HITBOX: HIDE** turns the marker off.

### Menus and modes
- Title menu: GAME START / TRAINING / MUSIC / OPTIONS.
- Options: RULES (AJAX REV. / ORIGINAL), HITBOX, SHIP SPEED, MUSIC TEMPO.
- Training: choose stage, checkpoint or boss, weapon, power and rules.
- Pause menu: resume with a countdown, music tempo, restart stage, back to title. Nothing can hit you while paused.
- HUD shows ROUND / STAGE / RANK, so you can see the game's hidden difficulty climb (01-24).
- Music player with every track named, single or all.
- Music tempo: 50 Hz or 60 Hz.

</details>

## Changelog

**v1.0** (2026-12-01): first release.

## Credits

- Original game: Toaplan, 1988. Mega Drive version: Sega, 1989.
- kyledlester for beta testing and support 💪
- Andy at Mercy for the Tatsujin inspired work

## Building from source

The Mega Drive version lives in `md/`, the arcade version in `arcade/`, the PC Engine version in `pce/`. The shared design is `RULESET.md`; the browser patcher is `docs/`.

`python3 md/build_patch.py "Truxton (World).md" out.bin md/patch/tatsujin_ajax_rev.ips` builds the ROM and the IPS.
Every setting sits at the top of `md/build_patch.py`, and every hook lists the original bytes it expects.
`md/NOTES.md` has the reverse-engineering notes.

- `md/tools/make_patcher.py` + `md/tools/patcher_template.html`: build `docs/index.html`, the in-browser patcher (`python3 md/tools/make_patcher.py "Truxton (World).md"`). It checks the input CRC, applies the embedded IPS, grows the ROM to 1 MB and verifies the output CRC; .zip input works.
- `md/tools/dis68k.py`: 68000 linear-sweep disassembler (`python3 md/tools/dis68k.py rom start end`)
- `md/tools/gg.py`: Genesis Game Genie decoder
- `md/tools/render_frames.py`: sprite renderer
- `md/tools/mdsim`: the Mega Drive simulator used for testing

Some tools carried over from [Toki-Going-Ape-Spit-Redux](https://github.com/YoAaronD/Toki-Going-Ape-Spit-Redux).
