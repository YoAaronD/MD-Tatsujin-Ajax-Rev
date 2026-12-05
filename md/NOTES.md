# Reverse-engineering notes

## ROM
- 512 KB ($00000-$7FFFF), header ROM end $7FFFF, checksum $8B5D valid. Reset PC $200, SP $1000000.
- Region JU, one worldwide release.
- No $FF/$00 padding at the end of the ROM. Largest blank runs: $5B328-$5C6C3 (5019 bytes of $00), $61210-$6156A (858), $A7E6-$AAE8 (770 of $FF). Not yet proven unused.

## VDP setup at reset ($222)
- Reg 2 $00: plane A $0000. Reg 3 $04: window $1000. Reg 4 $01: plane B $2000. Reg 5 $1A: sprite table $3400.
- (Remaining registers follow $25A. To be read before HUD/sprite work; the game may rewrite them later.)

## Free space
- ROM: $A7E6-$AAE7, 770 bytes of $FF before the Z80 driver (copied from $AAE8, $1800 bytes, at $326). No pointers into it.
- RAM: nothing references $FF1BD8 and up ($FF1B2A DMA queue is 21x8 bytes, ends $FF1BD2). Using $FF1C00+.
  - $FF1C02 Original/Redux flag (0 = Redux). Outside the game-start clear, so the choice survives between games.
  - $FF1C00 chip-drop toggle, $FF1C01 blue-damage accumulator.

## RAM map
- $FF0001 flags: bit 3 = hidden invincibility (never set by code), bit 7 = continue with stored weapon ($FF0008).
- $FF003A chip counter ("P"), $FF004E lives, $FF0050 bombs, $FF0060 frame counter (player collision alternates frames on bit 0).
- Player object $FF00B0 (96 bytes, template at ROM $2012 copied 64 bytes on every spawn at $1BBE):
  +0 sprite, +2 attr, +4 y (9.7 fixed, y up), +6 x, +8/+10 box up/down, +12/+14 box left/right,
  +18/+20 draw offsets, +24 status ($FF00C8: bit15 active, bit14 hit, bit13 dying), +27 flags (bit4 max level),
  +32 next weapon, +34 weapon (0 red, 8 green beam, $10 blue thunder), +36 level (0/1, max = 1 + bit4), +52 speed.
- Objects: player shots $FF02F0.., enemy bullets $FF0110 (13x32, status at $FF0128), enemies $FF0B30 (15x192),
  items $FF1670 (10x32), bomb $FF17B0.

## Routines
- Collision $438-$71A. Box test $71C uses only a5's extents (other object is a point); $6D6 sums both.
  $6A8 enemy bullets vs player (player box only). $5E8 enemies vs player. $686 items vs player (item box).
- Player hit $4080. Player update $1C64. Player weapon dispatch $2158.
- Shot hits enemy: $486 marks the shot, $48A addq #1 to enemy hit count (+42). $476C moves hits into damage
  (+44); dies when damage >= HP (+28).
- Bomb $20A0: object $FF17B0, box $6C00 each side, lasts $30 frames (cmpi at $2100). Cancels bullets ($5C8), hits enemies ($542).
- Item collect $3990, jump table $3A48 by type: 1/2 life, 8 bomb, 9 red, A green, B blue, C speed, D chip ($3B2C).
- Speed: player +52 ($FF00E4), template $0D; speed chip ($3B10) x8/6 up to the $21 cap: $0D->$11->$16->$1D->$26.
  Redux spawns at $11 (SPAWNBOX). Measured in mdsim: 1.62 -> 2.12 px/frame.
- Chip: $3B32 addq P; P==5 -> level up ($3B52), level 2 -> max flag. $1C30 converts stored P back into levels on respawn.
- Item drop on enemy death $4152; descriptors at $4544 + 16*type (limit, limit ptr, table, count, sprite, attr).
- Red level-3 pods: around $26E0-$2790 (box $600), not mapped yet.

## 1 MB expansion
- ROM padded with $FF to $FFFFF, header ROM end ($1A4) = $000FFFFF, checksum over $200-$FFFFF. New code at $80000.
- IPS uses RLE records for the padding, so the patch stays small and the output is exactly 1 MB.

## Game flow (for Training mode / music player)
- Difficulty select $914: $FF000A = 1 EASY / 2 NORMAL / 3 HARD, left/right edges from $FF0059 (held) vs $FF005B (prev),
  Start = bit 7. Text drawn by $8062 from descriptors: VRAM addr word, then nametable words, $FFFF end.
  Letters = tile $3E6 + (c - 'A'); $83E4 = blank; bit 15 = priority (used for the highlighted choice). Lines at $F9E table.
- Start game $A5A: clears $FF002E-$FF1BD1, stores difficulty. Demo ($8B4) then sets $FF0032/$FF0034/$FF003C,
  so the game can start mid-scroll.
- $FF0032 = progress (one continuous scroll for all 5 stages), $FF0034 = area, $FF0036 = loop, $FF0052 = rank.
- Stage/music table $1A46 (pos, area, music): stage starts $02/$14/$2A/$3D/$50, bosses $10/$26/$39/$4C/$63.
  Music: 1 stage 1, 2 stage 2, 5 stage 3, 4 stage 4, 3 stage 5, 6 boss. $C0+id fades a track.
  $FF0038 = current music (replayed on respawn, $1C26).
- Death rewind $14D6: table $1A82 gives offsets for listed positions (-4,-3,-2,0,+1), default -1; then the game
  rebuilds area, rank and stream pointers ($44B08 + pos*640) from $FF0032. Any progress unit is a valid restart.
- Spawn with preset weapon: $1BD8 (demo mode, $FF0001 bit 7): weapon = $FF0008*8, level 1 + max flag.
- Sound queue $3466 (d0 = id) -> 12 slots at $FF000E. Demo mode mutes ids < 8 and $17-$1E.

## Bomb skull
- The skull is drawn on the window plane. $213C toggles VDP reg $11 on bit 2 of the bomb counter:
  $9114 = full-screen window (skull), $918F = window on the HUD sidebar only (normal play).
- The original 48 frames end on a $918F frame by luck. Redux writes $918F explicitly when the bomb ends
  (BOMBCMP), so any BOMB_FRAMES works. Bomb button is B.

## Booster flame (trial, BOOSTER=1, off by default)
- Hook at $4C6 runs once per frame after the shot-vs-air-enemy pass. Fake object at $FF1C20 (status at
  $FF1C38) holds the flame box: 14 px behind the ship centre, 6 px half-height, 4 px half-width.
- Hit rule: enemy body overlaps the flame box ($6D6 box test) AND enemy centre is behind the ship centre.
  Air enemies with max HP <= 72 get lethal hits (normal death: score, drops); tougher ones 1 hit / 3 frames.
