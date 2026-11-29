# Reverse-engineering notes

## ROM
- 512 KB ($00000-$7FFFF), header ROM end $7FFFF, checksum $8B5D valid. Reset PC $200, SP $1000000.
- Region JU, one worldwide release.
- No $FF/$00 padding at the end of the ROM. Largest blank runs: $5B328-$5C6C3 (5019 bytes of $00), $61210-$6156A (858), $A7E6-$AAE8 (770 of $FF). Not yet proven unused.

## VDP setup at reset ($222)
- Reg 2 $00: plane A $0000. Reg 3 $04: window $1000. Reg 4 $01: plane B $2000. Reg 5 $1A: sprite table $3400.
- (Remaining registers follow $25A. To be read before HUD/sprite work; the game may rewrite them later.)
