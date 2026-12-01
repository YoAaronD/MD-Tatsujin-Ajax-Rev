# Tatsujin (MD) - an annotated tour of the original code

Disassembled from the World ROM (CRC32 `5BD0882D`) with `tools/dis68k.py`. Comments are mine (the
original source comments did not survive assembly). Positions are 9.7 fixed point: `$0080` = 1 pixel.

Object fields used below (enemies at `$FF0B30 + n*$C0`, player at `$FF00B0`):

| Field | Meaning |
|---|---|
| +4 / +6 | y / x (y counts up the screen) |
| +8 / +10 / +12 / +14 | hitbox half-sizes: up, down, left, right |
| +24 | status word (bit 15 active, bit 14 hit/dying) |
| +28 / +44 | HP / damage taken |
| +32 | enemy type |

Collision routines get `a5` / `a6` pointing at +24 (the status word), so `-20(a5)` is +4 (y),
`-18` is +6 (x), `-16..-10` are the four half-sizes.

---

## 1. Player hitbox

### The player template (`$2012`, data)

```
002012  050D        sprite
002014  0F00        attributes
002016  2000        y  = 64 px
002018  3C00        x  = 120 px
00201A  0500        up    = 10 px   \
00201C  0680        down  = 13 px    |  the box: 22 x 23 px
00201E  0580        left  = 11 px    |
002020  0580        right = 11 px   /
```

### Banking narrows it (`$205E`, data)

Half-width per tilt step, used while the ship banks:

```
00205E  0580 0580   level:        11 px each side
002062  0480 0480   slight bank:   9 px
002066  0380 0380   full bank:     7 px
```

### Box against box (`$6D6`) and point against box (`$71C`)

```
0006D6  302DFFEE     move.w -18(a5),d0      ; x of object A
0006DA  906EFFEE     sub.w  -18(a6),d0      ; - x of object B
0006DE  6B0E         bmi.s  $6EE            ; A is left of B?
0006E0  322DFFF6     move.w -10(a5),d1      ; A's right half-width
0006E4  D26EFFF4     add.w  -12(a6),d1      ; + B's left half-width
0006E8  B041         cmp.w  d1,d0           ; overlap horizontally?
0006EA  650E         bcs.s  $6FA            ; yes -> test vertically
0006EC  4E75         rts                    ; no: carry clear = miss
0006EE  322DFFF4     move.w -12(a5),d1      ; (mirror case for A left of B)
0006F2  D26EFFF6     add.w  -10(a6),d1
0006F6  D041         add.w  d1,d0
0006F8  6420         bcc.s  $71A
0006FA  302DFFEC     move.w -20(a5),d0      ; same again for y,
0006FE  906EFFEC     sub.w  -20(a6),d0      ; with the up/down sizes
...                                         ; returns carry set = hit
```

`$71C` is the same test with only one box: an enemy bullet is a point, so the player's
11/11/10/13 box is the whole hitbox. Ajax Rev. replaces the box with the 14 px disc.

---

## 2. Rank

### Recomputed as the stage scrolls (`$16B4`)

```
0016B4  0279 01FF 00FF181C  andi.w #$1FF,($FF181C)  ; every 512 scroll steps...
0016BC  6600 00C0           bne.w  $177E
0016C0  5279 00FF0032       addq.w #1,($FF0032)     ; ...progress + 1
0016C6  3039 00FF0000       move.w ($FF0000),d0     ; console flags
0016CC  4640                not.w  d0
0016CE  C07C 0004           and.w  #4,d0            ; 4 on a Japanese console, else 0
0016D2  D079 00FF0032       add.w  ($FF0032),d0     ; + progress
0016D8  3239 00FF0036       move.w ($FF0036),d1     ; loop number
0016DE  ED49                lsl.w  #6,d1            ; x 64
0016E0  D041                add.w  d1,d0            ; +
0016E2  3239 00FF000A       move.w ($FF000A),d1     ; difficulty: 3 EASY, 2 NORMAL, 1 HARD
0016E8  E268                lsr.w  d1,d0            ; divide by 8 / 4 / 2
0016EA  33C0 00FF0052       move.w d0,($FF0052)     ; = rank
0016F0  B27C 0001           cmp.w  #1,d1            ; HARD...
0016F4  6610                bne.s  $1706
0016F6  0839 0002 00FF0001  btst   #2,($FF0001)     ; ...on a Japanese console?
0016FE  6606                bne.s  $1706
001700  5879 00FF0052       addq.w #4,($FF0052)     ; then rank + 4
001706  0C79 0019 00FF0052  cmpi.w #25,($FF0052)    ; cap at 24
```

### The same sum after a death rewind (`$1502`)

```
0014FC  33C0 00FF0032       move.w d0,($FF0032)     ; progress = checkpoint
001502  3239 00FF0000       move.w ($FF0000),d1     ; (identical formula)
...
001520  E469                lsr.w  d2,d1
001522  33C1 00FF0052       move.w d1,($FF0052)
...
001548  33FC 0018 00FF0052  move.w #24,($FF0052)    ; cap
```

### What rank does: enemy fire rate (`$3EB8`)

