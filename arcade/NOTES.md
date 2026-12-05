# Tatsujin Ajax Rev. (arcade) - reverse-engineering notes

MAME set `truxton` (Toaplan TP-O13B, 1988). All addresses are 68000 addresses in the
interleaved program image unless marked Z80. MD facts (`../md/NOTES.md`) are only a guide.

## ROM set
| File | Role |
|---|---|
| b65_11.7k | 68000 program, even bytes (high byte of each word) |
| b65_10.7l | 68000 program, odd bytes |
| b65_09.2f | Z80 sound program (16 KB) |
| b65_05-08 | FCU sprites (gfx1 in the MiSTer .mra) |
| b65_01-04 | BCU tiles (gfx2) |
| b65_12/13 | PROMs |

Program image = interleave(b65_11, b65_10), 256 KB, $000000-$03FFFF, fully mapped in MAME and in
the MiSTer Toaplan V1 core (Truxton: `prog_rom_cs = m68k_cs('h000000, 18)`; Zero Wing uses 19
bits = 512 KB). Reset: SP $084000, PC $0001A4.

## Checksums (all reproduced by tools/checksums.py)
- Boot ROM check `$503A` (label text "ROM_CHECK" left in the code at $506A): per chip, two
  segments ($0-$ABE7, $AC00-$3FFF7), movep.l sums; table $ABE8 holds the negated sums.
- Four hidden in-game checks, a few words per frame from a RAM pointer (cleared to 0 when done):
  - `$1320` (ptr $81CB0): acc += w0, one word per call to $3FFF8, expected $3FFF8. Fail: bne $22BA
    (jumps into the sprite-list writer with garbage registers). First completes in loop 2, which
    is why a one-loop test never sees it.
  - `$3088` (ptr $81CB6): acc -= w0 & w1, 4-byte steps to $3FFF8, expected $3FFFA. Fail: jmp $0.
  - `$43D6` (ptr $81CBC): acc ^= (w0|w1)+w2, 6-byte steps to $3FFF6, expected $3FFFC. Fail: bne
    $2E3A (adds d0 to RAM words: quiet corruption).
  - `$4C96` (ptr $81CC2): acc += (w0-w1)*w2+w3, 8-byte steps to $3FFF8, expected $3FFFE. Fail: reset.
  - First completions seen in an invulnerable game from boot: frames ~32k ($4C96), ~42k ($43D6),
    ~62k ($3088).
- Build order: boot table first (the hidden checks sum over it), then the four hidden values at
  $3FFF8-$3FFFF (no check sums over them; the boot check stops at $3FFF7).

## Inputs
- Z80 `$006B`: INI loop over port table at Z80 `$0085` = 40 50 70 20 00 10 -> shared RAM Z80
  $8003-$8008 = 68000 $180006/8/A/C/E/$180010 (DSWA, DSWB, TJUMP, SYSTEM, P1, P2). Whole bytes,
  no masking.
- 68000 vblank (`$132-$16E`) copies them to $81B7E (SYSTEM), $81B78 (DSWA), $81B7A (DSWB),
  $81B7C (TJUMP), $81B82 (P1), $81B84 (P2). `$2846` builds the player input words at $81880
  (P1/P2 swap on bit 6 of $81D01; upright cabinet ORs both sticks).
- P1 bits: 0 up, 1 down, 2 left, 3 right, 4 shot, 5 bomb, **6 = button 3** (unused by the game,
  wired as BUTTON3 on other Toaplan V1 boards).
- MiSTer core (va7deo/zerowing, zerowing.sv): `p1 <= {1'b0, p1_buttons[2:0], R, L, D, U}` for every
  game, so the third mapped button already sets bit 6. Stock .mra names it "-".
- MAME's truxton driver uses `toaplan1_2b` (no button 3). The test MAME here includes
  `toaplan1_3b` instead (one-line local change).

## DIP and region
- Region = territory jumper (TJUMP bits 0-2), 0 = Japan: TATSUJIN title, notice screen, 6-letter
  initials. MAME default is 2 (Europe); tools force 0.
- Service Mode (DSWA bit 2, copy $81B79 bit 2): in the title loop ($9F4) enters test mode; in the
  player-hit routine ($517E) makes the player invulnerable.
- Dip Switch Display (DSWB bit 6) pauses the game while playing.

## RAM (verified with per-frame peeks through a game)
- Work RAM $080000-$083FFF. No absolute references above $81D69; $81D6C-$81F91 stayed zero through
  two loops. New variables live at $81F00+.
- Player object $81820 (a6 in the player routine $5AA0):
  +$04 Y, +$06 X (8.8; Y grows upwards on the rotated screen, X to the right)
  +$10 movement speed this frame (+$34 plus a 0-3 diagonal adjustment, $5BB2)
  +$1B flags: bit 2 shot request, bit 3 bomb request, bit 4 power maxed
  +$20 next weapon, +$22 weapon: 0 red, 8 green, $10 blue
  +$24 power 0-1 (+ flag bit 4 of +$1B = level 3), +$26 bombs (max 10)
  +$28 shot repeat counter, +$2A bomb repeat counter
  +$34 speed level: 13, 17, 22, 29, 38 (S item: speed*8/6; at >= 33 the item gives the bonus)
- $818C2 movement mask word (a5 in the player routine).
- $81D16 lives in reserve (2 at start = 3 lives). 1UP items add 1/2 ($6A08).
- $81D1C progress (one count per scroll unit, loop 1 ends near $60), $81D1E rank-freeze flag?,
  $81D20 rank base, **$81D22 rank** = min(24, progress/2 + base) ($1BF2; also $1DDA).
  Base at game start ($FDC): table $130C by DSWB bits 0-1: B 4, A 0, C 8, D 12; outside Japan
  (TJUMP != 0) base >> 2. Rank feeds enemy fire ($6BC2, $6C1A, $6D42, $6DEC).
- $81D2C P-chip counter (5 per power level, $6AF8).

## Shot and items
- Player input word built by $2846 into $81880 (P1), read at $5AE8/$5B34.
- Shot (bit 4, $5B38): a press fires; held, it repeats every 25 frames (counter +$28 runs 0..24).
  Blue fires every frame while held. Rapid fire = mashing (or MiSTer autofire).
- Bomb (bit 5): repeats every 49 frames while held.
- Item handlers (jump table $6A3C): $6A54 bomb +1, $6A70 red, $6A9A green, $6AC8 blue, $6ADC speed,
  $6AF8 P chip, $6B3A the "can't use it" score bonus (same weapon / max speed).

## Tools
- `scripts/build_mame.sh`: headless MAME with only toaplan1.cpp (~35 min on 2 cores).
- `scripts/mame.sh`: run it with `tools/mame/run.lua` and a fresh cfg each time (MAME otherwise
  saves DIP changes made by the script).
