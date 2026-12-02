#!/usr/bin/env python3
"""Hitbox marker art <-> PNG.

art/marker.png: 80x16 PNG in SCREEN orientation (as you see it on the cab), five 16x16 frames left
to right: level, slight left, full left, slight right, full right (screen directions; cosmetic only,
the hit disc is the same both ways). The hit disc is centred between pixels 7 and 8. A 48x16 file
(level, slight, full) is accepted too: its banked frames are used for both directions.
Palette indices (keep them, the game recolours by index):
  0 transparent   1 core light   2 core dark   3 rim   4 outline   5 inner ring
  (1 and 2 become the weapon colour in game; the PNG shows red.) 6-15 are free: they appear in game
  only if build_patch.py gets colours for them.
The hardware draws sprites rotated: screen = hardware picture turned 90 degrees anticlockwise.

  python3 tools/marker_png.py export art/marker.png   # from the built-in art (build_patch.marker_tiles)
build_patch.py uses art/marker.png when it exists."""
import os, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gfx

PALETTE = [(255, 0, 255), (255, 206, 99), (247, 107, 0), (255, 231, 231), (0, 0, 0), (231, 173, 173)]

FRAMES = 5

def tiles_to_png(c, tile, path):
    im = Image.new('P', (16 * FRAMES, 16))
    flat = []
    for p in PALETTE: flat += p
    im.putpalette(flat + [0] * (768 - len(flat)))
    im.info['transparency'] = 0
    for stage in range(FRAMES):
        hw = Image.new('P', (16, 16))
        for y in range(16):
            for x in range(16):
                t = tile + stage * 4 + (y // 8) * 2 + (x // 8)
                hw.putpixel((x, y), gfx.get_pixel(c, t, x % 8, y % 8))
        im.paste(hw.rotate(90), (stage * 16, 0))      # hardware -> screen
    im.save(path, transparency=0)

def png_to_tiles(path, c, tile, slots=None):
    """slots: {(r,g,b): index} to map an RGB(A) PNG; an indexed PNG is used as is."""
    im = Image.open(path)
    assert im.size in ((80, 16), (48, 16)), 'art/marker.png must be 80x16 (or 48x16)'
    if im.mode != 'P':
        rgba = im.convert('RGBA'); im2 = Image.new('P', im.size)
        for y in range(im.size[1]):
            for x in range(im.size[0]):
                p = rgba.getpixel((x, y))
                if p[3] == 0: im2.putpixel((x, y), 0); continue
                assert slots and p[:3] in slots, 'colour %s at (%d,%d) has no palette slot' % (p[:3], x, y)
                im2.putpixel((x, y), slots[p[:3]])
        im = im2
    order = (0, 1, 2, 3, 4) if im.size[0] == 80 else (0, 1, 2, 1, 2)
    for stage, src in enumerate(order):
        hw = im.crop((src * 16, 0, src * 16 + 16, 16)).rotate(-90)   # screen -> hardware
        for y in range(16):
            for x in range(16):
                v = hw.getpixel((x, y))
                assert v < 16, 'colour index %d > 15 at frame %d' % (v, stage)
                t = tile + stage * 4 + (y // 8) * 2 + (x // 8)
                gfx.put_pixel(c, t, x % 8, y % 8, v)

if __name__ == '__main__':
    if sys.argv[1] == 'export':
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
        import build_patch
        c = {n: bytearray(len(range(0x20000))) for n in gfx.CHIPS}
        build_patch.marker_tiles(c, use_png=False)
        tiles_to_png(c, build_patch.MARKER_TILE, sys.argv[2])
