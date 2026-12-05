# PC Engine reverse-engineering notes

Addresses are `bank:logical`. Physical ROM offset = bank * $2000 + (logical & $1FFF).

## ROM
- `Tatsujin (Japan) (En).pce`, 512 KB ($80000), no copier header, CRC32 `A6088275`, SHA-1 `dda768075fbf8c0624e2c1f217b1092513b1c942`.
  Taito 1992, licensed from Toaplan. English text.
- Reset vector $E000 (bank 0 at MPR7). IRQ1 (VDC) $E0A9, IRQ2/timer/NMI all $E07F (RTI): the timer is unused,
  so the sound driver runs from vblank.
- Blank runs (physical offsets), not yet proven unused: $1367E-$137FF (386 x $FF) and $13EFE-$13FFF (258)
  in bank 9 (= $767E / $7EFE while the sound driver runs), $0BDDE-$0BFFF (546, bank 5), $1D6E0-$1DFFF
  (2336, bank $0E), and many $00/$FF runs in banks $30-$3F.

## Memory map in play
- MPR0 $FF (I/O), MPR1 $F8 (RAM, zero page $2000, stack $2100), MPR7 bank 0 (fixed).
- `$E2CB`: maps banks A..A+4 into MPR2-MPR6 ($4000-$DFFF), A stored in $04. Sound driver uses A = 8
  (banks 8-12 at $4000-$DFFF).

## Vblank handler $E0A9
- Raster IRQ path $E080. Joypad read at $E0F0: $05 = held (high nibble directions, low nibble buttons),
  $0F = newly pressed. Run+Select = soft reset ($E132).
- `$E310` (bank 8 mapped): posts the frame's queued effect ($7B, $FF = none) to the driver, then runs the driver.
- `$A2` bit 7: built-in CPU meter (sets BG colour 0 at a raster line). Debug leftover.

## Sound
- **PlaySound `$E2ED`** (fixed bank, A = id): id < $10 = music, sent at once to the driver.
  Effects (id >= $10): the lowest id requested this frame wins and waits in `$7B` until vblank.
  `$E2DC` = stop all sound.
- Driver in bank 8. `$4CFD` request: music -> `$B8`, effects -> ring `$B9-$BC` (4 slots). `$4D61` takes one
  request per frame. `$4E01` = per-frame update.
- Sound table `$5223` (bank 8): 2 bytes per id -> list of 3-byte entries (track, data ptr), ended by a byte >= $80.
  Data pointers may be in bank 9 ($6000-$7FFF).
- 12 tracks: 0-5 music, 6-11 effects. Track n and track n+6 share PSG channel n. `$515F` = channel bit per track.
  `$BD` = active music tracks (bit 7 = "now updating effect tracks"), `$BE` = active effect tracks.
  While an effect track is on, the music track of that channel keeps running silently (shadow volume
  `$36B7,X`, shadow frequency `$3699,X*2`) and is restored when the effect ends (`$5103`).
- `$36C2` = $FF blocks new effects (set by a music command, e.g. during the launch jingle).
- Track data: notes $00-$53, $54 = rest, $60-$7F = noise (`$0807` = $80 | n&$1F), $80-$BF = length from table
  `$5277` (0,1,2,3,4,6,8,12,16,24,32,48,64,96,128,192 frames), $C0-$EF set balance/flags, $F0-$FF commands
  (table `$4FCD`): F0 envelope, F1 waveform, **F2 volume attenuation (`$3669,X`; volume = envelope - nn)**,
  F3 transpose, F4/F5 loop count/loop back, F6/F7 call/return, F8 jump, F9 fine tune, FB/FC hold flags, FF end of track.
- When an effect starts, its tracks' attenuation is zeroed (`$4DA6`) and the PSG main volume set to $FF.
- Ids: $01-$0A music (6 tracks each). Effects $10-$29: almost all use tracks 10+11 (PSG channels 4 and 5);
  $1E/$21/$26/$27 track 11 only, $24/$25 track 10 only, $23/$28/$29 all six effect tracks.

### Why the music gets drowned out (measured in pcesim, stage 1, 40 s holding fire)
- Shot = effect **$1F**, requested every 5 frames. Two layers: tone on channel 4 (`9:7415`, `F2 04`, 8 frames)
  and noise on channel 5 (`9:7427`, `F2 07`, 9 frames). Each new shot restarts them, so channels 4 and 5 are
  held by effects about 75% of the time (1822 and 1862 of 2400 frames) while firing.
- Effect volume on those channels: about 25-27 (tone) and 22-24 (noise) out of 31. Music channels run at about 21.
- Stage 1 music layout: channels 0-2 melody/harmony (290-660 Hz), channel 3 bass, channel 4 drums (noise) plus
  fills, channel 5 fills and some noise. The shot never takes the melody or bass; it is too loud and it mutes
  the drums.
- Weapons: `$59` = weapon (0 red `1:5CFD`, 1 green `1:5D87`, 2 blue `1:5E5D`, dispatch `1:58AF`), `$5D` = power level.
  Shot sounds: red $1F, green $20, blue $1D when the beam starts plus $1E (track 11) requested every frame while
  it is held, so blue holds channel 5 constantly (vol ~25).
- **Green $20** (list `9:7438`): track 10 `9:743E` = F2 03, envelope $0B, a 16-frame descending zap; track 11
  `9:7458` = F2 06, transpose -8, detune, then jumps into track 10's data (a detuned copy). Restarted every
  5 frames, so only its first 5 frames (one buzzing note) are heard. Measured 27.7 / 24.6 of 31, holding
  channels 4 and 5 for 89% of the time. Loudest effect in the game.
- Other effects: $19 (hits/explosions, tracks 10+11), $21 (track 11). Death/big effects ($23, $28, $29) take
  all six channels.

### Music priority (MUSIC_PRIORITY, in trials E/F)
- Every song (ids 1-10) puts melody/harmony on channels 0-2, bass on 3, and the drum kit on 4 and 5
  (ch4: snare noise $15 decaying, kick 130->92 Hz sweep, hat noise $1C; ch5: tom 207->146 Hz sweep, hat
  noise $17). So any effect on 4/5 cuts drums; moving effects to one channel is not enough.