- Stage 1 air enemy HP: 18, 30, 48, 72, 132, 168. (An older line had green at ~19 dmg/s: that was tapped fire, not C.)
- Two enemy classes: type >= $40 have HP (shots add hits); type < $40 die to one hit. Both can ram the player:
  loop $5E8 (type >= $40, status & $B800 = $9000) and loop $63E (any type, status & $F800 = $9000, y < $7800).
  The flame covers both (second pass kills one-hit enemies with bset #6). The first trial only did type >= $40,
  so popcorn (type $02) flew through it: user died to popcorn from behind. Fixed; mdsim: killed at 26 px behind.
- BOOST_MIN_BEHIND = 8 px: enemies level with the ship (side hits) are left alone.
- mdsim checks: backing into an enemy, flame kills it before contact (Original: contact at 26 px for a
  24 px-tall enemy); level at the side or head-on: contact as in the original.

## Pause
- Pause loop $BA4-$BC6 (entered at $B9A on a Start edge) waits on vblanks; the vblank handler still runs the
  collision pass ($2CB0 -> $438) every paused frame. PAUSE_FIX: flag $FF1C04 set at $B9A, cleared at $BC8;
  VCOLL skips $438 while set (Redux). mdsim: $438 runs 120/120 paused frames original, 0/120 Redux.
- Bomb-vs-air-enemy branch only on even frame counter ($52E); main loop logic runs at 30 Hz.

## Speed down (trial, SPEED_DOWN=1)
- Speed chip handler $3B10 hooked: Down held ($FF0059 bit 1) -> highest step below current speed
  ($26->$1D->$16->$11), base: no change. Without Down: original (x8/6, points at the cap).

## Shipping builds to the test folder (user's standing request: only the latest builds in the folder)
- Folder: C:\Games\MD\Tatsujin Redux Test. Exactly two files, fixed names:
  - `Tatsujin Redux.bin`: main build (default settings).
  - `Tatsujin Redux (trial).bin`: main + every trial feature (currently BOOSTER=1 SPEED_DOWN=1).
- Copy to /mnt/user-data/outputs, `sync; sleep 5`, then device_commit_files (force). A commit issued right
  after the copy once shipped the previous file.
- Verify on the PC with device_bash (python3 zlib CRC32 of *.bin) against the build output, and delete any
  other file in the folder (delete permission was granted for this folder).
- Tell the user the CRCs only after that check.

## Hitbox width bug (fixed) and visible hitbox
- $1E30 runs every frame: tilt table $205E rewrites the box's left/right extents (11 px level, 7 px banking),
  and the ship frame source = $61540 + word[$2052 + tilt*4] (frames +$0000, +$7120, +$7320, +$75A0;
  32x32, 16 tiles, hflip for the other direction). Before this fix the Redux box was 4 px tall but 22 px wide.
- XBOX ($1E40) keeps the Redux width; SHIPSRC ($1E52) points Redux at a copy of the ship graphics at $90000
  with a white 4x4 dot (pal 0 index 1 = $EEE) and black outline (index 5) painted at sprite pixel (16,16).
- All 80 sprite slots are linked by the game: no free slot for a separate marker sprite.
- VRAM tiles never written in a full 5-stage run: every 4th tile in $083-$0CF and others (list in session).
- Display latency: sprites are drawn ~2 frames behind their RAM positions while moving (all objects alike).
- mdsim bullet test: Redux hit for |dx| <= 2 px, Original out to 10+ px.

## Ship palette follows the weapon (not the stage)
- Palette 0 slots 2/3/4/6/13 are the ship's weapon colours: slot 2 = $06E red weapon, $2C4 green, $CA0 blue.
  (An earlier note called the blue set the "stage 4 palette": wrong, the survey bot had picked up blue.)
- The hitbox marker's glow uses slot 2, so the core glows in the current weapon's colour.

## Status (2026-11-29, afternoon)
- Latest build: main 6D31B794, trial 63F736B1 (training restart). Not yet in the test folder: the PC bridge was
  unavailable; files were sent in chat. Previous folder build: main 0A4B450C, trial 8A0DAB60.
- Main: 14 px disc hitbox matching the marker, 2 chips/level with halved drops, 3 bombs, 54-frame bomb,
  base speed = one speed chip ($11), blue 1.25x, booster flame, Down + speed chip, pause fix, title menu.
- Trial: main + CHIPS_PER_LEVEL=3.
- Open decisions (user sleeping on them):
  - Stored chips: user leans toward capping the stock at one level's worth.
  - 2 vs 3 chips per level (trial).
  - Booster flame box size: maybe shrink to the flame pixels only.
  - Keep the Booster On/Off option in Options? (added as a switch, default On)
- Still to build: web patcher + release. Tempo option label is a placeholder (50HZ/60HZ): user to decide.

## Title menu (style A)
- Hook $914 (start of the difficulty screen, reached from $B6C after Start on the title) -> jmp MENU.
  MENU repeats the screen setup calls ($34BC, $390E, $31D4, $DE2), then loops on $2D94 (wait one frame).
- Items: GAME START / TRAINING / MUSIC / OPTIONS; the selected item is drawn in brackets.
  GAME START clears the menu rows and jumps to $924 (the original difficulty screen).
  MUSIC opens the music player.
- OPTIONS: RULES REDUX/ORIGINAL ($FF1C02), HITBOX SHOW/HIDE ($FF1C07), BOOSTER ON/OFF ($FF1C08), EXIT.
  Left/Right/Start toggle. Flags live above the game-start clear, so they persist until power-off.
- RAM: $FF1C05 menu row, $FF1C06 options row.
- Text uses $8062 descriptors. Plane B is scrolled 40 px on the title, so visible columns are 5..34
  (text_line col=7 centres a 26-column line).
- Pad: $FF0059 current, $FF005B previous; edges = current & ~previous. Beep = $3466 with d0=$20.
- mdsim flow test: menu, cursor wrap, options toggles, exit, difficulty screen, game start all OK.
- The difficulty-screen secret code did not trigger in mdsim on either the original or Redux ROM
  (input mapping in the test, not the menu): still to check on hardware.

## Pixel-table hitbox (disc, 14 px across)
- The ship's three hit checks are wrapped: $624 (enemy with HP, summed boxes $6D6), $662 (one-hit enemy,
  $6D6), $6BC (enemy bullet as a point, $71C). The game's rectangle test runs first as a pre-filter
  (rectangle = disc + 1 px: with y up, a symmetric 14 px box covers rows -6..+7 but the disc is -7..+6);
  then MASKCHK looks the pixel up in a 14-row table (bit per column) that is the same disc as the marker.
- Bullet: pixel = floor(((ship & $7F) + bullet - ship) / 128), row negated for y up.
  Enemy: closest point of the enemy's box to the ship centre (offsets -10 left, -12 right, -14 down, -16 up).
- Marker: rings black (r 4-5), dark grey $242 (5-6), light grey $8A8 (6-7 = disc edge); core r <= 2 white,
  glow r <= 3.4 weapon colour. Chosen by the playtester.
- mdsim: 19x19 bullet sweep hits exactly the 156 disc pixels; popcorn contact from 8 directions when its
  body's closest point is 5-7.7 px from centre (enemy moves ~1 px within the frame).
- Original rules skip the table. Checkpoint of the previous 10x10 square: branch checkpoint/10x10-core-marker.

## Backlog
- Tempo option: built (see Music). Label undecided: the user does not want "as composed".

