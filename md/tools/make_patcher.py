#!/usr/bin/env python3
"""Build docs/index.html (at the repo root): the in-browser patcher with patch/tatsujin_ajax_rev.ips embedded.

    python3 md/tools/make_patcher.py "Truxton (World).md"

The ROM is only used to work out the patched CRC32; it is not embedded.
"""
import re, base64, json, os, subprocess, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)            # md/
REPO = os.path.dirname(ROOT)            # repo root (docs/ lives here)

# Features are left for players to discover (playtester's call); FEATURES is kept for later, not shown.
SUPPORTED = {0x5BD0882D: 'World (JP/US), GM G-4020 -00'}
HIT_R = 7
FEATURES = [
    'Smaller hitbox: a 14 px disc that narrows to an oval when you bank, shown on the ship by a marker '
    'whose outer ring is the hitbox edge. The marker glows in the colour of your weapon and can be hidden.',
    'Two power-up chips per weapon level instead of five, and carriers drop chips half as often.',
    'You start at the speed of one speed chip. Hold Down while collecting a speed chip to slow down one step.',
    'The booster flame burns small enemies that touch it from behind (can be switched off).',
    'Bomb lasts 54 frames instead of 48. Pausing no longer lets a bomb keep damaging enemies.',
    'New title menu: Game Start, Training (any stage and respawn point, any weapon and power), Music (all 11 '
    'tracks, from the launch fanfare to the continue screen) and Options.',
    'Music tempo option: the music was timed for 50 Hz, so on a 60 Hz console it played 20% fast. '
    'Redux plays the music at 50 Hz speed by default; sound effects keep their normal speed.',
    'Every gameplay change can be switched off with Rules: Original in Options.',
]

def apply_ips(rom, ips):
    out = bytearray(rom); p = 5
    while True:
        off = int.from_bytes(ips[p:p+3], 'big'); p += 3
        if off == 0x454F46: return bytes(out)
        n = int.from_bytes(ips[p:p+2], 'big'); p += 2
        if n == 0:
            rl = int.from_bytes(ips[p:p+2], 'big'); end = off + rl
            if end > len(out): out += b'\0' * (end - len(out))
            out[off:end] = bytes([ips[p+2]]) * rl; p += 3
        else:
            end = off + n
            if end > len(out): out += b'\0' * (end - len(out))
            out[off:end] = ips[p:p+n]; p += n

def marker():
    """Same rings as build_patch.marked_ship: 1 white core, 2 glow, 5 black, 12 dark grey, 15 light grey edge."""
    g = []
    for row in range(-HIT_R, HIT_R):
        line = []
        for col in range(-HIT_R, HIT_R):
            r = ((col + 0.5) ** 2 + (row + 0.5) ** 2) ** 0.5
            line.append(1 if r <= 2.0 else 2 if r <= 3.4 else 5 if HIT_R - 3 <= r < HIT_R - 2 else
                        12 if HIT_R - 2 <= r < HIT_R - 1 else 15 if HIT_R - 1 <= r < HIT_R else 0)
        g.append(line)
    return g

rom = open(sys.argv[1], 'rb').read()
crc = zlib.crc32(rom)
if crc not in SUPPORTED: raise SystemExit('unsupported ROM %s (CRC32 %08X)' % (sys.argv[1], crc))
ips = open(os.path.join(ROOT, 'patch', 'tatsujin_ajax_rev.ips'), 'rb').read()
out = apply_ips(rom, ips)
versions = [{'name': SUPPORTED[crc], 'crc': '%08X' % crc, 'out': '%08X' % zlib.crc32(out),
             'ips': base64.b64encode(ips).decode()}]
build = subprocess.run(['git', '-C', REPO, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip() or 'local'
html = open(os.path.join(HERE, 'patcher_template.html')).read()
NAME = 'Tatsujin Ajax Rev.'          # patcher title = project name
OUTFILE = 'tatsujin ajax rev.bin'     # patched ROM's file name
def banner(name):
    w = name.split(); t = ' '.join(w[0].upper()) + '   ' + ' '.join(w[1:]).lower()
    W = 46
    return ' ' + '_' * W + '\n|' + ' ' * W + '|\n|' + t.center(W) + '|\n|' + '_' * W + '|'
html = (html.replace('__TITLE__', NAME.lower().rstrip('.')).replace('__BANNER__', banner(NAME))
            .replace('__OUTFILE_TXT__', OUTFILE).replace('__CRC_IN__', '5BD0882D').replace('__NAME__', NAME).replace('__OUTFILE__', json.dumps(OUTFILE)).replace('__VERSIONS__', json.dumps(versions))
            .replace('__MARKER__', json.dumps(marker()))
            
            .replace('__BUILD__', build))
assert not re.search(r'__[A-Z][A-Z_]*[A-Z]__', html), 'unfilled placeholder'
os.makedirs(os.path.join(REPO, 'docs'), exist_ok=True)
open(os.path.join(REPO, 'docs', 'index.html'), 'w').write(html)
for v in versions: print('%-34s %s -> %s  (%d bytes of patch)' % (v['name'], v['crc'], v['out'], len(ips)))