- `tools/mame/run.lua`: inputs, pokes, peeks, RAM dumps, snapshots, invulnerability, ROM coverage.
- `tools/checksums.py`: verify or recompute all four checksums.

## Coverage (two loops, invulnerable, firing; checksum reads excluded)
- 241,734 of 262,144 bytes read. Unread runs >= 256 bytes: 13, 11.9 KB, almost all code for
  screens the run never visits ($3230-$5170: test mode, notices, name entry, continue, ending...)
  and $9D32-$AC01. The big zero-heavy blocks unread in loop 1 ($2DE30-$3427F, $38A6A-$3B685) ARE
  read in loop 2: stage data, not free.
- Candidates still unproven: $A930-$ABAF (640 zero bytes, but $1F0E's table of $500-byte blocks
  points at $AA20) and $3B51A-$3B67F (99% zero; $5570 points at $3B680, $5C06 at $3B444).
- Conclusion: the stock 256 KB has no proven free block. Space must come from reclaiming
  something, or from a 512 KB program space (MiSTer core fork).

## Decisions (playtester, 2026-12-01)
- MiSTer only, program expanded to 512 KB (forked Toaplan V1 core: mister/core_truxton_512k.diff,
  one line in rtl/chip_select.v). New code at $40000+; the four hidden checks and the boot check
  only cover $0-$3FFFF and still get fixed for the hooks there.
- Controls under AJAX REV.: A (button 1) focus, B (button 2) bomb, C (button 3) rapid. Rapid fire
  built in (auto shot every 5 frames, full speed).
- Region: Japan.

## Trial build 1: focus shot (superseded by the A/B/C layout below)
- Hook A $5B34 (8 bytes -> jsr+nop): button 3 held = shot held, shot counter forced to "new press"
  every FOCUS_RATE (5) frames; sets RAM_FOCUS. Bit 6 is cleared before the direction maths.
- Hook B $5BB2 (8 bytes): speed = FOCUS_SPEED (13) + diagonal adjustment while RAM_FOCUS.
- Code at $32200 (zero block $321B0-$32BFF): WRONG, read in loop 2 (stage data). Must move.
- MAME checks (trial build CRC program 7E24BD32): focus fires every 5 frames; ship moves $D0/frame
  with speed level 38 poked; invulnerable 140k-frame run: all four hidden checks completed and passed
  (frames 33877-132178), loop 2 started normally.

## Trial build 2: A focus / C rapid, code in the expansion
- Hook A now: button 1 = focus (RAM_FOCUS=1, auto shot), button 3 = rapid (auto shot), shot every
  SHOT_RATE=5 frames; code at $40000 (100 bytes).
- MAME (local `tatsujinar` driver, 512 KB): A held with speed level 38 poked moves $D0/frame and
  fires every 5 frames; C held moves $260/frame and fires every 5 frames.

## Ruleset values (trial build 3)
- P chips per level: `moveq #5,d1` at $6AFE (chip handler $6AF8), `cmpi.w #5,(a0)` at $51EE (death
  clears a full counter), `cmpi.w #4,($81D2C)` at $68C8 (immediate at $68CA) (the P item shows sprite $95 instead of $88 when the
  next chip completes a level). HUD $2780 draws one box per stored chip; $27AA clears 4.
- Power: +$24 goes 0 -> 1 -> 2; on the last level-up the handler sets the max flag (+$1B bit 4) and
  leaves the counter full, so later chips hit `beq $6B3A` = the 5000 bonus. The arcade has no
  chip stock (MD stores chips after max and converts them back into levels on respawn).
- Spawn speed: player template $5E20 (64 bytes, copied on every spawn at $5924): +$10 at $5E30 and
  +$34 at $5E54, both $0D. Bombs at start: +$26 at $5E46 = 3.
- Bomb: objects at $80AE0 (2 slots of 256 bytes); lifetime counter +$1A, ends at `cmpi.w #$40` ($662C).
  Frames 0-23 launch, 24+ blast (animation cycles on counter bits, no table overrun). Ajax Rev.: $48.
- MAME check (rapid held, invulnerable): spawn speed $11; S items 17 -> 22 -> 29 -> 38; power up on
  the 3rd chip (frame 15036) and maxed on the 6th; bomb counter reached $48.

## Enemy HP and damage
- Spawn ($85E2): HP +$1C = word from a per-type table indexed by weapon (`ror #2` of $81842: red,
  green, blue words), so every enemy has three HP values, one per weapon (as on the MD).
- Big enemies ($8286, once per object via bit 0 of +$1A): HP += HP * power / 2 -> 2 : 3 : 4 for
  power levels 1 / 2 / 3 ($829E), then +$2C/+$40/+$44/+$48 cleared.
- Damage: collisions put this frame's damage in +$2A; $82CE adds it to +$2C; death when
  +$2C >= +$1C ($82D8, sets +$18 bit 6). +$18 bit 6 is also set in other states, so it is not a
  death test on its own. At 1/4 HP left (and +$20 > $43) +$1A bit 1 is set (damaged look).
- tools/mame/boss.lua tracks every enemy initialised at $82A8 with HP >= TJ_MINHP: forces weapon
  and max power, keeps the ship TJ_DIST px under it, logs frames from first damage to death.

## Boss kill times, baseline (2026-12-01)
Trial build 3 (no damage changes yet, so focus and rapid are identical here; shot every 5 frames),
power 3, invulnerable, ship kept under the boss (scripts/boss.sh). Frames from first damage to
death; seconds at 57.61 Hz. Stage bosses on the Japanese board are the $82A8 objects at progress
17, 39, 57, 77, 99 (loop 1).

| Boss (HP red/green/blue) | Red at 80 px | Red at 24 px | Green | Blue (locked: 2 s sweep) |
|---|---|---|---|---|
| 1 (768 / 448 / 8192) | 427 | 255 | 452 | 844 |
| 2 (1664 / 832 / 12288) | 973 | 550 | 825 | 1253 |
| 3 (1920 / 768 / 12288) | 1210 | 634 | 771 | 1247 |
| 4 (1536 / 768 / 14336) | 859 | 502 | 768 | 1457 |
| 5 (1792 / 768 / 12288) | 2059 | 1187 | 1454 | 4377 |
| **Total** | **96.0 s** | **54.3 s** | **74.1 s** | **159.3 s** |

- Red HP is exactly the MD's / 0.75 (MD 576/1248/1440/1152/1344), as the MD's x3/4 note says.
- Same order as the MD original (MD: green 48 s, red 64 s at range / 32 s point-blank, blue 87 s):
  green first, red second (best point-blank), blue last. Blue is relatively worse here (2.1x green;
  MD 1.8x). Blue's boss 5 (4377 frames) is an outlier to check: probably streams losing lock-on.