## Training mode (layout B)
- Rows 14-26: STAGE, POINT, WEAPON, POWER, RULES, START, EXIT. The copyright lines (descriptors $80A8, $80C2,
  $80E0, drawn by $E2C) are overwritten while it is open and redrawn on START/EXIT.
- POINT = the game's own respawn points: every position the death rewind ($14C4, table $1A82: groups
  -4,-3,-2,0,+1, default -1) can land on, from the stage start up to the boss restart (shown as BOSS).
  10/10/8/8/11 points. Built at build time from the source ROM (training_points()).
- Start: RAM_TRAIN=1, then the normal difficulty screen ($924). Hook $B5A (end of game init, before the first
  stage build): stores a position that the build's rewind turns into the chosen point, the point's music in
  $FF0038, sets bit 0 of $FF002F (first spawn plays $FF0038 instead of track 1), RAM_TRSPAWN=1. Skipped in demo.
- SPAWNBOX: RAM_TRSPAWN -> weapon*8 to +32/+34, power 2 = level 1, power 3 = level 1 + max bit (the game
  then reports level 2). Applies under both rules. Deaths and chips after that behave normally.
- $FF1820 is the respawn sequence state (0 = rebuild from $FF0032; the rebuild also takes a life).
- RAM: $FF1C09 cursor, $FF1C0A stage, $FF1C0B point, $FF1C0C weapon, $FF1C0D power, $FF1C0E start flag,
  $FF1C0F spawn flag. Settings persist until power-off.
- mdsim: screen, wrap, exit/copyright restore, starts at S1-S5 incl. BOSS points (pos, area, music, HUD stage),
  weapon/power at spawn, normal GAME START still begins at position 0.

## Music and tempo
- Z80 driver: ROM $AAE8, $1800 bytes copied to Z80 $0000 at boot ($326). Image ends at $1754; Z80 $1755-$17FF
  is never written at runtime (mdsim, 1 min of play). Driver RAM is above $1800, mailbox $1D00, stack $2000.
- Tick handler $0038: call $0AE9 (key on/off, rst 8 per channel), $092E (mailbox command), $0BB5 (sequencer,
  6 channel blocks of $20 at $1E22), $0F89 (second updater), $0AFB (YM register output), RETI.
- Tempo fix: $0038 -> jp $1760. New handler runs $0AE9 and $092E every tick. On 1 tick in 6 (flag $17FF set,
  counter $17FE) it runs only the EFFECT channel blocks of both sequencers (FM: 6 blocks at $1E22 -> $0BCC;
  PSG: 3 blocks at $1EE2 -> $0FA2), skipping music blocks; otherwise $0BB5 + $0F89 as before; then $0AFB.
  Block byte +$1F = sound-data entry index: music $01-$32, $49-$65, $68-$6F; effects the rest (16-byte bitmap
  at Z80 $17E0). Effects share blocks dynamically with music (e.g. 0E takes the first free block).
  mdsim: music notes land 1.200x later; effects identical to 60 Hz, alone and over music.
  (First version slowed effects too; the playtester said they sounded wrong at 50 Hz.)
- SETTEMPO (68k): flag = 1 on NTSC when RAM_TEMPO ($FF1C10) = 0 (default), 0 on PAL ($A10001 bit 6) or 60HZ.
  Called on every menu entry and whenever TEMPO changes (Options row 4, Music row 2). Copy in RAM_TEMPOFX.
- Sound ids: music 01 stage 1, 02 stage 2, 05 stage 3, 04 stage 4, 03 stage 5, 06 boss; 1B miss (each death,
  $4100), 1D game over ($BDE), 21 continue screen ($D50), 1E secret-code screen ($880A), 1C launch tune: plays as the ship launches at the start of a game,
  before the stage 1 music (playtester, on hardware/emulator). Queued at the first spawn ($1C14). My earlier
  mdsim reading ("replaced a frame later") was wrong; the player calls it LAUNCH. $FE stops all sound,
  $C0+id fades. Effects 08-1A, 1F-27.
- Loops (60 Hz frames): 01 2432, 02 3008, 03 2816, 04 2592, 05 2048, 06 1792 (intro 129), 1E 1664.
- Music player rows 14-24: TRACK (11), MODE ONE/ALL, TEMPO, PLAY, STOP, EXIT. ALL advances after intro +
  2 loops (jingles: last note + 1.5 s); the counter adds 6 per frame, 5 when the tempo skip is on, so lengths
  stay right at either tempo. EXIT stops the music. Options gained row TEMPO (5 rows; EXIT restores copyright).
- Fix (after playtest): the menu runs with $FF0001 bit 7 (demo/attract) still set, and the queue $3466 drops
  ids < 8 and $17-$1E in that mode, so the player was silent (effects, $FE and $21 still went through).
  MENU now clears bit 7 and sets $FF0058 = $80 (Start held, as the difficulty screen does at $93E), which also
  stops a Start pressed during the demo from falling through to GAME START.
- Lesson: YM key-on writes happen every frame whatever plays; test music with pitch-register changes
  ($A4-$A6 values), and test the player through the game's queue, not a direct mailbox poke.