- Hook `8:4DC4` (effect start, X = track, A = channel bit) -> gate `9:7F00`: on channels 4/5 the effect only
  takes the channel if the music track there is off or at volume 0 (`$36B7,c`); otherwise its bit stays clear.
- Hook `8:4F40` (note on, both passes) -> keyon `9:7F27`: on a music note for channel 4/5 with an effect
  active, clear the effect (`$BE`, `$36BE`) and reload the music waveform (`$36B1,c` via `$5026`); the note
  then writes frequency, volume and balance as usual.
- Measured (stage 1, green full power, 1650 frames): music frames on ch4/5 lost to effects 822 (orig) ->
  440 (trial D) -> 0. Explosions $19 still heard 9/9, hits $21 17/21, shots mostly drop to the gaps.
- New code lives in `9:7F00-7F47` (padding $FF before; the driver always maps bank 9 at $6000).

- Playtester on E/F: the partial explosions sound weird. Gap-filling is dropped (MUSIC_PRIORITY = False).
- CORRECTION: an earlier per-song test (requesting songs from the title screen) counted the attract demo's
  effects as music and reported channels 4/5 sounding ~70%. Clean re-measure (effects blocked with `$36C2`=$FF):
  ch4 sounds 5-23% and ch5 5-23% of frames depending on the song; ch5 hits almost always land on the same
  frame as a ch4 hit (layered). Only songs 1, 3, 7 have ch5 hits alone (~10% of frames). In stage 1 play:
  ch4 37%, ch5 13%, all ch5 frames overlapping ch4.
- So merging the drums onto channel 4 (newest hit wins) would lose the layered ch5 hits (same as muting ch5,
  trial G) but keep the solo ch5 hits in songs 1, 3, 7 - a small improvement over G, with channel 5 free for
  effects. Not built yet.
- Channel timeline chart: stage 1 not firing vs holding green (original): ch0-3 untouched, ch4/5 100% effect.

### Effects channel (EFFECTS_ON_CH5, EFFECT_PRIORITY, MUTE_MUSIC_CH5; trials G/H)
- Effect lists $10-$22 are tracks [10, 11] except $1E/$21 [11] and $24/$25 [10]; $23/$28/$29 use all six.
  Small effects now play their track-11 layer only (list pointer +3), $24/$25 moved to track 11. Six-channel
  effects unchanged.
- Priority hook `8:4D8A` -> `9:7F50`: a new effect (id >= $10) is refused while a channel-5 effect with a higher
  priority plays (`$36F0` = priority of the current one; table at `9:7F82`, ids $10-$29). Shots 1, hit 2,
  others 3, six-channel 4. Original game: every explosion was cut off by the next shot (shots every 5 frames).
- Mute hook `8:4E82` -> `9:7F72` (G only): music track 5 always computes volume 0.
- Measured (stage 1, 1650 frames): channel-4 music lost 600/663 -> 0; explosions now finish unless another
  explosion replaces them; 65 (red) / 121 (green) shot sounds refused while an explosion plays.
- Free RAM: `$36C4-$3FFF` is never written after the boot clear.
- Game-level filter `$E2ED` still keeps only the lowest id per frame, so a shot ($1F/$20) beats a hit ($21)
  in the same frame. Possible follow-up.

### Music first (MUSIC_FIRST; trial I)
- Playtester decision (2026-12-02): give full priority to music; the PCE can't fit the effects without hurting it.
- In the priority hook: an effect (id >= $10) is refused while any music track is on (`$BD & $3F`). A music
  request clears `$BE`/`$36BE`, so a song never starts under the tail of an effect (death $28 overlapped the
  respawn music by 46 frames before this).
- Effects still play while the music is stopped: death ($28/$29) and the explosions around it.
- Measured (50 s with deaths): 0 music frames covered by effects.

### How other PC Engine shooters do it (measured in pcesim, holding fire vs not, same inputs)
- Soldier Blade (USA, Hudson 1992): channel 4 is the weapon channel (shot on it ~80% of frames while firing,
  replacing a low sustained music part); drums are PCM samples on channel 5 (DDA, never touched); channels 0-3
  untouched (explosions borrow 1/2 briefly). Shot volume ~21 vs music ~23.
- Gunhed (Japan, Compile 1989): the regular shot is silent. Kills play PCM explosion samples on channel 2
  (flag `$203C` = 3 while playing) for short bursts; drums are PCM samples on channel 4. Its music slows under
  CPU load (tied to the game frame).
- Common pattern: effects confined to one designated channel, quieter than or level with the music, drums as
  samples on a channel effects leave alone. Tatsujin puts every effect on both drum channels, louder than music.
- pcesim fixes from this: 384 KB (3 Mbit) bank mapping; VDC status flags only set for enabled interrupts
  (Soldier Blade hung otherwise).
- **Decision (2026-12-02): Gunhed approach = trial J is the default.**
- Trial J (Gunhed style): SILENT_SHOTS (shot ids priority 0 = never play), other effects on channel 5 only, whole,
  with priority; music's channel-5 part plays when no effect. CRC32 `11B200B5`. Measured: ch4 music lost 0;
  ch5 effects 40% of frames in a busy stage-1 stretch.

## Player
- `$54` lives. `$56` bombs (refilled from `$4B` on respawn). `$57` = respawn grace: the collision test
  `1:4AEB` skips the death while it is nonzero (poke `$57` = 1 for invincible test runs).
- Death: `1:4B19` stops all sound, sets player sprite `$2200` = $32, `$2230` = $68. Respawn `1:57F9`.
- Button II = shot (auto repeat every 5 frames when held), I = bomb. Pad: `$05` held, `$0F` new (low nibble
  I=1, II=2, Select=4, Run=8; high nibble directions). Select is only read on the title ($EA37) and for the
  soft reset (Select pressed while Run held, `$E126`).
- Controls decided: focus / bomb / rapid from left to right = III / II / I. 3-button pads (Avenue Pad 3 switch
  on SEL) give III as Select; 6-button pads (Avenue Pad 6) report III on the extra read. Support both; the
  soft reset must not fire from focus. Playtester tests on real hardware (EverDrive, 3- and 6-button pads).