- Mid-size $82A8 enemies also logged in /home/claude/boss_w*/boss.txt runs (not kept).

## Hitbox (trial build 4)
- Screen scale: one position unit (8.8 integer part) = 2 screen pixels (screen x = 2*X,
  screen y = 320 - 2*Y). The player position is the visual centre of the ship sprite.
- Collision ($1980-$1AE8, a4-relative object lists): every object has a hit descriptor word
  (player: $81838 = +$18) with fields at -20 Y, -18 X, -16 up, -14 down, -12 right, -10 left
  extents. $1AF0 = box vs box, $1B36 = point (a6) in box (a5); both return C set on a hit.
  Player paths: $1A1C and $1A48 enemy bodies (box-box, player in a6), $1A98 enemy bullets
  (point in the player's box, a5 = player), $1AD2 more bodies (a5 = player). $1A76 is item
  pickup (player in a6 on $1B36): kept as the original box.
- Original player box (template +8..+E): up 5, down 6.5, right/left 5.5 units = 22 x 23 px
  (11 left/right, 10 up, 13 down): the same as the MD.
- Ajax Rev.: both tests are copied to the expansion; their entries jump to wrappers. With the
  player involved the original box is the prefilter and a disc test decides: radius $380 units
  (7 px), against the bullet point or the nearest point of the other object's box.
- MAME check (40k frames, invulnerable, rapid): bullet hits all within 3.5 units of the ship
  centre (was up to 5.5 x 6.5); body hits all within 3.4 units of the other box. Hits per run
  1363 -> 362 bullets.
- Still to do: the banking oval (14 -> 12 -> 10 px wide) and the marker art.

## Hitbox marker and banking (trial build 5)
- Sprites (FCU): 256 slots x 4 words: tile (bit 15 = hidden), attr (priority 15-12, size-LUT index
  11-6, palette 5-0), hw x, hw y (pixel = bits 15-7). Drawn front to back: a higher slot is in
  front at the same priority. Hardware orientation: screen x = hardware y; hw x = game Y,
  hw y = game X (positions in 8.8 units, 1 unit = 2 px).
- Ship: player routine $5C5A picks the pose from the bank counter +$2E (0-7 level, 8-15 slight,
  16-20 full; table $5E60: tiles $00/$10/$20 one way, $30/$40 the other, 4x4 tiles each) and the
  box extents from $5E78 (5.5 / 4.5 / 3.5 units wide); +3 low byte = palette by weapon; $5CA0
  bsr $2262 writes it to slot +$1E = $394 (229), flame in 230.
- Free for us (60k frames of play, invulnerable): sprite slots 0-15, 117-204, 232-255 never
  touched; sprite palettes 11, 12, 44-63 all zero and unused; sprite tiles $3E02-$3FFF blank.
  Size LUT entry 2 = $22 (2x2 tiles).
- Marker: slot 240, palette 63, tiles $3F00-$3F0B (3 x 2x2: level / slight / full bank, the
  dome 14 / 12 / 10 px wide along hardware y). Drawn after the ship at $5CA0; hidden unless the
  ship tile is < $50 (explosion, invisible respawn frames); cleared at the start of the death
  explosion ($51CC, next to the flame clear). Palette entries 1/2 (core) rewritten every frame
  from the weapon (+$22), 3 rim, 4 outline, 5 inner ring.
- MiSTer: sprite ROMs are at romdata $180000, 32-bit interleave b65_04/03/02/01, patched by the
  .mra like the program. MAME test set: patched sprite chips (CRC warnings are expected).
- Banking also narrows the hit disc: |dx| scaled by 7/6 (slight) or 7/5 (full) before the test.
- MAME checks: marker centred on the hit disc, follows weapon colour (ship palette changes too),
  narrows while banking, hidden during the explosion, back after respawn; 40k-frame run clean.

## Marker frames by direction (2026-12-01)
- Five frames (tiles $3F00-$3F13): level, slight left, full left, slight right, full right. The
  direction is the ship's own flag, +$1B bit 1 (set = banking right on screen; $5C76 picks the
  ship tiles $30/$40 with it, $10/$20 without). Cosmetic only: the hit disc ignores direction.
- MAME check: a mark drawn on the right-bank frames showed while moving right, not while moving left.

## Ship speed and item drops (trial build 7, MD decisions)
- SHIP_SPEED (default 3 = 22): player template speed words $5E30/$5E54 (spawn and respawn); the S-chip
  handler's `cmpi.w #$21,d0` at $6AE2 becomes `cmpi.w #0` so every S chip gives the 5000 bonus.
  Focus still moves at 13. An Options row (1-5) comes with the options menu.
- Carrier items: 60-entry rotation at $6F1A (words: 8 bomb, 9 red, 10 green, 11 blue, 12 speed, 13 P,
  2 = 1UP; same counts as the MD), pointer $818B2 (set at $1C12). $6EF8 stores the next one in 25(a6);
  called at carrier spawn ($6F9E) and at death ($6FC8, then ori.w #$9130,24(a6) makes the item).
  Item pickup handlers: jump table $6A3C indexed by type (see Shot and items).
- DROPS: $6EF8's entry jumps to a wrapper that runs a copy of the original, then: a P chip follows
  CHIP_PATTERN '10110' (P, speed, P, P, speed; counter RAM_DROPIDX $81F04), and a weapon item of the
  current weapon's colour becomes a P chip. The arcade keeps no P-chip stock, so a P chip at max power
  gives the 5000 bonus, as the own-colour weapon did.
- MAME check (30k frames, red, rapid): P carriers gave P S P P S P S P P S; red items -> P chip while red,
  stayed red while green; speed stayed 22 through every S chip.

## Weapon bonus, blue boss HP, bomb (trial build 8)
- Player shots vs big enemies ($1800-$187E): list at $80D78 (60 shots, 20 for green), each hit
  `addq.w #1,18(a6)` on the enemy descriptor (= +$2A, damage this frame). Small enemies die on any
  hit. Hook $1842: +1 hit per BONUS_N (4) hits: red/blue while focusing, green while not.
- Enemy HP at spawn: $85EA `move.w 0(a1,d0.w),28(a6)` (d0 = weapon ror 2, blue = 4; type in +$20).
  Boss types are the MD's: $52 S1, $4F S2, $56 S3, $53 S4, $57 S5 (confirmed by logging every big
  enemy through a loop). Blue: their HP x BLUE_BOSS_HP (now 60) / 100 before the 2:3:4 power scaling.
- Bomb: objects $80AE0/$80BE0 (256 bytes), descriptor +$18 live from the launch ($65FC). Launch
  clears the player's collision bit (player +$18 bit 15, $65DA); the original turns it back on at
  frame 24 ($6714), when the blast starts. Bomb collisions ($18EC-$19C4, a5 = bomb descriptor,
  alternate bombs by frame parity): small enemies killed, big enemies take HP/64 per frame (HP/256
  with a flag, min 1) in +$2A, enemy bullets (24 x 32 bytes at $81538, active = $8000) destroyed.