## Training restart
- In a game started from Training (RAM_INTRAIN $FF1C18, set by TRAINGO, cleared on menu entry): hold
  A+B+C+Start for 2 s. Start pauses first, so the check runs in the pause loop's wait-for-release ($BA8-$BB6):
  hook $BAE (btst #7,$FF0059 -> jsr HOLDCHK + nop; HOLDCHK ends with the same btst so bne.s $BA8 still works).
- Countdown on the sidebar (window plane $1000, 64 wide, cols 30-39): rows 10 "RESTARTING", 12 "IN 2"/"IN 1".
  In play VRAM has only digits ($3B4), ROUND/STAGE letters and E,A,S,Y, so the letters A E R S T I N G are copied
  from the title font in ROM ($E608.., uncompressed, colours 1/5) into tiles $083,$087..$09F (never written in a
  5-stage run). Rows and tiles are saved to RAM ($FF1C40, $FF1C80) and restored on release or restart.
  VDP access is done with interrupts masked.
- Restart: TRAINGO saves sp ($FF1C1A, = $FFFFFC: the game task's level); restart restores sp, clears pause and
  RAM_PAUSED, sets RAM_TRAIN and jumps to $A4E (the difficulty screen's game start), so it is a normal game start.
- Pressing B before Start fires a bomb (B is the bomb button); harmless when restarting, costs a bomb if you let go.
- mdsim: countdown, release restores rows and tiles byte-exact, two restarts in a row, 20 s of play after, normal
  games only pause.

## Weapon damage (mdsim, stage 1 boss, first second of fire holding C)
- Every shot hit adds 1 to the enemy's hit count ($48A); weapons differ only in how many hits land.
  Damage/s, power 1/2/3: red 24/60/60, green 11/33/55, blue 119/119/119 (Original). Red = Redux, green = Redux.
- Shots fired per second: red 27/81/96 (a fan: many miss one target), green 12/36/60 (12 volleys/s of 1/3/5
  arrows straight up: nearly all land). Blue is a few long-lived laser pieces, about 2 hits per frame on one
  target whatever the level (levels widen it).
- $520-$5C6 is the bomb (object $FF17C8): each other frame it deals max HP / 64 (/256 with the flag at obj+21,
  minimum 1) to enemies it touches, and on the other frames it cancels enemy bullets.
- Decision (playtester): no blue buff. BLUE_BONUS off by default (it was 1.25x = 149/s).
- Bomb after restart: holding B repeats a bomb every 40 frames ($1D48-$1D62: counter at player+42, request bit 3
  of +27). After a training restart B is still held, so RAM_BLOCKB ($FF1C1E) ignores B until it is released
  (hook $1D4A, "not pressed" returns to $1D62). mdsim: 400 frames held after restart, no bombs; then normal.

## Banking dome (oval hitbox)
- The tilt counter (ship+46, $FF00DE) gives the bank stage: (value & $18) >> 3 = 0 level, 1 slight ($7120 art),
  2 full ($7320 art), 3 never reached. The other direction uses the same art H-flipped (status bit 3 when
  ship+27 bit 1 = right), so a symmetric shape needs no direction handling.
- Dome = oval with horizontal radius BANK_OVAL per stage (vertical 7): 6.0/5.0 (14 -> 12 -> 10 px wide), chosen
  by the playtester over gentle 6.5/6.0 (14 -> 12 -> 12). Core (r <= 2) and glow (r <= 3.4) never change; the three rings are 1-pixel
  erosion layers of the oval (level keeps the original disc rings). MASKTAB holds 4 masks of 14 words; MASKCHK
  picks one by stage (mulu #28). Painted into the three ship frames of the $90000 copy.
- mdsim bullet sweep (bullet list $FF0128 = status words, y/x at -20/-18): hit pixels main 156/140/136, trial
  156/136/112, exactly the masks.

## Focus shot (A)
- Pad byte $FF0059: A bit 4, B bit 5 (bomb), C bit 6. Fire repeat at $1D06: C -> every 5 frames, A only -> every 25
  (the "trickle"); blue fires continuously either way. Movement: $1D8A add.w 52(a6) (speed) to a small diagonal
  adjust -> +16 (move speed).
- FOCFIRE ($1D0E): A held fires at C's rate. FOCSPD ($1D8A): A held and C not -> FOCUS_SPEED instead of the ship's
  speed (speed chips only affect C / no-fire movement). SHOTHIT: red/green +1 hit per 4 while focusing
  (accumulator $FF1C1F). Original rules: all off.
- mdsim: speed 17 -> 2.1 px/frame; focus 13 -> 1.6, focus 10 -> 1.25. A and C both 27 shots/s (red P1). Bonus
  exactly 25% red/green with A, 0 with C, 0 for blue.
- Builds for comparison: main FOCUS_SPEED=$0D (13), trial FOCUS_SPEED=10; 3-chips-per-level paused for this round.

## Backlog: pause menu (playtester idea, 2026-11-29)
- Start opens a menu instead of a bare pause: RESUME, MUSIC TEMPO, RESTART (stage / training point), TITLE.
- Resume counts down from 2 before play continues (like M2 ShotTriggers releases).
- Notes for later: the pause loop is $BA8-$BC8 (hooks PAUSECHK, HOLDCHK, PAUSEOFF already there); the window plane
  can cover the play area (the bomb skull uses reg $11 = $9114), and HOLDCHK already shows how to borrow tiles and
  draw on the sidebar. Restart can reuse the training restart (stack reset + $A4E).
- Decided: RESTART = back to the start of the current stage. The A+B+C+Start hold stays as Training's quick
  restart. Still open: lives, bombs, score and weapon on a pause-menu restart (proposal: fresh start at the stage
  start with starting lives/bombs, score 0, weapon and power kept).
- Patcher/README list only settled features; experiments (focus shot, 3 chips per level) stay off until decided.

## Open idea: blue focus (playtester considering, 2026-11-29)
- Mushi 1.5 callback: rapid stronger than focus for blue. Playtester's version: blue +25% on C (149/s). Suggested
  instead: blue unchanged on C (119/s), -20% while focusing (drop 1 hit in 5 -> ~95/s), so blue never exceeds today.
- Decided: pause-menu RESTART = start of the current stage from zero (no power-ups, score 0).

## Backlog idea: last-life power boost (playtester doodling, no action)
- When starting your last life (game over if you die), start one power level up (e.g. power 2).

## Pause menu (built 2026-11-29)
- Hook $BB8 (the "wait for Start" loop) -> PMENU (Redux; Original rules keep the plain pause). Items: RESUME, MUSIC
  TEMPO 50HZ/60HZ (Left/Right/Start), RESTART STAGE, TITLE. Layout from the playtester's pick: menu at screen rows
  7-16, cols 4-23, over the dimmed game.
- Dimming: CRAM colours 16-63 (lines 1-3) saved and halved ((v>>1) & $EEE); line 0 (ship, shots, HUD, menu text)
  stays bright. The game only writes CRAM via $2DEA on palette loads, so nothing undoes it mid-pause.
- Text goes into plane A (base $0000, 64x32; vscroll from VSRAM 0, hscroll from VRAM $3000 = -40 in play): the 200
  cells under the box are saved ($FF1E00) and restored. Letters P A U S E R M I C T O H Z L G are copied from the
  title font in ROM into the borrowed tiles $083+4k (saved at $FF2000, restored). Window forced to $918F (sidebar)
  in case a bomb left it full-screen. Frames (cursor x tempo) are prebuilt 10x20 tables; 0 = keep the saved cell.
- RESUME: 2x2 digits "2", "1" (40 frames each, built from the font digits at $E3C8/$E3A8), then everything restored
  and the original resume path ($BC8, music back).
- RESTART STAGE: from zero at the current stage's start (area $FF0035 -> TRPSTART point 0; no weapon override),
  via TRAINGO (PRESTART flag; TRSP is now saved at every game start).
- TITLE: soft reset (jmp $200) with magic 'RDXW' at $FF1CF0; BOOTCLR (hook $2BA) then keeps the option bytes of
  $FF1C00-$FF1C1F (rules, hitbox, booster, training settings, tempo, music player) and clears the rest. A jump to the
  state-0 path (as the continue screen does) left game sprites and stage tiles on the SEGA/title screens.
- RAM: $FF1D80-$FF228F (checked untouched by 5 minutes of play).
- mdsim: menu, tempo toggle, resume (palette, plane A, borrowed tiles restored byte-exact), restart (stage 2 start,
  red P1, score 0), title (clean SEGA -> title -> menu, options kept; cold boot clears), Original plain pause,
  training hold restart and the pause menu after it.
- Pause text is see-through (playtester request): the font tiles (title-font letters, HUD digits 5/0/6 and brackets,
  all with a solid black colour-5 background) are converted at build time: black stays only next to a stroke
  (1-px outline, PM_OUTLINE), the rest becomes colour 0, so the dimmed game shows around the letters. All 20 glyphs
  now come from these copies (ROM: letters as before, digits $E388/$E428/$E448, brackets $E6A8/$E6C8).

## Decisions (2026-11-29, late)
- Speed down (Down + speed chip) switched off: the focus shot makes it obsolete. SPEED_DOWN stays as a switch.
- Patcher and README show no feature list: players discover the changes themselves. The repo stays public with
  NOTES and history as they are (anyone curious enough to read can find everything).
- Focus speed 13 vs 10: playtester liked both (10 felt like Mushi); decides after more play.

## The difficulty-screen code = ending viewer
- $94E records every change of the pad word $FF0058 into $FF0078.. (15 entries, first 15 changes only); if they
  match $F80 the ending plays ($8806 x5 with $FF0036 = 0..4; the real ending after stage 5 calls it from $1998).
- Code (hold A+B+C before arriving, Start released): A+B+C, B+C, C, A+C, A, A+B, B, B+C, A+B+C, A+C, C, B+C, B,
  A+B, A - one button pressed or released per step, never all released. Track $1E is the ending theme (music
  player: ENDING, was SECRET). Afterwards an enemy roll call with point values.
- Redux menu: GAME START now waits for Start to be released before entering the difficulty screen, else a
  normal-length Start press is recorded as the first entry and the code can't match.

## Decisions (2026-11-29, night)
- Options tempo row is "MUSIC TEMPO" (the music player's row stays "TEMPO": no room in its label column).
- 3 chips per level is the default (trial over). Booster always on in Redux, no option; Original as before.
- No last-life power boost. Stored-chip cap: leaning towards no cap (the original lets you store many); still thinking.

## Blue focus penalty, chip stock cap (2026-11-29)
- Items: every pickup scores 10 BCD (= 100 shown) via $3A26 -> $3098; no 5000-point chip bonus in this version.
- Chip handler $3B2C: addq #1 to $FF003A, redraw; if maxed (ship+27 bit 4) the count just grows = stored stock
  (respawn converts it back into levels). CHIPADD ($3B32) caps it at CHIP_STORE_CAP = 6 in Redux (two levels).
- Blue + focus (A held, not C): 1 hit in 5 dropped (RAM $FF1D83), so blue's rapid beats its focus.
- The game's "can't use it" bonus ($3B74: item becomes a score popup, +$490 BCD, plus the usual 10 = 5000 shown):
  S at max speed (>= $21), red/green/blue when already that weapon, bomb item with 10 bombs. P chips had none.
  Redux: a P chip with the stock already at 6 gets the same bonus (CHIP_FULL_BONUS); below the cap it is stored.

## Release name / subtitle
- Working name AJAX REV. (playtester pick, may still change): `SUBTITLE` setting (env override, '' = none).
- Drawn on plane B row 13, right-aligned to column 32 (visible under the logo's right end; the logo's tiles there are
  blank). Drawn by hooks at $7E8 (title PUSH START blink, per frame in state 2) and $CAC (title setup); MENU clears it.
- '.' is title-font tile $402.
- Build: main CA414F10, trial 53734F6D (FOCUS_SPEED=10).
- Patcher (docs/index.html): plain NFO/warez-style page (black, monospace, ASCII box), playtester's pick B.
  Name and output file set at the top of tools/make_patcher.py: NAME 'Tatsujin Ajax Rev.', OUTFILE
  'tatsujin ajax rev.bin'. Same checks as before (CRC in, IPS, CRC out, zip, already-patched); tested in Chrome
  at desktop and phone widths. Status ticks "checking... patching... verifying..." (~0.4 s per step, for show).

## Single build (2026-11-30)
- Focus speed 10 ($0A) is the default (playtester: "for now", may revise after play). Trial build retired:
  the test folder now holds only `tatsujin ajax rev.bin` (same name as the patcher output; CRC 53734F6D, identical to the last trial build).

## Release prep (2026-11-30)
- IPS renamed patch/tatsujin_ajax_rev.ips (reproduces 53734F6D from 5BD0882D). README: how to play, supported ROM,
  credits, building from source; HTML-comment slots for the playtester's controls/changes/credits text.
  docs/title.png = mdsim title screenshot.
- Publishing needs the owner: GitHub Pages (main, /docs) and the v1.0 release (the session's GitHub token can't
  reach the API).
- Ruleset renamed: RULES rows (Options, Training) read AJAX REV. / ORIGINAL (RULES_NAME = SUBTITLE).
- Tried keeping the subtitle on every menu screen (48D25A42): too crowded over the Options/Training rows. Back to title only. Build 77E60064.

## Blue re-examined (2026-11-30) - corrects "Weapon damage" above
- Hits are not damage. Some enemies get their HP from a per-weapon table at spawn ($4678: word at a2 + weapon/4,
  HP = v - v/4), and big-enemy HP also scales with the player's power level (stage 1 boss 2:3:4 for P1/P2/P3).
  Stage 1 boss HP at P3: red 576, green 336, blue 6144. A mid enemy in stage 1: red 72, green 48, blue 960.
  Popcorn (0 HP) and the 28-HP enemies are the same for every weapon.
- Blue streams = 1/3/5 (P1/P2/P3), 8 pieces each (objects $FF06F0 - k*$100, piece +j*32, status +24). A stream
  touching a target lands 2 hits per frame (120/s). Stage 1 boss, ship centred below: P2 and P3 both hit with the
  centre + 2 inner streams (360/s); the 2 outer P3 streams never touch the boss.
- Stage 1 boss time to kill (mdsim, Original rules, holding C, centred below): red P2 5.8 s, P3 7.4 s; green P3
  5.6 s; blue P1 25.6 s, P2 14.4 s, P3 18.7 s. Blue is the slowest on the boss, and P3 is slower than P2.
- So the earlier "blue 119/s" (hit counts) overstated blue; the blue focus penalty was decided on that basis.
- Difficulty value $FF000A: 3 EASY, 2 NORMAL (default), 1 HARD (left = +1). Rank $FF0052 = (progress + loop*64
  + 4 on a JP console) >> value-shift (HARD 1, NORMAL 2, EASY 3), +4 on HARD with a JP console, max 24. Progress
  resets each loop ($19D2); each loop also gives +1 life and +10 continues. Continues: NORMAL 6, HARD 3, EASY free
  play. EASY turns a same-colour weapon item into a P chip.

## Weapon strength study (2026-11-30, mdsim, scripts in session: sim2.py boss fights, survey.py HP, stage.py bot)
- Blue lock-on is real: $47BE stores the enemy position into $FF0062 + 4*stream for every stream that hit it
  (enemy+48 = stream bitmask); streams steer to their target. Sweeping across the stage 1 boss at P3 takes the
  outer streams from 0 to ~110 hits/s and the kill from 17.1 s to 10.9 s.
- Enemy HP per weapon (P3, red/blue): 72/384, 96/960-1344, 144/1920, 240/1536, 396/2880, 672/3072, 1056/7680;
  bosses 576/6144, 1248/9216, 1440/9216, 1152/10752, 1344/9216. Green bosses 336/624/576/576/576.
  0-HP popcorn and the 28-HP enemies are the same for all. Boss HP scales with the player's level 2:3:4.
- Sum of the 5 boss fights (s of firing, Original rules, holding C, ship tracking the boss):
  red P1 94, P2 49, P3 64 at range / 32 point-blank; green 121 / 60 / 48; blue 204 / 106 / 118 no lock, 87 locked.
  Redux now: red focus P3 52 (range) / 26.5 (point-blank); green focus 38; blue rapid 87, blue focus 108.
- Whole-stage bot (ship tracks the nearest enemy, P3, kills over 5 stages): red 1214, blue 962, green 884.
- Blue rebalance (Redux rules): focus penalty off; rapid fire (C) +25% (BLUE_BONUS=4, not while focusing);
  bosses get 60% HP against blue (BLUE_BOSS_HP, hook ENEMYHP at $4678, boss types $4F/$52/$53/$56/$57).
  Boss totals after: blue P3 rapid locked 45 s, focus 54.5 s, rapid without lock 57 s; P2 rapid 54 s
  (red focus 52 at range / 26.5 point-blank, green focus 38, green rapid 48). Build 7B8B13E5.
- Green's +25% moved to rapid fire (GREEN_BONUS='rapid'; 'focus' gives the previous build 7B8B13E5). Reasoning
  (playtester, DoDonPachi: narrow shot + fast ship, spread + slow ship): red focus (get close), green rapid
  (dart into lanes at speed), blue rapid (lock on, then roam). Boss totals: green rapid 38.3 s, green focus
  47.7 s, red focus 51.6 s (unchanged). Build AD4FE081.
- Blue's +25% moved to focus (BLUE_BONUS_MODE='focus'; 'rapid' gives AD4FE081). Playtester: lock-on makes speed
  close to irrelevant for blue, and leans to focus. Boss totals: blue focus 45.0 s, blue rapid 54.5 s.
  Bonus modes now: red focus, green rapid, blue focus. Build A0C3F5A1.
- Rank on the HUD (RANK_HUD, Redux rules): HUDTXT replaces $2FDC-$3023 (ROUND row 3, STAGE row 4, RANK(nn) row 5;
  Original keeps STAGE on row 5 and blanks row 4). R A N K tiles (HUD letters recoloured to index 9, plus a new K)
  live in tiles $F3/$F7/$FB/$FF = window rows 28-31 cols 48-63 (never displayed, never written; $3680+ after the
  sprite table is NOT free, the sprite DMA fills it). RANKHUD runs every frame from the booster pass and redraws
  the digits when $FF0052 changes. Checked through a stage change and the pause menu. Build 9D742B88.
- Blue boss HP raised to 75% (playtester: blue should be weaker than red on bosses). Five-boss totals at P3:
  blue focus locked 54.5 s (red focus at range 51.6), blue rapid locked 66.7 s (red rapid at range 64).
  70% gave 51.0 / 63.0 (a tie). Build B45DB458.
- Blue boss HP 80% (trial at playtester's request): blue focus locked 57.5 s, rapid locked 70.4 s. Build 676031E2
  (75% = B45DB458).
- Blue boss HP 85%: blue focus locked 61.5 s, rapid locked 74.6 s. Build F5FF550C (80% = 676031E2).

## ROM coverage sweep (2026-11-30, mdsim cov_on)
- ~4 h of emulated play: attract/demos, the ending (difficulty-screen code), EASY/NORMAL/HARD games with
  continues and game over, every training point of every stage x weapon x power, stage 5 boss, every music track
  twice, overseas and PAL consoles. 484,103 of 524,288 bytes read.
- $12388-$14D88 (10.7 KB) is only read on an overseas console: the TRUXTON title logo.
- Unread and possibly unused or rare: sprite frames $6C340-$6C740 (2 middle frames of a 4x4 armoured-pod
  animation whose first/last frames are used) and $6DFC0-$6E0C0 (2x4); sound data $CE5F-$DB09 (~1.9 KB in 11
  pieces) and $EE08-$EF88, never read even with every music track played in full.
- Not assets: 340 of every 640-byte stage unit at $44B08 is restart data read only when respawning there; the
  5th-loop game-over code ($192A); small bits of code/tables. Data beyond unit $63 ($5C000-$61540): unknown.
- Focus speed 13 ($0D) chosen after playing 10 and 13 (focus moves ~47 px per 30 frames vs ~65 rapid). Build 8CA2E8F8.
- SPEED_TOP (trial): Redux top speed. 0 = original (17-22-29-38). $1D: maxed at 29, further S chips = 5000
  (49A99A5D). $21: last step 29->33 (C201F6C3). Checked in mdsim by collecting a stage 1 S chip at each speed.
- Item drops: carriers take items from one 60-entry rotation at $4008 (pointer $FF00AC, set at game start,
  never reset): speed 17, P 15, red 8, green 7, blue 6, bomb 6, life 1.
- SMART_DROPS (trial `tatsujin ajax rev (item drops).bin`, 7F78D911, with CHIP_DROP_HALF=0, 3 chips/level):
  in CHIPDROP, an item you can't use becomes one you can: speed at top -> bomb; P chip with weapon maxed and
  stock full -> bomb; own-colour weapon -> P chip (bomb if P is useless too); if bombs are already 10, the item
  is kept (5000 as before). Checked in mdsim on stage 1 carriers: normal state = the rotation with every P chip
  dropping and own-colour red -> P; maxed red at top speed with full stock = every useless item -> bomb.
- Fixed: CHIP_DROP_HALF=0 used to fall through into "no item" (every carrier empty).
- Top speed 29 (SPEED_TOP=$1D) approved after playing 29 vs 33. Release 49A99A5D. Item-drop trial: "gets a
  little out of control" (playtester), not approved as built.
- Item drops trial 2 (`tatsujin ajax rev (item drops 2).bin`, 0A4E1C0D): CHIP_DROP_HALF kept, CHIP_GAP_ITEM=12
  (the skipped P-chip carriers drop a speed chip, i.e. 5000 at top speed), SMART_DROPS + SMART_GENTLE (only
  own-colour weapon -> P chip, and only while a P chip is usable; no bombs). Trial 1 gave 10 bombs, 4 stocked P
  and 4 lives by the start of stage 2 (playtester's photo). mdsim, stage 1 carriers: release = speed P blue
  green bomb P speed red speed; trial 2 = speed P speed blue green bomb P speed P(red) speed speed.
- BUG FIX (found in play: "speed goes to the new max with one chip"): SPDCHIP computed the next step with
  move.w d0,d1 / lsl / divu #6,d1 without clearing d1's upper word; divu divides 32 bits, overflowed, left d1
  large, and the code jumped to top speed. Now moveq #0,d1 first. mdsim tests had passed because d1 happened
  to be clear. Lesson: clear the whole register before divu. Release 1F607A96.
- CHIP_PATTERN: which P-chip carriers drop ('10' every other = release; '10110' = 3 of 5, about 5 carriers per
  level, the original's pace). Item drops trial 3 (`(item drops 3).bin`, 25705721) = '10110' + gap carriers
  drop speed + gentle swap. Playtester on trial 2: P chips need to come "very, very slightly" more often.
- SPEED_OPTION (trial `tatsujin ajax rev (ship speed).bin`, 7A3279C9; row under HITBOX): Options row SHIP SPEED 1-5 (= the
  original's five levels 13/17/22/29/38, default 3 = 22), stored as (level - default) mod 5 in RAM_SPEEDSEL
  $FF1C71 so power-on 0 is the default; kept on soft reset. The ship spawns and respawns at that speed; every S
  chip gives the 5000 bonus. The copyright lines are blanked while Options is open (EXIT restores them).
  Checked in mdsim: settings 3/2/4 -> 22/17/29 at start, unchanged by an S chip (+5000), and after a death.
- APPROVED (playtester): item drops trial 3 (CHIP_PATTERN '10110', CHIP_GAP_ITEM 12, SMART_DROPS + SMART_GENTLE)
  and the SHIP SPEED option (SPEED_OPTION). Both now default. Release 0FA19337. SPEED_TOP stays at $1D but only
  matters if SPEED_OPTION is turned off.
- P-chip stock cap removed (CHIP_STORE_CAP=0, playtester: "no reason to cap"). Stock grows as in the original;
  the HUD column shows at most 10. With no cap, an own-colour weapon item always becomes a P chip. Checked in
  mdsim: maxed red with 12 stocked -> P chip -> 13. Release F8C15FA5.

## Menu buttons (MENU_BUTTONS, trial `tatsujin ajax rev (menu buttons).bin`, 8FB666BF)
- Sega standard, as in Phantasy Star III / Shining Force / M2's Fantasy Zone: A or C confirm, B cancels.
  Pad byte: A bit 4, B bit 5, C bit 6, Start bit 7. `edges()` folds A/C into the Start bit, so every
  "Start" check in the menus takes them; `cancel(lab)` sends B to EXIT (Options, Training), the music
  player's exit (stops the track) and the pause menu's RESUME. The title menu ignores B.
- Pause B: sets RAM_BLOCKB first, so the held B can't fire a bomb on resume (BOMBIN clears it on release).
- GAME START and Training START wait until A, C and Start are all up before $924: the difficulty screen
  records every input change for the secret codes. The difficulty screen itself stays Start only.
- MENU_BUTTONS=0 builds the release byte for byte (F8C15FA5).
- mdsim (/tmp/mbtest.py): A opens Options, C toggles, B back; C opens Training, B back; A plays, B stops and
  exits Music; A on GAME START and C on Training START reach a game; pause B resumes with B held 150 frames and
  no bomb, the next B press bombs; A on RESUME resumes.

## Focus over rapid (FOCUS_OVERRIDE, trial `tatsujin ajax rev (focus override).bin`, C3E9E775)
- Modern-STG grip: hold C, tap A to focus. With the switch on, A held = focus whether or not C is held:
  FOCSPD, the red focus bonus, blue's focus bonus (and the unused blue penalty) drop their "and not C" test;
  green's rapid bonus now needs C held and A not. Fire rate is the same either way.
- mdsim, stage 1 boss, 10 s at P3, executions of the bonus path (sh_ga red/green, sh_bb blue):
  v1.0: R C 0 / AC 0 / A 465, G 270 / 270 / 0, B 0 / 0 / 2381. Trial: R 0 / 465 / 465, G 270 / 0 / 0,
  B 0 / 2381 / 2381. Ship moves 82 px per 30 frames on C, 48 on A; A+C 82 in v1.0, 48 in the trial.
- FOCUS_OVERRIDE=0 builds the release byte for byte.
- Combined trial `tatsujin ajax rev (menu buttons + focus override).bin` (MENU_BUTTONS=1 FOCUS_OVERRIDE=1), E38EC27F,
  at the playtester's request. mdsim: the menu-button checks all pass; focus override matches the single trial.
- Fix (v2 combined trial, 3AD7A76D): E38EC27F left the difficulty screen Start-only, and its GAME START wait
  (until A, C and Start were up) broke the ending code, which needs A+B+C held on arrival (mdsim: code failed
  in E38EC27F, works in the release and in v2). Now: A or C confirm only when pressed on their own (no other
  face button held) in every menu; GAME START waits for Start only while B is held (the code posture), else
  for A, C and Start; the difficulty screen ($A36, DIFFOK) starts on Start or A/C alone. The code never
  presses A or C alone, so it still matches (tested: hold A+B+C from the title screen, and A+B+C pressed in
  the menu). Title screen and continue screen ($D50) are still Start only (original code).

## Training SPEED (TRAIN_SPEED, needs MENU_BUTTONS) and difficulty-screen B (MENU_BUTTONS)
- Trial `tatsujin ajax rev (menu buttons + focus override + training speed).bin` (all three switches), 6ADA2D1E.
- Training rows: STAGE POINT WEAPON POWER SPEED RULES START (layout B, playtester's pick 2026-12-03): no EXIT
  row, B backs out. RAM_TRSPD ($FF1C72) = level 0-4, copied from the Options SHIP SPEED each time Training opens;
  a training run (RAM_INTRAIN) spawns and respawns at it. Under ORIGINAL rules the row shows '-' and Up/Down skip
  it (the original's own speed applies). '-' is tile $083 (never written on the title; the pause menu borrows it
  in play), loaded with a dash when Training opens.
- Difficulty screen: B pressed on its own clears the EASY NORMAL HARD row and goes back: to the title menu from
  GAME START, to Training (cursor on START) from Training. The ending code never presses B alone.
- mdsim (/tmp/v3test.py): all checks pass - SPEED starts at the Options level, Right -> 5, Options untouched;
  ORIGINAL shows '-', Up/Down skip it, wraps; ORIGINAL training game $0D, Ajax SPEED 5 game $26, normal game
  Options speed $16; difficulty B -> title menu (GAME START still works), -> Training on START (START works);
  B on Training -> title menu. Ending code: works (both flows). Menu-button checks: all pass.
- With every trial switch off the build is still the v1.0 release byte for byte.
- Playtester (2026-12-03): respawning in a training run keeps the SPEED set in Training (not caught in mdsim).
- 2026-12-03: playtester approved menu buttons, focus over rapid and Training SPEED. All three are now the default:
  md/patch/tatsujin_ajax_rev.ips and the patcher (docs/) give 6ADA2D1E (= the last combined trial), checked by an
  independent IPS apply. The v1.0 GitHub release (F8C15FA5) is unchanged until a new release is made.

## Music player: a new pick takes over (MU_SWITCH, trial `tatsujin ajax rev (music switch).bin`)
- Playtester: with a track playing, picking another on TRACK and pressing A should play it. The player already
  sent the new id, but the sound driver ignores a music request while music is playing (mdsim audio: after
  switching, the output still matched the old track, 0.94-0.95 spectral match, for A on TRACK and for PLAY).
  Fix: mu_play sends $FE (stop all sound) first. mdsim: A on TRACK and PLAY now match the new track (0.999),
  A on the playing track restarts it. Play-all's advance goes through mu_play too: forced early in mdsim, v1.0
  kept the old track and the fix switches (0.999).
- Overlap check (playtester: restart as often as you like, but never two copies at once). mdsim, 504CD3E2:
  9 presses of A on the playing track 4/10/30/90 frames apart, then 3 s: spectrum matches one clean start
  (0.997-1.000) at the same loudness (RMS 3454-3487 vs 3460); 7 quick switches 1<->2 ending on 2: 0.999, RMS
  5282 vs 5359; 40 presses in 10 s: peak 50 ms loudness 4582 vs 4945 clean, no clipping. Two copies would
  add up louder. The driver has one music sequencer, and every start now stops it first.
- 2026-12-04: playtester approved ("music player seems golden"). Default on: IPS and patcher give 504CD3E2.

## Music player rows + play all (MU_ROWS_FIX, MU_ALL_FIX; trial `tatsujin ajax rev (music rows + play all).bin`, 24A07B9E)
- Start/A/C on MODE or TEMPO now change the value (as Right does, like Options) instead of restarting the track.
- The play-all counter used to run only in ALL mode, so ONE -> ALL mid-track waited a full track length from the
  switch. It now runs whenever a track plays; in ONE it drops back one loop (MULOOP) each time it reaches the end,
  so it stays on a loop boundary, and jingles hold at their end. ONE -> ALL moves on when the current pass ends.
- mdsim (/tmp/mftest.py): A/C/Start on MODE/TEMPO send no sound request and toggle; A on TRACK still plays;
  ONE -> ALL at 3000 frames moved on at 5839 (pass end 5838 at the default 50 Hz tempo, counter +5 per frame),
  at 6000 frames at 8758 (8756); MISS finished in ONE moves on at once. Menu-button checks pass.

## Start sound (START_SFX=13, trial `tatsujin ajax rev (music rows + play all + start sound).bin`, 82F406DB)
- Playtester: the power-level-up sound ($0D; $0C = P chip, $0E = max power, from $3B38-$3B6E) as the difficulty
  is picked, in the black screen before play. Ajax rules only, not Training. Played from DIFFOK's confirm path.
  (A first try at the first spawn was inaudible: the LAUNCH jingle takes the channel.)
- mdsim audio, 0.1 s steps from the confirm: the effect sounds for about 0.7 s (RMS 2533-5334) before LAUNCH
  starts at 0.6 s; nothing added under ORIGINAL or in Training. Ending code and menu checks still pass.

## Left/Right values + longer start (VALUE_LR, START_HOLD; trial `tatsujin ajax rev (music + start sound + left-right values).bin`, 1C3844E2)
- Playtester: the start sound felt truncated (LAUNCH comes in at 0.6 s; the sound alone runs ~0.7 s strong and
  fades out by ~1.9 s, mostly gone by 1.2 s). START_HOLD: after the sound, STARTBOMBS ($AB2) waits 40 more frames
  (only when DIFFOK played it, flag RAM_STARTSFX), stretching the still screen before launch from ~31 to ~71 frames.
  mdsim audio: the sound now plays its body and most of its fade (matching the solo recording to 1.3 s) before LAUNCH
  at 1.4 s; Original and Training audio identical to the build without it.
- Playtester: pressing a button to change TEMPO in the pause menu felt wrong. Rule now: Left/Right change values;
  Start/A/C only act. Options value rows, the pause menu's TEMPO, the music player's MODE/TEMPO ignore confirm.
  Training keeps "Start on any row starts" (an action). mdsim (/tmp/t4test.py): all checks pass; menu-button and
  ending-code checks pass.
- This trial = MU_ROWS_FIX MU_ALL_FIX START_SFX=13 VALUE_LR (START_HOLD 40).
- 2026-12-04: playtester approved the start sound ("awesome and fits well"). START_SFX=13 by default (with START_HOLD 40): IPS F0265B4F.
- 2026-12-04: playtester approved everything in 1C3844E2 (music rows + play all, Left/Right values). Default build = 1C3844E2.
- START_SFX_TRAIN (trial `tatsujin ajax rev (training start sound).bin`, A75D7145): the start sound and hold for
  Training starts too (still not under ORIGINAL rules). mdsim audio: Ajax Training start plays the sound through
  1.3 s, stage music at 1.4 s (was 0.6 s); ORIGINAL Training start and normal games identical to the default build.
- 2026-12-04: playtester approved the Training start sound ("everything is good"). Default build = A75D7145.
- README.md belongs to the playtester (2026-12-04): keep the patched-ROM CRC current, nothing else (no narrative, features, AI note); mention other needed changes instead.

## Round hitbox while banking (trial `tatsujin ajax rev (round hitbox).bin`, BANK_OVAL=7.0,7.0, A813B345)
- Playtester (2026-12-04): the narrowing hitbox feels unnecessary. BANK_OVAL=7.0,7.0 keeps the 14 px disc and the
  round dome at every bank step (MASKTAB: all four steps equal the level one; mdsim screenshots: the banked
  dome is round). Matches the arcade and PCE, where banking was dropped.

## Marker art from Aseprite (MARKER_ART=v2 with BANK_OVAL=7.0,7.0; trial `tatsujin ajax rev (new round marker).bin`, C1661B76)
- Playtester's "new round 1242026.aseprite" (14x14, RGBA) read pixel by pixel into MARKER_ARTS['v2'] as ship
  palette indices: white rim (1), dark ring (12), black ring (5), core in the weapon colours (2/3/4: they follow
  the weapon), white centre (1). His yellow (251,242,54) is not in the ship palette: nearest slot 9 ($2AE,
  orange-gold), which does not follow the weapon. One near-white pixel (255,231,231) read as white.
  Its footprint is exactly the 156-pixel hitbox disc.

## Resume countdown in the game's own digits (PM_DIGIT_NATIVE, trial `tatsujin ajax rev (game digit countdown).bin`, 524138D3)
- Playtester (2026-12-04, after a long play session, "very pleased"): the countdown should use the game's numbers
  at their own size. The score and the continue-screen countdown use the 8x8 font digits ($3B4.. in VRAM, the same
  ROM glyphs as PM_DIGIT); the countdown doubled them to 16x16. PM_DIGIT_NATIVE puts the 8x8 digit centred in the
  same 2x2-tile block (see-through edge as before). mdsim screenshots: 2 and 1 at native size, centred where the
  big digits were.
- Marker art v2: playtester "not totally sold"; stays a trial, default unchanged.

## Music player names (MU_NAMES; trial `tatsujin ajax rev (track names + game digit countdown).bin` with PM_DIGIT_NATIVE, DAE66189)
- Playtester (2026-12-05): use the official names; he verifies by ear. Same IDs as the arcade, album order:
  $1C BRAVE MAN (MD's LAUNCH), $01 FAR AWAY, $02 SALLY, $05 HOPE, $04 FRIEND, $03 UNKNOWN, $06 CRISIS,
  $1D RECOLLECTION (game over), $1E DOWN FALL (MD's ENDING; to confirm by ear), $21 AGAIN (continue), $1B MISS last.
  On MD Brave Man is its own track (the arcade player plays $1C+$01 together as BRAVE MAN~FAR AWAY).
- mdsim: all 11 names drawn; A on each queues stop + its id; play-all moves BRAVE MAN -> FAR AWAY after 1023 frames.