```
003EB8  3239 00FF0052       move.w ($FF0052),d1     ; rank
003EBE  927C 0018           sub.w  #24,d1
003EC2  4441                neg.w  d1               ; 24 - rank
003EC4  D241                add.w  d1,d1            ; x 2
003EC6  D041                add.w  d1,d0            ; longer gap at low rank
003EC8  3239 00FF00D4       move.w ($FF00D4),d1     ; YOUR power level
003ECE  E749                lsl.w  #3,d1            ; x 8
003ED0  9041                sub.w  d1,d0            ; shorter gap when you're powered up
003ED2  3200                move.w d0,d1
003ED4  C2F9 00FF0052       mulu   ($FF0052),d1
003EDA  82FC 0028           divu   #40,d1
003EDE  9041                sub.w  d1,d0            ; gap - gap*rank/40
```

### Bullet speed (`$2B46`)

```
002B46  3839 00FF0052       move.w ($FF0052),d4     ; rank
002B4C  E24C                lsr.w  #1,d4            ; / 2 -> index into the speed table at $2C6E
```

---

## 3. Regional differences

### Reading the console at boot (`$314`)

```
000314  1039 00A10001       move.b ($A10001),d0     ; version register
00031A  C07C 0080           and.w  #$80,d0          ; bit 7: 1 = overseas console
00031E  EA48                lsr.w  #5,d0            ; -> bit 2
000320  33C0 00FF0000       move.w d0,($FF0000)     ; kept in $FF0000 for the whole game
```

Bit 2 of `$FF0000` is then read twice by the rank code above: `not / and #4` gives a Japanese
console +4 progress, and `btst #2` gives HARD a further +4 only in Japan. (`$200` is the standard
TMSS check, not a region test.)

---

## 4. Enemy HP by weapon (`$4678`)

Each enemy type has a 30-byte record at `$5E2E + type*30`; the last three words are its HP against
red, green and blue. Spawning copies the record, then:

```
004678  3039 00FF00D2       move.w ($FF00D2),d0     ; weapon: 0 red, 8 green, $10 blue
00467E  E458                ror.w  #2,d0            ; -> 0 / 2 / 4 (word offset)
004680  3232 0000           move.w 0(a2,d0.w),d1    ; HP for this weapon
004684  3001                move.w d1,d0
004686  E449                lsr.w  #2,d1
004688  9041                sub.w  d1,d0            ; x 3/4
00468A  3D40 001C           move.w d0,28(a6)        ; = HP
```

Stage 1 boss record (`$67DE`): `0180 00E0 1000` = 384 / 224 / 4096, which becomes 288 / 168 / 3072
at power 1. Ajax Rev. hooks this spot (ENEMYHP) to give the five bosses 85% of their blue HP.

---

## 5. Difficulty

### Continues (`$A6A`, game start)

```
000A6A  3039 00FF000A       move.w ($FF000A),d0     ; 3 / 2 / 1
000A70  C0FC 0003           mulu   #3,d0
000A74  33C0 00FF0030       move.w d0,($FF0030)     ; continues = 9 / 6 / 3
```

### ...but EASY never counts them (`$CC2` -> `$CD6`)

On EASY the continue screen draws FREE PLAY and skips this block; otherwise:

```
000CD6  41F9 00008124       lea    ($8124),a0       ; "CREDIT"
000CDC  6100 7384           bsr.w  $8062            ; draw text
000CE0  3039 00FF0030       move.w ($FF0030),d0
000CE6  5379 00FF0030       subq.w #1,($FF0030)     ; one continue used
...                                                 ; draw the count in two digits
```

### EASY turns a useless weapon item into a P chip (`$3FBC`)

```
003FB0  2079 00FF00AC       movea.l ($FF00AC),a0    ; next item in the drop sequence
003FB6  3018                move.w (a0)+,d0
003FB8  1D40 0019           move.b d0,25(a6)        ; item type
003FBC  0C79 0003 00FF000A  cmpi.w #3,($FF000A)     ; EASY?
003FC4  6614                bne.s  $3FDA
003FC6  907C 0009           sub.w  #9,d0            ; weapon items are types 9 / A / B
003FCA  E748                lsl.w  #3,d0            ; -> 0 / 8 / $10
003FCC  B079 00FF00D2       cmp.w  ($FF00D2),d0     ; same as the weapon you hold?
...                                                 ; then it becomes type $D (P chip)
```

---

## 6. End of a loop (`$1998`)

```
001998  6100 6E6C           bsr.w  $8806            ; ending sequence
00199C  0279 0004 00FF0000  andi.w #4,($FF0000)     ; keep only the console bit
0019A4  08F9 0006 00FF0001  bset   #6,($FF0001)
0019AC  5279 00FF0036       addq.w #1,($FF0036)     ; loop + 1
0019B2  0C79 0005 00FF0036  cmpi.w #5,($FF0036)     ; fifth loop done -> game over
0019BA  641E                bcc.s  $19DA
0019BC  33FC 0001 00FF0038  move.w #1,($FF0038)
0019C4  0679 000A 00FF0030  addi.w #10,($FF0030)    ; +10 continues
0019CC  5279 00FF004E       addq.w #1,($FF004E)     ; +1 life
0019D2  4279 00FF0032       clr.w  ($FF0032)        ; progress back to 0 (rank drops)
0019D8  4E75                rts
```
