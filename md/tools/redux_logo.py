"""Eurostile-style (bold extended) pixel lettering for REDUX. Built from shapes, supersampled, thresholded."""
from PIL import Image, ImageDraw
SS = 8
def rr(d, box, r, **k):
    x0, y0, x1, y1 = box
    if x1 <= x0 or y1 <= y0: return
    r = max(1, min(r, (x1 - x0) // 2 - 1, (y1 - y0) // 2 - 1))
    d.rounded_rectangle(box, r, **k)
def glyph(ch, h, w, s):
    W, H, S = w * SS, h * SS, s * SS
    im = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im)
    R = int(H * 0.42); r = int(S * 0.6)
    if ch == 'E':
        rr(d, (0, 0, S + 2 * r, H - 1), r, fill=255)
        d.rectangle((r, 0, W - 1, S - 1), fill=255)
        d.rectangle((r, (H - S) // 2, int(W * 0.86), (H + S) // 2 - 1), fill=255)
        d.rectangle((r, H - S, W - 1, H - 1), fill=255)
    elif ch == 'D':
        rr(d, (0, 0, W - 1, H - 1), R, fill=255, corners=(False, True, True, False))
        rr(d, (S, S, W - 1 - S, H - 1 - S), max(1, R - S), fill=0, corners=(False, True, True, False))
    elif ch == 'U':
        rr(d, (0, -R, W - 1, H - 1), R, fill=255)
        rr(d, (S, -R, W - 1 - S, H - 1 - S), max(1, R - S), fill=0)
    elif ch == 'R':
        bh = int(H * 0.6); R2 = int(bh * 0.5)
        rr(d, (0, 0, W - 1, bh), R2, fill=255, corners=(False, True, True, False))
        rr(d, (S, S, W - 1 - S, bh - S), max(1, R2 - S), fill=0, corners=(False, True, True, False))
        d.rectangle((0, 0, S - 1, H - 1), fill=255)
        x0 = int(W * 0.42)
        d.polygon([(x0, bh - S), (x0 + int(S * 1.35), bh - S), (W - 1, H - 1), (W - 1 - int(S * 1.35), H - 1)], fill=255)
    elif ch == 'X':
        k = int(S * 1.25)
        d.polygon([(0, 0), (k, 0), (W - 1, H - 1), (W - 1 - k, H - 1)], fill=255)
        d.polygon([(W - 1 - k, 0), (W - 1, 0), (k, H - 1), (0, H - 1)], fill=255)
    small = im.resize((w, h), Image.BOX)
    return [[1 if small.getpixel((x, y)) >= 128 else 0 for x in range(w)] for y in range(h)]

def word(text, h, w, s, gap):
    gl = [glyph(c, h, w, s) for c in text]
    tw = len(gl) * w + (len(gl) - 1) * gap
    grid = [[0] * tw for _ in range(h)]
    for i, g in enumerate(gl):
        for y in range(h):
            for x in range(w):
                if g[y][x]: grid[y][i * (w + gap) + x] = 1
    return grid
