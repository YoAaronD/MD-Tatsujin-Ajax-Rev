#!/usr/bin/env python3
"""Render Toki sprite frames from the ROM: every frame x every player tileset."""
import struct, sys
from PIL import Image, ImageDraw

rom = open(sys.argv[1], 'rb').read()
out = sys.argv[2]
L = lambda a: struct.unpack('>I', rom[a:a+4])[0]
W = lambda a: struct.unpack('>H', rom[a:a+2])[0]

def decomp(a):
    hdr = W(a); a += 2
    d7 = hdr & 0x3FFF
    top = (hdr ^ d7) >> 14
    sh = 4 - top
    mask = (1 << sh) - 1
    out = bytearray()
    for _ in range(d7 + 1):
        flags = rom[a]; a += 1
        for bit in range(8):
            if flags & (0x80 >> bit):
                b = rom[a]; a += 1
                off = b >> sh; ln = (b & mask) + 1
                src = len(out) - off - 1
                for i in range(ln): out.append(out[src + i])
            else:
                out.append(rom[a]); a += 1
    return bytes(out)

def tileset(idx):
    tab = L(0x44004)
    e = L(tab + 4 * idx)
    d7 = L(e); lst = L(e + 4); src = e + 8
    lo = d7 & 0xFFFF
    data = rom[src:] if lo & 0x8000 else decomp(src)
    n = (lo & 0x7FFF) + 1
    vram = {}
    base = d7 >> 16
    for i in range(n):
        t = rom[lst + i]
        vram[base + i] = data[t * 32:(t + 1) * 32]
    return vram

PAL = [(255, 0, 255)] + [(int(40 + 215 * i / 14), int(25 + 180 * i / 14), int(5 + 60 * i / 14)) for i in range(15)]
PAL[15] = (235, 235, 235)

def draw_tile(img, tile, x, y, hf, vf):
    if tile is None: return
    for r in range(8):
        for c in range(8):
            byte = tile[r * 4 + c // 2]
            v = (byte >> 4) if c % 2 == 0 else (byte & 15)
            if v == 0: continue
            px = x + (7 - c if hf else c); py = y + (7 - r if vf else r)
            if 0 <= px < img.width and 0 <= py < img.height:
                img.putpixel((px, py), PAL[v])

def render(frame, vram, size=96):
    img = Image.new('RGB', (size, size), (40, 40, 60))
    p = L(0x35A48 + 4 * frame) + 4
    cx, cy = size // 2, size * 2 // 3
    for _ in range(16):
        x = struct.unpack('b', rom[p:p+1])[0]; y = struct.unpack('b', rom[p+1:p+2])[0]
        attr = W(p + 2); t = W(p + 4); sz = rom[p + 6]; more = rom[p + 7]
        tile = (attr + t) & 0x7FF
        hf = attr & 0x0800; vf = attr & 0x1000
        w = ((sz >> 2) & 3) + 1; h = (sz & 3) + 1
        for col in range(w):
            for row in range(h):
                tc = w - 1 - col if hf else col
                tr = h - 1 - row if vf else row
                draw_tile(img, vram.get(tile + col * h + row), cx + x + tc * 8, cy + y + tr * 8, hf, vf)
        p += 8
        if not more: break
    return img

frames = range(int(sys.argv[3], 16), int(sys.argv[4], 16))
sets = [int(s) for s in sys.argv[5].split(',')]
vr = {s: tileset(s) for s in sets}
S = 96
sheet = Image.new('RGB', (40 + S * len(sets), 14 + S * len(frames)), (0, 0, 0))
d = ImageDraw.Draw(sheet)
for j, s in enumerate(sets): d.text((40 + j * S + 4, 1), f"set {s}", fill=(255, 255, 255))
for i, f in enumerate(frames):
    d.text((2, 14 + i * S + 40), f"{f:02X}", fill=(255, 255, 0))
    for j, s in enumerate(sets):
        sheet.paste(render(f, vr[s], S), (40 + j * S, 14 + i * S))
sheet.save(out)