## Controls (NEW_CONTROLS; trial K)
- MiSTer: [TODO: playtester to fill in - button III needs the core's 6-button pad option on (or map a button to Select)]
- Pad routine `0:E0F0` -> new code `0:FF20` (in the $FF padding before the vectors) with helpers at `0:E0F3`
  (the rest of the old routine). Two read cycles per frame (each with a CLR pulse); a cycle whose directions read
  0000 is the Avenue Pad 6 extended read (III-VI in the low nibble, active low).
- Physical -> game: I (rapid) -> game II (shot, the original's held auto fire every 5 frames); II -> game I (bomb);
  III or Select -> game II plus focus flag `$36F1`. Select and Run still reach the game (title uses Select).
- Focus speed hook `1:58CD` (ORA $5E / TAY) -> `0:E117`: with focus held the velocity index ignores `$5E`, so the
  ship moves at speed level 0. Speed tables `1:59A5` (X) and `1:5A65` (Y), 16 entries x 2 bytes per level,
  level = `$5E` / $20 (0-5): Y speeds 512 640 819 1170 1575 1890 (1/256 px), the MD 13/17/22/29/38 ladder.
- Soft reset: original fired on a Select tap while Run held (`$E126`). Now Run + Select must be held 60 frames.
- Not yet: weapon bonus modes, bomb repeat timing check.
- pcesim: 6-button pad (`pad_type(6)`, buttons '3'-'6'); D-pad bits fixed (were scrambled: R and L swapped with
  D); save states now refuse to load into a different build. Earlier random-movement tests used the scrambled
  directions (no effect on the sound results).

## Items, power, speed, bombs
- Pickup handlers (bank 2, called when the ship touches an item object; object's collect routine in
  `$22C0/$22F0`): 1UP `7108` (INC $54 twice) / `70C8`, S chip `714A` ($5E += $20 until $80, then 5000),
  bomb `7193` (INC $56), P chip `71F9` (`$55` chips 0-4, 5th = `$5D` power +1, max 2; at max = 5000),
  weapon `72CD` (`$27A0` = colour 0 red / 1 green / 2 blue; own colour = 5000 `72E4`, else `$59` = colour).
- Item spawn `2:703F`: the carrier's `$2BC0,X` indexes the word table `2:7072` (fixed per carrier in the stage
  data): S, P*, P*, blue, green, bomb, P*, S, red, P*, S, P*, red, P*, 1UP, `70D2`. P* = `719E`: `JSR $E82F`
  picks P chip (`71A4`) unless fully powered (`$5D` = 2 and `$55` >= 4), then a random weapon item.
- No chip stock on PCE (maxed chips = 5000), so the "chip stock" rule is n/a, as on the arcade.
- Bomb: II held (game I) with slot 3 free (`$2233`) -> `1:5F30` DEC $56, object `1:5F99` lives `$2B60` = $4F
  (79) frames (`JSR $FDF1` on the first frame, `$FE3D` at the end). Held bomb repeats every 84 frames.
- Bombs at start: 3 already (respawn loads `$4B`).
- Banks 1-5 sit at $4000-$DFFF whenever gameplay code runs (checked at the hook sites in pcesim), so new
  gameplay code goes in `5:DDE0-DFFF` (FREE_BANK5).

### Rules implemented (RAM_RULES `$36F7`: 0 AJAX REV., 1 ORIGINAL; each hook checks it)
- CHIPS_PER_LEVEL 3: `2:71FB` (INC/CMP #5) and `2:71D0` (last-chip sprite).
- OWN_WEAPON_TO_P: `2:72E1` -> P chip pickup while `$5D` < 2.
- FIXED_SPEED: S chip `2:714A` always 5000; movement hook sets `$5E` from SHIP SPEED (RAM_SPEEDSEL `$36F8`,
  (choice - 3) mod 5; default 3 = level 2). Focus still level 0.
- CARRIER_PATTERN '10110': `2:719E` -> P or S chip in turn (RAM_CARRIER `$36F9`); fully powered (`$55` >=
  CHIPS-1) keeps the original random weapon item.
- BOMB_FRAMES 89: `1:5F73` timer init and `1:5F99` first-frame check.
- Checked in pcesim by playing (item bot steering onto items): S chip 5000 with speed unchanged; own-colour
  weapon -> chips +1; third chip -> power +1; P carriers P,S,P,P,S; held bomb repeats 94 frames (84 ORIGINAL);
  with RAM_RULES = 1 every pickup matches the original ROM frame for frame.

## Hitbox
- Original: player box offsets -7..+7 (14x14, `$2800/$2860/$28C0/$2920` slot 0) centred on the ship position;
  boxes are built in `1:4EAD` (L `$2980`, T `$29E0`, R `$2A40`, B `$2AA0`, screen coords after the scroll
  `$1E/$1F`); the enemy's box goes to zero page in `1:4D54` (L `$32`, T `$35`, R `$29`, B `$2C`). `1:4AEB`
  tests box against box (strict), then `1:4B15`: `$57` = 0 -> death `4B19`, else the contact path `4B2C`.
  The only death site.
- Enemy bullet `A1C3`: 8x8 round sprite, 4x4 box at its centre (some others 4x4 / 4x16). Bullet sweep on the
  original: 324 bullet-centre positions kill (18x18). Every one of them overlaps ship pixels; 534 positions
  overlap the ship's sprite without killing. Display lag: sprites show the positions of 2 frames earlier (SAT
  written from the current positions, DMA at the next vblank); at real hits (186 in play) the last frame drawn
  before the explosion showed the bullet touching the ship in 179, a 1-2 px gap in 7.
- Ajax Rev. (HITBOX_DISC, decided with the playtester: 14 px disc, 2 px below the old box centre): hook `1:4B15`
  -> bank 5. Centre = player box L+7, T+7+2. Point = bullet centre if the enemy box is <= 5 px each way, else the
  nearest point of the enemy box. Disc = 14 rows of min/max dx ((dx+.5)^2+(dy+.5)^2 <= 49), the same pixels as the
  marker's disc. Miss -> return from 4AEB (no contact at all).
- Marker: sprite entry 5 (always zero in play: only the HUD copy `0:FAD2` wrote it, now shortened to entries
  0-4). The sprite renderer `0:F8F2` now starts at entry 5 (`F8F9` MAWR $0814) and calls a fixed-bank stub
  (`0:FFCC`, maps bank $0E at MPR6) that writes the marker entry: y = `$24A0` + 58, x = position - scroll + 24,
  pattern $0C00 (VRAM $0C00-$0FFF never written in 39k frames; loaded once per power-on, flag `$36FA` = $A5),
  palette = weapon (`$59`: the ship's own palettes 0/1/2, same layout; 12/13 are the animated flame), in front
  of the BG. Marker art = arcade/art/marker.png level frame, colours mapped to the ship palette (MK_MAP).
  Hidden unless the ship handler is $588D, under ORIGINAL rules, or with HITBOX HIDE (`$36FB`).
  Code + pattern in bank $0E's $FF tail padding (`$1D6E0`, never executed).
- Checks (pcesim, bullet with velocity zeroed and the pad released): 156 hits, all inside the drawn marker's
  disc, no miss inside it; zone x -7..+6, y -5..+8 around the ship position (centred on the sprite, 2 px down).
  ORIGINAL rules: the original 324. Marker hidden while the ship slot is empty or respawning; shown for the
  first frame of an explosion (draw order). The ship doesn't bank on PCE: no oval.
- RAM scratch `$36FC-$36FE` (disc test).

## Title screen and options (original)
- Title routine `0:E9A6`: loads the screen (`$E70F`), credit digit (`$EC93`, BAT $06DD = row 27), song $29, then waits
  at `E9E1-E9F7` for Run (`$0F` & 8) or 10 s (`$29` frames x `$2A`) -> `$2B` = 1 (attract demo, `$A5` = 1). At `E9F8`
  it clears BAT rows 15-16 (PUSH RUN BUTTON). Start: `EA37` Select held -> hidden Options (`1:4000`, back to
  the title), else `DEC $50` (credits), `JMP $E16D` (15 frames).
- Hidden Options (`1:45C9`, Select held + Run): LEVEL `$4C` 0-3 (EASY / NORMAL / HARD / EXPART, default 1),
  EXTEND `$48` 0-7 (first / every, BCD x100 at `1:4575` / `1:4595`: 20K/300K 30K/250K 50K/200K 70K/200K
  90K/250K 100K/300K 300K/100K 500K/50K, default 3), RAPID `$46`, EXIT. With `$44` set, a 10-row debug version.
- Bank mapping: `$E2CB` maps 5 banks from A into MPR2-6 and keeps A in `$04`; the vblank handler runs the sound
  driver with banks 8-12 and then remaps from `$04`, so main-loop code must map through `$E2CB`, never a bare TAM.
- Pad bits in `$05` / `$0F`: I 1, II 2, Select 4, Run 8, Up $10, Right $20, Down $40, Left $80.
- Font: tiles $500-$55F (VRAM $5000) = char codes, loaded from ROM `$13C00`; `(` is a left arrow, `#` = `.`.
  Title BAT palettes: 0 logo, 1 TAITO, 2 text. $0C40-$0FFF VRAM is free (marker uses $0C00-$0C3F).

## Title menu and Options (MENU)
- `0:E9E1` wait loop -> stub: `$04` saved, banks $0A-$0E mapped through `$E2CB` (bank $0E at $C000), `JSR menu`,
  banks back, `JMP $E9F8`. `0:EA37` Select test disabled (AND #$00).
- `pce/menu.py` (bank $0E tail, after the RAM-code image), assembled with `tools/asm6280.py`. RAM `$3A00-$3BCF`.
  Loads palettes 4 (orange) / 5 (blue) and custom tiles at VRAM $0C40 (`>` arrow, `/`, and the subtitle, built at
  runtime from font tiles read back from VRAM: each cell = left glyph << 3 | right glyph >> 5, so "AJAX REV."
  sits 5 px off the 8 px grid, centred on the logo at x 127.5).
- Copies the original rows 18-20, 22, 24, 27 (TAITO logo, copyright, credit) to RAM, shows them at 20-22, 24, 26,
  28 under the 2x2 menu, and puts them back in their original rows on exit (so `$EC93` still hits the credit).
- Buttons from the physical byte `$36F4` (I 1, II 2, Run 8; I and III are the same game button): I or Run
  confirms, II backs out of Options, III / Select do nothing. Directions from `$0F`. Idle timeout as the original
  (10 s, reset by any press) -> attract demo; no timeout inside Options.
- Options: LEVEL `$4C`, EXTEND `$48`, RULES `$36F7`, HITBOX `$36FB`, SHIP SPEED `$36F8` ((choice - default) mod 5).
  Left/Right change at once; Up/Down wrap. RAPID dropped (the I button is rapid), EXIT dropped (II backs out).
- TRAINING: see Training below.

## Training
- Game start: `$4D` (debug start area, 0 normally) -> `$53` at `0:E394`; area = stage * 20 + section. `0:E3DE`
  splits it into `$52` (stage 0-4) and the section; section 0 = full stage start (`E432`), else a mid-stage
  start (`E5B5`, as a continue). If the restart table entry for that area is in another 20-block, the start
  moves to that block's section 19. The attract demo starts mid-stage the same way (areas `0:E5D7` = 23, 37, 17).
- Death rewind `0:F538`: area from the scroll position (`$76/$77`), restart = `F637[area]` (or the next entry if
  they differ by 2+). Start position after the build: `$78/$79`.
- Training points = every area in `F637`, started from `$4D` in pcesim and grouped by the start position they land
  on: stage 1 [0 1 3 5 8 10 13], 2 [21 23 25 26 28 30 32 35 37], 3 [44 46-51 53 55], 4 [61 63 64 65 68 72 74],
  5 [80 81 84 86 89 91 93 97] (7/9/9/7/8). The last of each stage is the boss restart (BOSS): boss music 39 / 16 /
  24 / 7 / 28 s after the start (the game's own boss restart, not the fight itself). Area 0 = the launch start.
- Spawn `1:57F9`: on the first spawn the demo sets `$59` weapon (from `$A6`) and `$5D` = 2 at `1:5825`. Hook
  `1:5821` -> bank 5: in a training game, first spawn only (`TRSPAWN`), `$59` = weapon, `$5D` = power - 1.
- Screen (menu.py `training`): STAGE / POINT / WEAPON / POWER / RULES (RULES = the Options setting); I or Run
  starts (sets `$4D`, INTRAIN, TRSPAWN; `INC $50` so the game's `DEC $50` leaves the credits alone), II backs out.
  GAME START clears `$4D` and INTRAIN; the menu clears INTRAIN on entry. RAM `$3BE0-$3BED` (menu.TR).
- Quick restart (vblank, bank $0E `vb`, called by the `0:E125` stub instead of the RAM loader, which it calls
  first): in a training game hold I + II + Run (physical `$36F4` = $0B) for 120 frames: stack reset, `$04` = 1,
  `$4D` = the point, `JMP $E2DC` (sound reset, banks 1-5 back) with `$E390` (game start) as the return address.
  Afterwards II (game bomb bit 0 of `$05`/`$0F`) is masked until released (BLOCKB).
- Countdown: "2" / "1" (font digits doubled, white 15 with outline 7) at VRAM $0E00/$0E40, in the marker's sprite
  entry 5 at the screen centre. Run pauses the game, which stops the sprite renderer: while `$BD` bit 7 is set
  (the sound driver's pause bit, set only while paused) the vblank code writes entry 5 itself and re-arms the
  SAT DMA (reg $13); otherwise the marker routine (`mk_ld` -> `cd_chk`) draws it.
- pcesim: all 40 points start in the right stage with the right song and the chosen weapon/power; BOSS points
  reach the boss music; restart from a paused game (countdown 2 -> 1, same point, weapon, power; bomb held
  through the restart not fired); soft reset clears training; GAME START afterwards = stage 1 with the launch;
  the combo does nothing in a normal game; demo and 100 s bot play (both rules) unchanged.

## VRAM $0C00-$0FFF (fixed 2026-12-03)
- It is NOT free: boot (`0:E367`) loads BG tiles $C0-$FF there from bank $0A $0800, and the starfield (and other
  stage tiles) use most of them in every stage; only the ending rewrites it (`0:E4DC`). Earlier builds overwrote it
  (marker at $0C00 since the hitbox build, title-menu tiles from $0C40 since 0014, countdown at $0E00 since 0016),
  so stars showed as slashes / letter pieces. pcesim: display test of every 64-word block (zeroed, frame compared)
  and a BAT/SAT scan from all 40 training points, title, demos, ending.
- Now: the title menu copies the boot data back on exit (bank $0A mapped at MPR5 with interrupts off, TIA) and
  clears the marker flag; marker at $0EC0 (tiles $EC-$EF: never shown in play); countdown digits at $0900 / $0940
  (never shown in the whole game), reloaded at each count. Never-shown blocks in the whole game: $0900, $0940,
  $2FC0 only.

## Pause menu (PAUSE, AJAX REV. rules)
- Game pause `0:E6D2-E6F8`: Run while the ship flies -> `JSR $E32C` (sound pause, sets `$BD` bit 7), loop `$E164` +
  `$E5DA` (palette cycling; leaves banks $0A-$0E mapped) until Run, `JSR $E33B`. Hooked at `0:E6E6`: banks
  $40-$44 via `$E2CB`, `JSR pause` (menu.py), banks back.
- ORIGINAL: the same loop, `$E5DA` called through a 9-byte RAM trampoline (`$3960`) that maps the menu bank back.
- AJAX REV.: RESUME / RESTART STAGE / TITLE as sprites over the dimmed game (selected orange, others white, no arrow).
  Up/Down, I or Run confirm, II = RESUME. RESUME: "2", "1" (40 frames each), then everything back and `$E33B`;
  II held -> bomb blocked until released. RESTART STAGE: from zero at the stage's first point (`$4D`, no weapon
  override), restart chain as Training. TITLE: stack reset, `JMP $E371` (the attract demo's way back): options and
  training settings are kept. Training hold (I+II+Run) still works in the menu (the menu draws the countdown and
  restarts; the vblank code only counts while `PZACT` is set).
- Dimming: every CRAM entry halved ((v >> 1) & $DB), the 3 dropped low bits kept (2 entries per byte, 256 bytes):
  restored exactly. Text palettes: two sprite palettes no SAT entry uses (from 15 down), saved and restored.
- Letters: 10 patterns (2 letters each, top half): 2 in $0900 / $0940, 8 in blocks picked at pause time that the
  BAT and SAT do not use (block map from all 2048 BAT words and 64 SAT entries incl. 32-wide / tall sprites), saved
  to RAM ($3C00-$3FFF) and restored. SAT entries 6-18 carry the text; the game's entries there are copied to
  51-63 (saved) so the ship and enemies stay visible behind it.
- RAM: `$3703-$37E3`, `$3A00-$3BA7`, `$3C00-$3FFF` (menu.PZ). `$E5DA` palette cycling is not run while the menu is
  open (the game is still).
- pcesim: 20 pause/resume cycles in all five stages: CRAM and VRAM identical afterwards (except the game's own
  cycling and HUD tiles); restart stage (stage 3 from zero, song 4), training hold from the menu (training point,
  weapon, power), title (options kept, next game clean), ORIGINAL plain pause, 100 s bot play with pauses.
- Assembler: BBR/BBS now refuse an operand that is not zero page (a `BBR0 PZB` on RAM $370C had tested zp $0C).

## Checks against the original (2026-12-03)
- pcesim runs ONE emulator per process (the C core is a shared library with one state): two PCE() objects are the
  same machine. Comparisons must run in separate processes. The 8 Mbit check was redone that way: original vs
  $FF-padded ROM identical (12 states x 1200 frames + 6000 frames boot/title/demos).
- No-input run from GAME START, ORIGINAL rules vs the original ROM (separate processes): identical for 6000 frames
  except the opening panel wipe, whose random panel order differs (RNG). Found and fixed on the way:
  the title menu cleared all 64 BAT columns of rows 14-29 (columns 32-63 hold the panel-wipe tiles; now 0-31
  only), and the marker pattern loaded during the wipe into tiles $EC-$EF, which the wipe uses (now only while the
  ship flies; when it isn't, the boot tiles go back from bank $0A).

## Sprite flicker (SPRITE_FLICKER, AJAX REV. rules) - off
- Off since build 38964CB4 (stability version): in Beetle it did not bring back the dropped big enemy, and together
  with the rank HUD it was linked to sprite corruption. Code stays (add_flicker).

- The VDC shows 16 sprite cells per line (a 32-wide sprite counts as 2). The game draws objects in the same order every
  frame (list at $2BF0, built by 0:FA4B; big enemies sort last), so on a crowded line the same sprite vanishes for as long
  as the crowding lasts. Seen in stage 1 with the two big ships (Beetle with the sprite limit on).
- Fix: on odd frames ($01 bit 0) the list is reversed, except object 0 (the player), which stays first. A dropped sprite
  now flickers instead of vanishing. Runs from the marker stub (0:FFCC -> bank $0E `fl` -> marker). ORIGINAL rules: off.
- Cost: where sprites overlap, their front/back order alternates every frame.
- Checked in pcesim: ORIGINAL rules give the same sprite table as before, every frame for 3600 frames; under AJAX REV.
  the same sprites are drawn, order reversed on odd frames. pcesim does not apply the 16-per-line limit itself.
- Known: the game's score routine (0:FC04) zeroes the bottom 8 rows of the score cells every 4th frame and the rank
  HUD redraws them after, so the RANK label can show a blank letter for a frame. Not fixed yet.

## Rank (RANK_HUD) - removed
- Off since build 8905A821. PCE rank never changes within a stage, and with the HUD on, Beetle showed the right big
  stage 1 enemy scrambled or missing (fine with ORIGINAL rules and with RANK_HUD off). The code stays in rankhud.py.

- PCE rank = `$51` (difficulty: LEVEL `$4C` copied at game start `0:E398`; the demo uses 3; +1 per loop at `0:E4AF`,
  max 3) with `$52` (stage). Readers in bank 4 (enemy bullets / fire rate): 4L+S+10, 4L+S+14 (shot speed),
  2L+2S+12, 4L+2S+14, 2L+2S+16, fire delay -(4L+S)*2. Constant within a stage (no progress or performance part).
- HUD: score = SAT 2/3 (32x16, patterns $0A80 / $0B00, palette 3: 15 white, 5 / 4 cyan), lives SAT 0 ($0980),
  bombs SAT 1 ($0A00), power row SAT 4 ($0B80). All five leave rows 8-15 empty; addresses the same in every stage.
- "RANK nn" (nn = 4L + S + 1, 1-17) right-aligned under the score, in the empty bottom halves: font glyphs mapped
  to the score's colours (1-2 -> 15, 3-4 -> 5, 5-6 -> 4). pce/rankhud.py, bank $0E, called first by the marker
  routine (`cd_chk`, sprite renderer); redraws only when the value changes or one check word shows a HUD reload
  cleared it; puts MAWR back on SAT entry 5. ORIGINAL rules: cleared once, then nothing.
- pcesim: NORMAL stage 1 = 05, stage 3 = 07, EXPART stage 5 = 17; ORIGINAL blank; pause restore still exact in all
  stages (the only later differences are the game's own tile uploads after resuming); 100 s bot play both rules.

## Patcher
- `docs/pce.html`, built by `pce/tools/make_patcher.py <rom>` from the MD page's template (`md/tools/
  patcher_template.html`): PCE text, .pce / .zip, a 512-byte copier header is stripped. The patch is also written
  to `pce/patch/tatsujin_ajax_rev.ips`. Checked with node: the page's own IPS code turns A6088275 into the build's
  CRC. The MD page (`docs/index.html`) is unchanged; no link between them yet.

## ROM size
- The build pads the 4 Mbit original to 8 Mbit (1 MB; banks $40-$7F all $FF). HuCards up to 8 Mbit map linearly.
  The game never reads banks $40+: with them filled with $FF instead of mirroring $00-$3F, pcesim ran identically
  from 12 saved states (all five stages, bosses, ending) and through boot, title and 3 attract demos.
- The menu code moved from bank $0E to bank $44 (`MENU_BANK`, $C000; banks $40-$44 mapped through `$E2CB`).
  Banks $40-$43 and $45-$7F are free for Training, the pause menu and the rest.
- IPS: the new area is written as $FF RLE records first, then the changes.

## Songs and the music player (MENU)
- Music ids (PlaySound `$E2ED` A < $10; 0 = stop; blocked while `$6F` != 0): 1 launch (960 frames, then flows
  into the stage 1 song; the game switches to song 2 after 711), 2-6 stages 1-5, 7 boss, 8 ending, 9 game over,
  $0A continue. No miss jingle (death is effect $28). Stage song comes from the stage script (`$7A`, `0:F429`).
  Title sting = effect $29 (four channels, 1.4 s), left out of the player.
- Loops (pcesim, PSG registers, smallest exact repeat; frames): 2 intro 21 + 3040, 3 1061 + 3760, 4 341 + 2560,
  5 793 + 3456, 6 1301 + 3520, 7 821 + 2240. Jingles end: 8 at 2224, 9 at 200, $0A at 904.
- Player (title menu MUSIC): TRACK (STAGE 1-5, BOSS, GAME OVER, CONTINUE, ENDING, LAUNCH), MODE ONE / ALL,
  PLAY, STOP; line 26 "PLAYING <name>". ONE: songs loop, jingles play once and the line clears. ALL: intro +
  2 loops (jingles + 90 frames, launch 960), then the next track. II stops the music and goes back.
- pcesim: STAGE 1 plays (6 channels), GAME OVER ends in ONE, ALL goes GAME OVER -> CONTINUE at 290 frames, II
  stops all channels; a game started afterwards plays launch then stage 1 as normal.
- pcesim checks: Run / I on GAME START start the game; II, Select, III (6-button) do nothing; Select + Run starts
  the game (old screen gone); 10 s idle -> demo -> back to the menu; all values cycle and wrap and land in RAM;
  100 s bot play from power-on under AJAX REV. and under ORIGINAL (set in Options): marker shown / hidden.

## Booster (BOOSTER)
- Enemies with bodies run `1:4A6F` each frame: `JSR $4D54` (box to zero page), `$4BD8` (player shots), `$4B4F`
  (bomb), then `JSR $4AEB` (player contact, `1:4A7D`) unless their HP is negative. Bullets run `1:4AD7` instead.
- Stage 1 enemy HP at spawn: 0-5 (popcorn, small fliers), 11, 23, 35, 63, 79, 127, 229, 299. Red shot damage 1-2.
- Hook `1:4A7D` -> booster (RAM code): flame box x +-4, y +8..+20 from the ship centre (MD: 14 px behind, half-height
  6, half-width 4); hit if the enemy box overlaps it and the enemy centre is >= 8 px behind. HP <= 35 (BOOST_WEAK_HP,
  the MD's <= 72 share of the range): killed through the game's own kill path (as `4C55`: death handler, sound $19,
  `JMP $5123`); tougher: -1 HP per 3 frames. Then the original contact test.
- pcesim (ship steered to sit just above the nearest enemy, 100 s): ORIGINAL 0 flame kills / 93 body contacts;
  AJAX REV. 17 flame kills (enemy centres 16-30 px below the ship, never beside or ahead) / 67 contacts.

## RAM code
- Bank 5's free space ran out. Booster + damage hooks are assembled for RAM `$3800` (RAM_CODE) and stored in bank
  $0E; the new pad routine (every vblank from boot) now ends via a 16-byte stub at `0:E125-E134` (the unreachable
  tail of the original pad routine) that maps bank $0E, copies the code once (flag `$36FF` = $5A) and continues at
  `$E135`. `$36C4-$3FFF` is never written by the game; a soft reset clears RAM and the next vblank reloads.
- Test trap: states saved from another ROM have no RAM code; inject it (pcesim `boss.py` ram_inject) or the first
  hook runs zeros (BRK).

## Damage
- Enemy HP: 16-bit `$2380,X` (lo) / `$23B0,X` (hi); dies when negative (-> `$22C0/$22F0` handler, `JMP $5123`).
- Red/green shots `1:4C41`: shot objects (slots 4-$12) hit enemy X: HP -= shot `$2380,Y` + 1 (CLC/SBC);
  hit sound $21, kill sound $19.
- Blue lightning `1:4CF9`: HP -= 1 per frame of contact; lock-on sets the target's `$26E0` bit $40 and stores
  the stream in `$2B00`.
- `1:4B4F`/`4B83`: the bomb (slot 3) against enemies: HP -= table `1:4BB0` by weapon (1, 1, 8) per frame.
- Boss HP depends on the weapon (like MD). Full power, original: stage 1-5 boss HP red 383/1199/1499/1099/999,
  green 223/599/579/499/499, blue 4999/511/6999/7999/6999.
- Time to kill (pcesim `boss.py`: states saved before each boss music (song 7), full power, invincible, ship
  tracking the highest-HP object, from the first object with >= 100 HP to the last one's death), frames:
  original ROM, rapid: red 661/1111/1274/1018/1734 = 96.6 s, green 527/698/596/548/1137 = 58.4 s,
  blue 2020/347/1547/2769/2550 = 153.9 s. The order already matches the ruleset (green, red, blue).
- WEAPON_BONUS (`1:4C41` shots, `1:4CF9` blue): extra-damage accumulator `$3701` (+16 of 64 per hit = +25%)
  in the bonus mode (red focus, green rapid = not focusing, blue focus). BLUE_BOSS_HP 85: blue adds +11 of 64
  per frame while the boss song plays (`$3700` = 7, written by the sound hook), +30 with the focus bonus.
- With both (AJAX REV., red/blue on focus, green on rapid): red 613/991/1160/895/708 = 72.8 s, green
  509/616/513/484/1094 = 53.6 s, blue 1487/338/1093/1920/1848 = 111.4 s. Same order. ORIGINAL rules on the same
  build match the original ROM within lag noise.

## Tools
- `tools/dis6280.py`: HuC6280 disassembler. `--cov` mode disassembles what pcesim executed, at the logical
  address it ran at (`out/full.dis`, regenerate from `pcesim.coverage()`).
- `tools/pcesim`: headless PC Engine (see its docstring): frames, pad, RAM peek/poke, save states, PC hit
  counts, breakpoint log, RAM write log, PSG register log and channel state, screenshots, MP4 clips with audio.
  PSG output is approximate (right pitches, volumes and timing; not a reference mixer).

## Status
- **Release: b33 `E4CB9FB5`** (shipped 2026-12-04 after a long playtest; RULESET PCE column trial -> done).
- b33 `E4CB9FB5`: HITBOX_FROM_MARKER: the hit rows come from the marker PNG (frame 0): per row, from the
  leftmost to the rightmost white-ring pixel (slot 3). Versus the 10 px disc this trims 1 px on each side of rows
  y4 and y11 (4 pixels), so the hit area is exactly the white ring and its inside. Editing the marker now edits
  the hitbox: every row 3..12 must contain a white-ring pixel (the build checks).
- b32 `76FA9355`: marker frame 0 = the playtester's rounder marker (drawn in Aseprite from the palette).
- b31 `AE1E736B`: BANK_HITBOX off again (playtester: a hitbox that changes shape while moving is a known
  complaint, e.g. ESP Ra.De.). The shape-aware marker loader stays (always shape $A5); marker frame 1 kept in the
  PNG, unused. pcesim: marker always round; ORIGINAL rules identical to b28.
- b30 `3CD605F8`: BANK_HITBOX (AJAX REV.). The ship banks one stage after ~10 frames of left/right (body
  $1000 -> $1100, right = H-flip); object 0's $27A0 is 0 level, $FF left, 1 right (1 frame ahead of the SAT).
  Banked: the disc becomes an oval 8 px wide x 10 tall (disc tables rows 10-19). Marker: frame 1 of
  art/marker_10px.png; LOADED now holds the shape ($A5 level, $A6 banked) and mk reloads the 128-byte pattern
  only when the wanted shape changes; mkpre treats any non-zero LOADED as loaded. pcesim: marker shape follows
  the bank (switch frames only); ORIGINAL rules sprite table identical to b28 for 3000 frames. Not bullet-swept.
  Note: ship input is ignored until it clears the launch ship (~frame 700 after start in pcesim).
- b29 `41A0DE34`: playtest (b28 a touch easy, explosions still loud): WEAPON_BASE 29/16/42 (+45/+25/+65%),
  EXPLOSION_ATTEN 2 ($19 peak 28 -> 26). Boss kill times red 62.4 s, green 45.4 s, blue 79.5 s (b28 60.2 / 44.7 / 76.0;
  bosses move little, fixed phases dominate; mid enemies change by the full ~7%). ttk on blue boss 3 can report None
  (a leftover HP>=100 object); timed directly instead (684 frames).
- b28 `A9934675`: WEAPON_BASE (64ths, every hit, AJAX REV.): red 35 (+55%), green 19 (+30%), blue 51 (+80%),
  on top of the +16 bonus mode; bonusmode returns base + bonus. Blue during the boss song: (1 + step/64) x 100/85;
  a step >= 64 gives one sure extra hit plus the accumulator. RAM code grew to $398D: the ORIGINAL-rules pause
  trampoline moved $3960 -> $39E0. Boss kill times (bonus modes): red 80.1 -> 60.2 s, green 50.7 -> 44.7 s,
  blue 111.5 -> 76.0 s (MD 51.6 / 38.3 / 61.5): less than proportional, fixed-length boss phases don't shrink.
  ORIGINAL rules: sprite table identical to b27 for 3000 frames; ORIGINAL pause/resume works.
- b27 `6CD07ABA`: BOMB_COVER (AJAX REV.). Invincible while the bomb object is out (`$2233` != 0, set on the
  press frame, 89 frames): the disc hook's death branch takes the original no-death contact path (`4B2C`, as `$57`),
  so the hitbox and item pickups stay on. `1:4B54` -> whole screen: any object whose bottom is on screen counts as
  inside the bomb (normal bomb damage; bullets destroyed every frame). pcesim, bot bombing every 120 frames for
  6000 frames: deaths during bombs 2 -> 0, bullet frames 2410 -> 27, an item collected mid-bomb. ORIGINAL rules:
  sprite table identical to b26 for 3000 frames.
- b26 `AD3D31BE`: hitbox disc 10 px (HITBOX_R = 5, same centre as the 14 px one), new marker art
  pce/art/marker_10px.png (frame 0 used; arcade/MD keep theirs). Explosions ($19, $23) 1 step quieter: the volume
  hook 8:4E82 subtracts EXPLOSION_ATTEN on effect tracks 6-11 while the playing effect (RAM_EFFID $36EF, set when
  an effect takes the channel) is an explosion. pcesim: $19 volume 28 -> 27.
- b25 `AF2CEDEA`: pause-menu countdown (resume, and the training hold while paused) now uses the 8x8 menu font
  in the white pause palette, like the unselected items (menu.pause_digit_patterns). The in-play training-hold
  countdown keeps the big outlined digits.
- b24 `A3C6F0ED` (8 Mbit): fix - the bonus-damage check (bonusmode) did LDY $59 inside the shot-hit loop, which
  keeps the shot index in Y. After a bonus hit the loop ran on with Y = weapon and wrote $26E0,Y past the table
  (up to $27DF), changing other objects' fields; big enemies' frame offset ($27A0) went to $40/$51, so they were
  drawn from wrong sprite data (junk, wrong colours, item chips). AJAX REV. only. Now Y is left alone; pcesim:
  no hit-loop writes past the table in 3000 frames (8 before), no junk big sprites in 5 runs.
- Build `38964CB4` (8 Mbit): stability version - rank HUD and sprite flicker off. pcesim, no input, stage 1: the
  per-frame time of each main-loop step (pad, palette, logic, sprite drawing) matches the original ROM, both rule sets.
- Build `8905A821` (8 Mbit): rank HUD removed.
- Build `9D832300` (8 Mbit): release + booster + menus, music player, Training, pause menu, rank HUD; starfield + wipe fixes; sprite flicker.
  Previous: `C2D55118`, `5BF94A48` (no rank HUD), `59B71702` (Training), `74952F99`, `8D5B4BB2`.
- Booster trial `27F73F90` (release `1AE98198` + BOOSTER).
- Release `8778C3F3` -> `1AE98198` (the sound hook also stores the current song). Trials: weapon bonus modes
  `2F619CB9`, blue boss HP 85 `F42B2EDD`.
- Hitbox trial `tatsujin ajax rev (hitbox).pce` CRC32 `040F94CA` (release `8778C3F3` + HITBOX_DISC).
- Release candidate `tatsujin ajax rev.pce` CRC32 `8778C3F3` (Gunhed sound + controls). Trials, one change each:
  3 chips per level `1F82CE81`, own weapon is a P chip `341EE32A`, fixed ship speed `B9C23FA0`,
  carrier drops `C18EC6DF`, bomb 89 frames `2E074E89`.
- Trial A "soft shot": both shot layers 8 steps (12 dB) quieter. CRC32 `D06AF58B`.
- Trial B "drums back" (current default): shot keeps only its noise layer, 6 steps (9 dB) quieter; channel 4
  stays with the music. CRC32 `D79C08F8`.
- Playtester on trial B: better, mix still off. Green is the real test: it drowns everything.
- Trial C "green own" (default): green keeps only its channel-5 copy, 8 steps quieter (24.6 -> 17.2); channel 4
  back to the music except during other effects. CRC32 `CA065BDB`.
- Trial D "green like red": green plays the red shot's (trial B) sound. CRC32 `F9663BB6`.
- With C or D, channel 4 is still taken about 40% of the time in stage 1 by enemy hit/explosion effects
  ($19 on channels 4+5, $21 on 5) at about 22.
- Playtester on D-era mix: explosions switch audibly between drums and effect on the shared channel.
- Trial E (green like red + music priority) CRC32 `C0A2736B`; trial F (green own + music priority, current
  default) CRC32 `F3C21306`.
- Trial G (effects own channel 5, music ch5 part muted; default) CRC32 `048B8F49`; trial H (effects on channel 5
  only, music ch5 part plays when no effect) CRC32 `E727BE7C`. Both: green own sound, priority on.
- Trial I (music first) CRC32 `17BBA242`.
- Nothing above has been heard on real hardware or a reference emulator yet.

## Open decisions
- Bomb coverage (arcade request): not decided for PCE.
- Everything marked trial in RULESET waits for the playtester's hardware test.
- (Settled: sound = the Gunhed approach, SILENT_SHOTS + EFFECTS_ON_CH5 + EFFECT_PRIORITY.)

## Backlog
- RULESET items (controls, chips, speed, bombs, hitbox, menus).
- Find free RAM outside the game-start clear for options.