- BOMB_SCREEN: the hitbox wrappers treat a bomb descriptor in a5 with the blast running (+2 >= $18)
  as hitting every object on screen (Y < $A000, X < $7800): same damage, whole screen.
- BOMB_GUARD: $6714 nopped; at the bomb's end (hook on the lifetime test $662C-$6635) collision goes back on (unless the other bomb
  is still out, the player is hit, or the game isn't in normal play, $81CFD = 4); every frame a bomb
  is out ($6624) all enemy bullets are destroyed.
- Game state $81CFD: $80/$A0 title/attract, $02 stage start, $04 playing, $44 dying, $00 game over.
- Bomb graphics: 4 quadrant sprites in slots 117-120, palette 34, tiles $22FC (2x2) ... $2608 (10x10)
  while it grows, then 4 blast frames of 12x12 tiles per quadrant ($266C, $28AC, $2AEC, $2D2C).
- MAME check: bomb at a busy stage 2 moment: bullets gone from the launch frame, wall turrets on
  both sides destroyed by the blast, player collision off from launch to the end.
- Free RAM moved to $83C00 (the task stacks reach down to $81F92).

## Boss kill times, trial 8 (bonus modes + blue boss HP 85%)
Same method as the baseline (power 3, ship 80 px under the boss, shots every 5 frames; blue with a
2 s sweep). Frames per boss 1-5, total seconds at 57.61 Hz:

| Mode | Boss 1 | 2 | 3 | 4 | 5 | Total | MD (Ajax Rev.) |
|---|---|---|---|---|---|---|---|
| Green rapid (bonus) | 352 | 660 | 610 | 604 | 1202 | **59.5 s** | 38.3 s |
| Red focus (bonus) | 355 | 734 | 1022 | 672 | 1289 | **70.7 s** | 51.6 s |
| Green focus | 443 | 825 | 764 | 758 | 1457 | **73.7 s** | 47.7 s |
| Red rapid | 470 | 951 | 1315 | 857 | 1657 | **91.1 s** | 63.8 s |
| Blue focus (bonus) | 582 | 858 | 989 | 993 | 3434 | **119.0 s** | 61.5 s |
| Blue rapid | 721 | 1071 | 1274 | 1242 | 3943 | **143.2 s** | 74.6 s |

- Green and red land in the MD's order. Blue is last as intended but further behind than on the MD
  (blue focus 2.0x green rapid; MD 1.6x), and blue focus is slower than red rapid (on the MD it is
  faster). Boss 5 alone is ~60% of blue's total: likely streams losing lock-on there. To check
  before tuning blue further.
- Blue boss HP is 85% (boss 1: 8192 -> 6962 at power 1 scale, as logged).

