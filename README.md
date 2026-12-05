# Tatsujin Ajax Rev. (Mega Drive/Genesis)

An arrange of Toaplan's *Tatsujin* / *Truxton* for the Sega Mega Drive / Genesis.

![Title screen](docs/title.png)

## How to play

1. Open the **[patcher](https://yoaarond.github.io/Tatsujin-Ajax-Rev/)**.
2. Choose your ROM (see below). A `.zip` works too.
3. Save `tatsujin ajax rev.bin` and play it on hardware, a flash cart, MiSTer or an emulator.

Patching happens in your browser. Nothing is uploaded.

You can also apply `md/patch/tatsujin_ajax_rev.ips` with any IPS patcher. The result is a 1 MB ROM, CRC32 `A75D7145`.

## Supported ROM

| Release | File | CRC32 | Header checksum |
|---|---|---|---|
| World (JP/US, `GM G-4020  -00`, region `JU`) | Truxton (World).md | `5BD0882D` | `$8B5D` (valid) |

No ROM is included in this repo.

## Project Introduction

*Tatsujin* (*Truxton* in the West) is a landmark 1988 vertical shooting game from legendary STG house Toaplan.

The conventions are familiar for shooting games of the era: Your ship starts out positively crawling. Power-ups slowly trickle in and your ship becomes faster and gradually more powerful. When you die, it's all gone. This disheartening feeling of starting from zero late in the game is very, very real. Your hitbox is massive (you can take a death if a bullet goes too near the front of your wings in the arcade version, for example) and of course invisible. The only way to practice certain segments of the game is to get there and grind it out the old fashioned way. It's the toughest love there is in STGs. It's got a ton of charm, but it's a hard game to love today. If you didn't grow up on it, that ship may have already sailed. Until now... 

Tatsujin Ajax Rev. keeps everything there is to love about Tatsujin - the visuals, stages, enemies, bosses, and incredible music - but mixes in some modern shooting game conventions to make it just a touch more accessible. All while keeping an eye on maintaining a substantial challenge. The following features were implemented with these objectives in mind:

- **Focus and rapid shot:** Hold A for a more powerful(?) shot that slows the ship for threading bullets, or C for full movement speed rapid fire. 
- **Pick your speed:** Choose one of the original five ship speeds in Options. 
- **Faster power-ups:** 3 P chips per level instead of 5. Every chip carrier drops something useful.
- **A hitbox you can see:** ~60% smaller hitbox (depending on version) with a visual marker in your weapon's color.
- **Training mode:** Start at any stage, checkpoint or boss with any weapon and power level. Hold A+B+C+Start to restart instantly. Of course useful for practicing the original game as well.
- **Music player:** Listen to single tracks, or the soundtrack the whole way through. 
- **Pause menu:** Access options in game.
- **Real time rank display**
- **A handful of other gameplay tweaks and balances** 

Mega Drive Exclusive Features:
- **Music the way it was meant to be heard:** MD Tatsujin soundtrack was famously composed at 50hz. Thus, it sounds like it's on speed when you listen to it on an NTSC system. Choose 50hz or 60hz in the menu, even on the fly in game.  

PC Engine Exclusive Features:
- **Improved audio mix:** The soundtrack was hilariously and painfully broken in the PC Engine version of Tatsujin. In practice, the sound effects and music battle for airtime on the audio channels, with sound effects often winning. If you'll allow me to say so, it's unpleasant and obnoxious. I dare you to use green in this version at all. The music takes priority in Ajax Rev. 

Set **RULES: ORIGINAL** in Options to turn every Ajax Rev. gameplay change off and go back to original MD mode.

<details>

## Controls

| Button | Action |
|---|---|
| A | Focus shot (slow, precise movement) |
| B | Bomb |
| C | Rapid shot (full speed movement) |
| Start | Pause menu |
| A+B+C+Start (hold 2s) | Restart (Training only) |

### Shooting
- A = focus shot: auto fire at rapid's rate, but the ship moves at a fixed slow speed regardless of your speed setting. Not unlike DDP or Mushi or scores of other modernish STGs.
- C = rapid shot: auto fire at full movement speed.
- Weapon damage bonuses? Play to find out what works.
- Bombs are slightly more destructive than normal.

### Ship and power-ups
- **SHIP SPEED** in Options: levels 1-5 (the original's five speeds, default 3). Speed chips become 5000-point items.
- 3 P chips per power level (was 5).
- Try to worry slightly less about enemies coming up from the bottom of the screen. 

### Hitbox
- 14 px disc
- Marker: a glowing core in your weapon's color which narrows as the ship banks. **HITBOX: HIDE** turns the marker off.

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
- kyledlester for beta testing, all the shmup labbing, and support :flex emoji:
- Andy at Mercy for the Tatsujin inspired work

## Note on AI usage

Many, many hours were spent on planning, sprite work, research, play testing, and poring over Assembly during this project. The majority of the work of reverse engineering the game and writing the 68000 patch code was done with the assistance of AI tooling. Every balance, tweak, and adjustment was informed by hundreds of hours of playing the various versions of Tatsujin (and countless other STGs) over decades, experience which no AI could ever reproduce. Further, every build of the game was play tested by me, often to completion, and every code change was made at my direction. Finally, if it matters, in real life, my career is in software engineering. :) 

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
