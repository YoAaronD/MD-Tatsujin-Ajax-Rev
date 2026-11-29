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
- Chip: $3B32 addq P; P==5 -> level up ($3B52), level 2 -> max flag. $1C30 converts stored P back into levels on respawn.
- Item drop on enemy death $4152; descriptors at $4544 + 16*type (limit, limit ptr, table, count, sprite, attr).
- Red level-3 pods: around $26E0-$2790 (box $600), not mapped yet.
