#!/usr/bin/env python3
"""Toaplan 1 sprite tiles (MAME `sprites` region: b65_04/03 = planes 0/1, b65_02/01 = planes 2/3).
Tile t, row y: one byte per chip at t*8+y; pixel x = bit 7-x; value = 04 | 03<<1 | 02<<2 | 01<<3.
Sprites are drawn in hardware orientation (the screen is the hardware picture rotated)."""
CHIPS = ('b65_04.20c', 'b65_03.20b', 'b65_02.20ab', 'b65_01.20a')

def get_pixel(c, t, x, y):
    v = 0
    for plane, name in enumerate(CHIPS):
        if c[name][t * 8 + y] & (0x80 >> x): v |= 1 << plane
    return v

def put_pixel(c, t, x, y, v):
    for plane, name in enumerate(CHIPS):
        b = c[name]; i = t * 8 + y; m = 0x80 >> x
        b[i] = (b[i] | m) if (v >> plane) & 1 else (b[i] & ~m)

def sprite_image(c, tile, w, h, palette):
    """Decode a w x h tile sprite (tiles in row-major order) to an RGB PIL image (hardware orientation)."""
    from PIL import Image
    im = Image.new('RGB', (w * 8, h * 8))
    px = im.load()
    for ty in range(h):
        for tx in range(w):
            t = tile + ty * w + tx
            for y in range(8):
                for x in range(8):
                    px[tx * 8 + x, ty * 8 + y] = palette[get_pixel(c, t, x, y)]
    return im