## Trial 11: bomb guard fix, damage buff, blue boss HP 60%
- BUG in trials 8-10: the bomb-end hook replaced $6632-$6639, but the blast code jumps back to
  $6636 every other frame ($6738 btst #0,$81897 / $6740 beq $6636). $6636 was then the middle of
  the jsr: `0350` = bchg d1,(a0), with a0 = $81838 left by bomb_tick, so the player's collision
  bit flipped every 2 frames during the blast (items could be collected mid-bomb, bullets could
  hit). A flip after a death or a stage change could leave collision off for good (playtester: stuck
  invincible in stage 2, no item pickups). Found with a MAME debugger trace.
  Fix: hook the lifetime test instead ($662C cmpi / $6630 bcs / $6632 clr -> jsr / bcs / nop),
  $6636 untouched. MAME: collision off from the launch frame to the bomb's last frame, back on
  the frame it ends, 80 bombs in a row.
- Hook scan (build_patch.py HOOKS vs every bra/bcc/bsr/jsr/jmp in the original ROM): no other
  branch lands inside a patched range. Run it again after adding hooks (computed jumps not covered).
- Damage: each shot hit on a big enemy adds BASE_PCT (10) or, in the weapon's bonus mode,
  BONUS_PCT (35) to an accumulator ($83C06); every 100 gives one extra hit. Small enemies die on any
  hit, so this only matters for big enemies and bosses.
- Blue boss HP 60%: blue focus 84.0 s [418, 612, 671, 706, 2430 frames], blue rapid 108.3 s
  [516, 760, 888, 878, 3196] (with +25% bonus, before the damage buff). Order as on the MD:
  blue focus < red rapid (91.1) < blue rapid. Expected with the buff (time x old/new multiplier,
  not measured): green rapid ~55, red focus ~65, green focus ~67, blue focus ~78, red rapid ~83,
  blue rapid ~98 s.

## Booster flame (trial 12, BOOSTER=1)
- Flame sprite: slot 230, drawn by the player routine right after the ship ($5CAA-$5CCA): tile $50
  on even frames ($81897 bit 0 clear), $51 on odd ones, 1x1 tile at ship (Y-$A80, X-$200). Pixels:
  $50 = 8 px long cone (rows 2-5 cols 0-7 = core), $51 = 4 px (cols 4-7).
- Hit box = the core of whichever frame is drawn: Y from ship-$A80 ($50) / ship-$880 ($51) to
  ship-$680, X ship +-$180 (trial 13: 6 px, the 4 px core + 1 px each side, playtester; was +-$100). Runs once per frame from the marker hook ($5CA0), only while the ship
  tile is < $50 (not exploding / invisible).
- Box format (from $1AF0): object +4 Y, +6 X, +8 extent toward +Y, +$A toward -Y, +$C toward +X,
  +$E toward -X (descriptor = object +$18, so -$10/-$E/-$C/-$A).
- Targets = what can ram the ship (player loop $1A0A-$1A52): big list $80618 (5 x $60,
  desc & $B800 = $9000) and small list $807F8 (12 x $40, desc & $F800 = $9000, on screen).
  List $80218 (12 x $40) never meets the player: ground targets, untouched. Enemy centre must be
  8 px (Y $400) or more behind the ship centre (MD rule).
- Big rammer base HP (stage 1-2): $43 64, $44 48, $46 128, $4E 64, $50 96 | $4B 176, $4D 224,
  $49 384, $45 640, $4A 2048. Spawn HP is scaled x(1 + power/2) at $829E; the weak test uses
  BOOST_WEAK (128) x the same factor. Weak: their HP is added to this frame's damage (+$2A), so they
  die the normal way (score, drops). Tougher: +1 hit every BOOST_EVERY (3) frames. Small: killed as
  the bomb does (bset #6, +8).
- MAME checks (invulnerable, no shooting): ship parked mid-screen, 20k frames: type $2C rammers die
  20-28 px behind the ship only with the booster on. Ship kept with a big enemy's edge at the
  flame tip: $50/$43 (HP 96/64) die in 2-3 frames, $4B/$4D (176/224) burn down in ~1000-1300
  frames (the tip only touches on $50 frames: 1 hit / 6 frames there); off: no damage. 45k frames
  of normal play clean.
- Trial 23 (playtester): the box no longer follows the flicker; it is always the long flame's core
  (ship-$A80 to ship-$680, X +-$180), so the tip hits on every frame. BOOST_FLICKER=1 restores the old box.

## Score table and training (decided 2026-12-02, not built yet)
- Anti-cheat: a game started from Training starts at 0, never enters the score table, asks no name,
  never updates the HIGH SCORE on the HUD, shows TRAINING during play, and its last boss returns to
  the training menu (no ending). (Proposed; playtester agreed to the direction, confirm the ending part.)
- Separate 20-entry table per rules; ORIGINAL keeps Taito's table untouched. The HUD HIGH SCORE
  follows the table of the current rules.
- Ajax Rev. table must be recognisable even with the title cropped out: dark purple background
  (~14,6,30), pink headers + "TOP PLAYERS", cyan ranks, white scores, "AJAX REV." in the bomb
  palette's green (72,232,152, half brightness for the shading), on the title row.
- Behind the table: bomb frames 06 + 08 (the two wide-star frames) drawn together so they form an X,
  dimmed (~18% brightness, own darkened sprite palette), centred on the table. Playtester picked this
  over the skull ("too on the nose"), the tall star and the bubble ring. Mock-up: art/score_table_mockup.png
  (left panel).

## Title menu, options, RULES switch (trial 14)
- Push-start screen (credit in): set up at $EEE, then every frame $F42 (credit line) / $F46-$F59 (ONLY ONE
  PLAYER or ONE OR TWO PLAYER, reprinted every frame) / $F5A-$F80 Start check ($F66 move.w ($81B7E),d0;
  andi.w #$60). Branch targets from elsewhere: $F42 ($D7C, $E26), $F5A ($D80, $10B8).
- Hooks: $F66 jsr menu_tick (returns the Start bits the original should see: $20 = GAME START,
  $40 = 2P start passes through, else 0). $F46-$F59 -> jsr mn_who (skips the ONE PLAYER line while the
  menu is open) + bra.s $F5A; the 12 bytes left at $F4E/$F54 hold two jmp stubs for the hitbox wrappers.
- Text layer: VRAM offset $3000 + col*$40 + (39 - row) via $100002, long attr<<16|char via $100004
  ($2BB2 does the same from the string table at $30B8: attr, offset, pointer; char bit 15 = yield a frame).
  Font codes: 0-9, A-Z = 10-35, '.' $26, '-' $28, space $2D. Palettes: $702F orange, $7030 grey.
- $2BB2 returns with $FF in d0: clear d0 before returning to the Start check (closing the menu with B
  started a game once because of this).
- Inputs: P1 $81B82 (bit 4 A, 5 B), Start $81B7E bits 5/6; the menu uses just-pressed edges.
- RAM (cleared by the boot RAM test, so every default is 0): $83C10 page, $83C12 cursor, $83C14 last
  inputs, $83C16 RULES (1 = ORIGINAL), $83C18 HITBOX HIDE, $83C1A SHIP SPEED - 3. Don't poke RAM before
  ~frame 600 in MAME tests: the boot RAM test then fails and the game hangs.
- SHIP SPEED: forced every frame from the marker hook (+$10 speed, +$34 level) under AJAX REV.; the player
  template ($5E30/$5E54) is no longer patched. The S chip test ($6ADE) is a run-time hook.
- RULES = ORIGINAL: every hook runs the instructions it replaced (o_* stubs, or copies of $1AF0, $1B36,
  $6EF8). Chips per level ($6AF8, $68C8, $51E8), S chip ($6ADE) and bomb frame 24 ($6714) became small
  run-time hooks. The marker hook only draws the ship; the marker slot is cleared at GAME START.
- The hitbox wrappers no longer hook the shared box tests ($1AF0/$1B36): only the 10 player and bomb call
  sites ($191E $1946 $1992 $19B4 $19EA $1A1C $1A48 $1A76 $1A98 $1AD2) call them, via the stubs at
  $F4E/$F54. With entry hooks, ORIGINAL lost one frame to slowdown near frame 39635 of a test run (the
  shot loops $183C/$18C2 call the box test hundreds of times a frame).
- Bug found by the stock comparison: the bra.s after the $F46 jsr landed at $F5E (mid-instruction) and
  skipped `move.w d0,(a4)` to $180004 (the credit count shared with the Z80): the credit came back.
- MAME checks: the same inputs into stock truxton and this build with RULES = ORIGINAL: identical
  (position, lives, score, state, progress, power, weapon, speed, credits) for 59,000 frames,
  invulnerable, through stage 2 and beyond; and for 29,000 frames without invulnerability (game over and
  attract included). AJAX REV. vs trial 13: identical through two deaths and game over; invulnerable,
  identical until frame 38094 (trial 13 is one frame slower there: more hook overhead). Menu: open,
  cursor, every value, B back, B close, GAME START, checked with snapshots.

## Title logo subtitle (trial 16)
- The TATSUJIN logo is text-layer tiles drawn by $2C58 (Japan: one 28x12 block from offset $3064, tiles
  $15D0+, palette 2, rows 3-14). Callers: $E10 (attract title), $F04 (push-start screen), $47B8, $4926.
  $2C8E (the block loop) is also called from $304C, so only $2C58-$2C61 is patched: jmp logo_wrap, which
  runs a copy of $2C58-$2CAF and then prints "AJAX REV." at row 14, col 18 (grey). Shown under both rules.

## Pause (trial 17)
- Scheduler loop $1C4-$23E: $21E-$231 was the DIP pause (skipped on the title, $81CFD bit 7; DSWB bit 6
  read straight from $180009 in a busy loop). Now jsr pause_hook + bra.s $232: same DIP pause, plus
  Start (edge) when $81CFD = 4. ORIGINAL: plain pause until Start again. AJAX REV.: menu.
- One stack: the scheduler runs on SP $82000 and the tasks (incl. the flow task $21, which blocks in
  $26C2 frame waits on the title) are plain jsr calls from it. Code at the scheduler level must not
  yield.
- Frame wait while paused: like $26C2, write 1 to $140002 (the vblank IRQ acks with 0 and stays off
  until re-armed), then wait for $819D6. Inputs keep updating (the IRQ copies them).
- The vblank IRQ runs collisions: $17C bsr $2F40 / bsr $1800 -> jsr irq_col, which skips $1800 while
  RAM_PAUSED ($83C1C). Without this a bomb would keep damaging enemies during the pause.
- Dimming: palette RAM is not refreshed by the game each frame, so it is saved and halved in place
  ($144000 background except text palettes $2F/$30, $146000 sprites; (w >> 1) & $3DEF) and copied back.
  Text rows 13-20 are saved from VRAM (readable via $100004, as $2C18 does) and restored.
- RAM for the saves: $82800-$83BFF (never read or written after the boot RAM test, MAME map with read
  and write taps). $82000-$827FF is NOT free: task 2 (stage scroll, $2042) reads a pointer table at
  $82000 written during boot. The first pause build saved palettes there and crashed at the next stage
  load (the attract demo after TITLE). Write-only maps that start after boot miss this.
- TITLE: jsr $C6A (the game's own "everything off": tasks 1-$21 killed, object RAM $80000-$818BB
  cleared, sprites off), sound commands $9E/$A1 (as the game-over path $B8C), bclr #0 of $81CFD and
  $81D01 (as $B9C), then jmp $9CA (where game over enters the title, $BCA); its bra $2624 recreates the
  flow task and returns to the scheduler. Credits are untouched.
- MAME checks: pause/menu/cursor/RESUME countdown/B resume with snapshots; palettes after resume equal
  to before (except palettes 0 and 23, which the game animates); TITLE -> title -> coin -> new game runs;
  ORIGINAL plain pause; ORIGINAL still identical to stock truxton for 59,000 frames.

## Score tables (trial 18)
- Table RAM ($94C builds the defaults once at boot): $819DE top score (BCD, shown x10), $819E2 20 scores,
  $81A32 20 names (6 font codes), $81B22 20 areas (words). $16C bytes, $819DE-$81B49. HUD HIGH SCORE =
  $819DE, drawn by $2DEA at offset $32A6.
- Two tables: $9B8 (only reached by falling out of the default init) is hooked to copy the table to
  $81D8C (in the untouched $81D8A-$81F8F block, below the stack's lowest point $81F92). RAM_TBLMODE
  $83C22 says which one sits in $819DE; changing RULES in OPTIONS swaps the two blocks and redraws the
  HUD high score. Everything the game does with "the table" then applies to the current rules' table.
- Table screens: attract ($E32 handler, prints $32 TOP PLAYERS / $33 header / $2CD0 entries), game over
  ($B5C, a blocking 128-frame wait loop), name entry (task 0, $3A8/$40C: RESERVE YOUR NAME on row 4).
  All show the header "RANK" at row 7 col 2.
- Styling (AJAX REV. only) runs from the frame wait $26C2 (hooked: every frame, also inside blocking
  waits): when "RA" is at row 7 cols 2-3: backdrop (palette $30 entry 0, shared with the title) -> purple,
  saved and put back when the table goes; text attrs rewritten each frame (palettes $33/$2E -> 13 pink,
  $3C -> 14 cyan) on rows 4, 7 and the rank column; "AJAX REV. " (palette 15, bomb green) + "TOP
  PLAYERS" (pink) over the title row where the game drew TOP PLAYERS; 8 sprites in slots 192-199:
  bomb blast frames $28AC (06) and $2D2C (08), 4 quadrants each (12x12 tiles, size slot $15 = $CC, as the
  bomb: +0/+$90/+$120/+$1B0), centred at hardware (168,120), priority 4 under the text (7), sprite
  palette 62 = bomb palette 34 at 18%. Background palettes 13-15 and sprite palette 62 are empty on
  these screens; stages load their own palettes.
- Font pixels use palette entries 1-6 only; the new text palettes keep the original brightness steps.
- The attract table slides in by scrolling text layer 3: $81B92 (copied to the hardware by the vblank
  IRQ with the other layers' scroll words at $81B86) runs $8400 -> $E400, 8 px a frame. The X sprites
  use x - (scroll - $E400) in 16 bits (layer and sprite x both wrap at 512 px), so they slide with it
  (trial 19; trial 18 left them at the final place during the slide).
- MAME checks: attract table and name entry screenshots; RULES toggle swaps the 364 bytes exactly and
  toggling back restores them; after the table the continue screen / title have their own colours;
  ORIGINAL still identical to stock truxton for 59,000 frames.

## Training (trial 20)
- Progress $81D1C runs $01-$63 over the loop (+1 every 1024 frames, stops at bosses); $81D1A copies it;
  $81D1E = loop count (0 -> 1 when $63 wraps; no ending screen: loop 2 just starts).
- Death rewind $524A: table $2186, 5 groups separated by $FF, deltas -4/-3/-2/0/+1 (first match wins),
  otherwise -1 ($5298). Respawn points = every value the rewind can land on.
- Music: the scroll table $1E6A (4 bytes per progress) has the track in bits 0-2 of the 2nd word; $1DB4
  switches when it changes ($81D30 = current). Stage tracks 1/2/5/4/3 from $02/$14/$2A/$3D/$50, boss track
  6 from $10/$26/$39/$4C/$63. Boss restart points = rewind(boss start) = $E/$25/$37/$4B/$62, all still
  on the stage track. Stages for training = respawn points up to each boss restart point:
  9/11/9/8/12 points (last = BOSS).
- First spawn: $597A bset #0,$81D2F (cleared at game start, $1040); first time plays $1C + track 1
  ($59A2-$59B0), later spawns replay $81D30. Hook $59A8: the training stage's track.
- Start at a point: hook $1034 (game start clears $81D1A/$81D1C): training sets both to the point, as
  the attract demo does ($10BE-$10E6, table $1314: demos at $26/$10/$19).
- Weapon / power on the first spawn: from the marker hook (runs before its ORIGINAL early-out): +$20/+$22
  weapon, +$24 = 1 for level 2, + bset #4,$1B(a6) for level 3 (as the chip code $6B14-$6B24).
- No high score: $38E (move.l $819DE,d0 before "score > high score?") returns -1 in training.
- Game over in training: $B38 (flow task, from $A76) -> everything off, HUD redrawn ($C92), title ($9CA);
  no continue screen, no name entry ($4922).
- Restart without a credit (hold, pause RESTART): from the scheduler level, $C6A + sound stop, then the
  game's own start sequence $F96 with d1 = $10 (after the credit decrement at $F8E-$F94); its bra $2624
  returns to the scheduler. $81D2E/F is cleared at $1040, so it is a first spawn again.
- B after a hold restart: hook $5AE4 (player task: bsr $2846 builds the input word $81880 from $81B82)
  clears bit 5 while RAM_BLOCKB, until B is released.
- State byte $81CFD: bit 4 = score above the high score (set at $306). "Normal play" is
  (state & $EF) == 4. Trials 11-19 compared with exactly 4: after passing the high score Start did not
  pause (17-19) and a bomb never turned the player's collision back on (11-19: invincible for the rest
  of the game). Fixed in trial 20 (pause, hold restart, bomb end).
- RAM $83C28-$83C38 (see build_patch.py). MAME checks: menu -> stage 3 point 2, blue, power 3: progress
  $2A, weapon $10, power max; hold restart at 2 s with RESTART 2/1 shown, B muted until released; pause
  RESTART in training and in a normal game (-> training at the stage's first point, score 0); training
  game over -> title with the HUD restored and the high score untouched; stage 5 BOSS point -> boss ->
  loop wrap -> title; bomb collision restored with the high-score bit set; ORIGINAL identical to stock
  for 59,000 frames.

## Rank on the HUD (trial 21)
- Rows 0-1, cols 21-27 (empty in the stock HUD): row 0 "R-S" (round = $81D1E + 1, stage = the training
  progress -> stage table), row 1 "RANK nn" ($81D22, 00-24 = min(24, progress/2 + base)). Palettes $7031
  (as "1P"), $7035 (as HIGH SCORE), $7030 digits.
- rk_tick runs first in the scheduler hook ($21E) every frame. Drawn only in play ((state & $EF) = $02,
  $04 or $44) under AJAX REV.; otherwise erased once, including in the HUD rows the game saved at $81BB0
  (game over saves rows 0-1 with $2BF4 and restores them with $2C26 on the next screens; without that the
  text came back on the continue screen, title, attract and score table).
- MAME: rank 04 -> 09 -> 15 and stage 1-1 -> 1-2 follow the RAM; game over / continue / title / attract /
  table screens clean; ORIGINAL identical to stock for 59,000 frames.

## Sound commands (music player groundwork)
- Commands go through $2ED0 into the queue $81B96 (12 words); the vblank IRQ ($2F40) writes the head to
  $180000 for the Z80 when $180001 reads $FF. Writing the queue directly bypasses the attract-sound DIP check.
- MAME sweep (one command per run on the silent push-start screen, queue blanked afterwards, 90 s WAV):
  looping music $01-$06 (stage tracks 1 / 2 / 5 / 4 / 3 by $1E6A, $06 = boss); one-shots $1C 16 s (played
  before track 1 at the first spawn), $1E 34.5 s (name entry, $454), $21 14 s ($492A, name entry start),
  $1B 2.5 s ($51E2, death), $1D 2.5 s ($B08, game over), $20 2 s; $08-$27 short effects; $07, $28-$3F silent.
  $9E / $A1 / $A2 / $C0+n = control (stop / fade), not measured yet.
- Official names (PC Engine pack / OST): $1C Brave Man, $01 Far Away, $02 Sally, $05 Hope (stage 3),
  $04 Friend (stage 4), $03 Unknown (stage 5), $06 Crisis, likely $1D Recollection.
  $21 is the continue screen ($4922, called from game over at $BB6, logo + countdown).
  Arcade VGM pack / 1989 album (Toaplan Game Music Scene One, tracks 21-29): Credit ($20), Brave Man~Far Away,
  Sally, Hope, Friend, Unknown, Crisis, Recollection (game over, $1D), Down Fall ($1E, 0:36), Again ($21, 0:15).
  The miss jingle $1B has no name there. (The PC Engine sound test swaps Recollection and Down Fall.)

## Trial 22: music player
- Playtester chose the official names (suits the arcade). TRACK lists the album's 9 pieces in album order:
  BRAVE MAN (queues $1C + $01 like the first spawn at $59A2; the driver starts Far Away 21.11 s later, so it is
  BRAVE MAN~FAR AWAY), SALLY, HOPE, FRIEND, UNKNOWN, CRISIS, RECOLLECTION, DOWN FALL, AGAIN. No MISS / CREDIT.
- MAIN gains MUSIC (page 4, rows 20-28): TRACK / MODE / PLAY / STOP / EXIT. Left/right change TRACK and MODE;
  A or Start on TRACK / MODE / PLAY plays, on STOP stops, on EXIT (or B anywhere) stops and goes back.
- Play: ints off, a copy of $2F28 (queue = $FE all-off, rest cleared), the track at $81B98. Direct queue writes,
  because the push-start screen is attract for $2ED0 (DIP attract sound off drops everything, otherwise ids < $0A).
- With a credit in, the push-start screen keeps cycling title / demo / score table behind the menu. While page 4
  is open: $2ED2 jsr mu_gate drops every attract command (returns from $2ED0), and $2F28 (called on the cycle's
  screen changes, $E4C / $1058) does nothing. Both pass through unchanged on every other page and in play.
- Loops measured from the 8 kHz MAME WAVs by waveform cross-correlation (3 s reference, r 0.94-0.99, same result
  from 4 reference points): 01 50.03 s, 02 61.88, 03 57.93, 04 53.32, 05 42.13, 06 36.86. No intro detected.
  One-shots (first to last sound): 1B 2.34, 1D 2.38, 21 13.58, 1E 34.23, 1C 15.80. ALL length = 2 loops or
  end + 1.5 s, in frames at 57.61 Hz (mu_lens), counted in the vblank hook (irq_col) while ALL is on: the
  title/demo cycle skips the $F5A Start check (so menu_tick) for ~60 frames at each screen change, the IRQ only ~2; RAM $83C3C track, $83C3E ALL, $83C40 playing, $83C42 count.
- MAME checks: menu -> MUSIC -> STAGE 1 plays and runs unbroken across the demo cycle's screen changes
  (queue log: nothing else queued); BRAVE MAN queues $1C, $01 and Far Away follows; ALL advances at the
  table length (+2 frames) and wraps; B stops ($FE) and the demo's own sounds resume on the main page. RULES = ORIGINAL vs stock
  truxton: identical for 60,000 frames including the sound queue words.

## Trial 24: item pickups during bombs (playtester report)
- Report (second tester, trial 23): stage 3, the stretch with many bomb items: some could not be picked up,
  on and off. Cause: since trial 8 the bomb launch clears the player's collision bit (player +$18 bit 15)
  until the bomb ends, and that bit gates item pickups too ($1A76). The original only clears it for the
  24 frames before the blast; ours kept it off for the whole 72-frame bomb, and holding the bomb button
  (a new bomb every 49 frames) kept it off for good. The earlier stuck-invincible report had the same
  root (the bit), via the trial 8-10 bchg bug.
- Fix: the launch ($65DA bclr #7,24(a5) -> jsr bg_launch) only clears the bit in ORIGINAL rules. In
  AJAX REV. the bit is never touched by bombs; instead the hitbox wrappers return "no hit" for the
  enemy-body tests (hb_boxbox, player in a5 or a6) and the enemy-bullet test (hb_point, a5 = player)
  while a bomb object is out (hb_safe: descriptor +$18 of $80AE0 or $80BE0 non-zero, live from the
  launch to the end). Item pickups ($1A76, player in a6 on the point test) are not affected. bomb_end
  no longer restores anything, so nothing can be left switched off.
- MAME check (16k frames, bomb held with 5 bombs poked every frame, rapid, moving): trial 23 had the
  collision bit off for 12,817 frames of play and collected nothing (1 chip change, 0 weapon changes);
  trial 24 has it off only during the respawn (128 frames) and collected 3 chips and 3 weapon items.
  Both lost the same single life at the same frame, between two bombs, so bomb invincibility is unchanged.
- RULES = ORIGINAL vs stock truxton: identical for 60,000 frames (the launch hook runs the original bclr there).

## Trial 25: playtester list (MAME plugin testing)
- Menu wiped by the attract cycle / TAITO logo cut in half: with a credit in, every attract screen (title,
  demo, score table) calls the Start check $F5A, so the cycle kept running behind the open menu; later
  screens wrote over the menu text (menu still open, invisible: "only Start does anything") and the
  menu's row clear cut through the TAITO logo of the demo/score screens. Fix: menu_frz at $F66 calls
  menu_tick; on the first open it kills the demo ($C6A), sounds off ($2F28), draws the push-start
  title as $ED0-$F08 ($D9E, $2BF4, $29F2, $2C26, text fill $2974, $2C26, logo $2C58, $3050, $2B92)
  and the menu, then loops on its own frame wait ($26C2) until menu_tick returns a game start (d0).
  Closing the menu leaves the PLEASE PUSH title; Start reopens it. MAME: menu open 6000 frames on the
  title, opened mid-demo (killed, title drawn), closed and reopened, GAME START and TRAINING start.
- Training started with BRAVE MAN and the launcher ship (sometimes half drawn over a later stage):
  the first spawn ($597A bset #0,$81D2F / beq $599A) takes the launch branch. tr_first: in training,
  $81D30 = the stage track and the respawn branch is taken (Z forced clear). MAME: stage 3 training
  queues $FE, $05 only; the ship flies in as after a death.
- Music kept playing after TITLE (pause menu, training end, training restart): $9E/$A1 (the game-over
  path's commands) don't stop a stage track. jsr $2F28 ($FE, all sound off) added. MAME WAV: silent
  from the TITLE frame.
- RULES = ORIGINAL vs stock, 60,000 frames: identical except 5 frames where the menu opening's $FE
  waits in the sound queue (game timing, scores and positions identical).
- MAME plugin: stock truxton defaults the territory jumpers to Europe (TRUXTON, Taito America logos,
  layout the patch was not made for); the plugin now forces Japan (tap on Z80 port $70: jumpers 1-3 = 0).
  Stock truxton has 2 buttons: the plugin sets P1 bit 6 (button 3, rapid) from KEYCODE_SPACE or
  JOYCODE_1_BUTTON3 (tap on Z80 port $00).

## Trial 26: menu alignment (playtester)
- Title main menu and pause menu: one left-aligned column, centred as a block on the longest item
  (MENU_LEFT=1). Per-line centring left odd-length words half a tile off (MUSIC, RESUME). The label
  pages (Options, Training, Music) were already left-aligned.

## Trial 27: rank HUD stage at the stage 3 start
- Training from stage 3's first point showed "1-2" until the next progress step: tr_stg (progress ->
  stage) used where a death at that progress would send you, and from $29 (stage 3's first respawn
  point) that is $25, stage 2's boss point. A progress value that is itself a respawn point now
  belongs to its own stage. Only $29 changed (2 -> 3); MAME: stage 3 training shows 1-3 from the start.

## Parked: text boxes over front-layer scenery
- Our text (rank HUD, TRAINING, pause menu) sits on the front tile layer, which some stages also use for
  scenery (stage 3's start: metal panels in rows 0-2, attr $F030 tiles $8E-$98). A text cell replaces the
  scenery tile, so each letter shows a dark square (the original 1P / HIGH SCORE do the same). Truly
  transparent text would mean sprite glyphs. Playtester: not now.

## Trial 28: core renamed to ajaxrev_YYYYMMDD.rbf
- MiSTer finds an .mra's core by name prefix (`<rbf>` + "_", latest by name, mra_loader.cpp). Stock Toaplan
  V1 .mras ask for "zerowing", so zerowing_ajaxrev_20261201.rbf (sorting after the dated official builds)
  was loaded for every Toaplan V1 game. The fork's release file is now releases/ajaxrev_20261201.rbf
  (same bytes) and the .mra asks for "ajaxrev". Remove the old zerowing_ajaxrev_*.rbf from _Arcade/cores.

## Trial 29: MD's new menu rules, arcade version
- Menu buttons (playtester: arcade convention): button 1 (A) or Start confirms, button 2 (B) goes back;
  C stays out of the menus. Pause: B resumes (already) and RAM_BLOCKB is set on resume, so the held B is
  no bomb until released (the training input hook clears the bit while it is held). MAME: B held through
  the countdown, no bomb; the next press bombs.
- Values with Left/Right: Options A/Start only act on EXIT; music A on MODE does nothing (TRACK/PLAY play,
  STOP, EXIT); training A or Start on any row starts.
- Fix found on the way: B on the Options page fell through into the Training page code after mn_main
  (tr_back), so the main menu came back with the cursor on TRAINING instead of OPTIONS (since trial 20).
- Music modes: MUCNT counts in the IRQ whenever a player track plays; in ONE, a looping track winds back
  one loop (mu_lens + 2*NMU) when it reaches its ALL length, a one-shot stops there. ONE -> ALL then moves
  on exactly at the end of the current pass. MAME: SALLY count poked to len-40 -> wound back by 3565 at
  len; ALL switched on at len-97 -> next track queued at len.
- Training SPEED row under POWER (RAM_TRSPEED $83C44, set from SHIP SPEED when the page opens; the speed
  force in mk_draw uses it in a training game). Under ORIGINAL it shows '-' and the cursor skips it.
- Start sound: n/a on the arcade (playtester).

- RULES = ORIGINAL vs stock, 60,000 frames: identical except the 5 frames of the menu-open $FE (as trial 25).

## Trial 30: training start
- Playtester: only Start should start a run. Start from any row, A only on the START row; A elsewhere
  does nothing (values are Left/Right). MAME: A on STAGE nothing, A on START and Start on STAGE start.

## Trial 31: banking off (kept behind BANKING=1)
- Playtester is undecided on the banking oval; off for now. BANKING (default 0) gates the dx scaling in
  the hit test and the marker's bank frames (the marker stays on the level frame). BANKING=1 builds the
  trial 30 program byte for byte (checked: same CRCs). MAME: at full bank (+$2E = $14) trial 30 shows
  the narrow marker, trial 31 the round one.

