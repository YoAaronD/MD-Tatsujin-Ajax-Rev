#!/usr/bin/env python3
"""Hitbox marker art <-> PNG.

art/marker.png: 48x16 indexed PNG in SCREEN orientation (as you see it on the cab), three 16x16
frames left to right: level, slight bank, full bank. The hit disc is centred between pixels 7 and 8.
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

def tiles_to_png(c, tile, path):
    im = Image.new('P', (48, 16))
    flat = []
    for p in PALETTE: flat += p
    im.putpalette(flat + [0] * (768 - len(flat)))
    im.info['transparency'] = 0
    for stage in range(3):
        hw = Image.new('P', (16, 16))
        for y in range(16):
            for x in range(16):
                t = tile + stage * 4 + (y // 8) * 2 + (x // 8)
                hw.putpixel((x, y), gfx.get_pixel(c, t, x % 8, y % 8))
        im.paste(hw.rotate(90), (stage * 16, 0))      # hardware -> screen
    im.save(path, transparency=0)

def png_to_tiles(path, c, tile):
    im = Image.open(path)
    assert im.mode == 'P' and im.size == (48, 16), 'art/marker.png must be a 48x16 indexed PNG'
    for stage in range(3):
        hw = im.crop((stage * 16, 0, stage * 16 + 16, 16)).rotate(-90)   # screen -> hardware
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
