#!/usr/bin/env python3
"""Build docs/index.html: the in-browser patcher, with every patch in patch/ embedded.

    python3 tools/make_patcher.py <JP ROM> <USA/Europe ROM>

The ROMs are only used to work out each patch's expected output CRC32; they are not embedded.
"""
import base64, json, os, subprocess, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import heart_art

def apply_ips(rom, ips):
    out = bytearray(rom); p = 5
    while True:
        off = int.from_bytes(ips[p:p+3], 'big'); p += 3
        if off == 0x454F46: return bytes(out)
        n = int.from_bytes(ips[p:p+2], 'big'); p += 2
        if n == 0:
            rl = int.from_bytes(ips[p:p+2], 'big'); out[off:off+rl] = bytes([ips[p+2]]) * rl; p += 3
        else:
            out[off:off+n] = ips[p:p+n]; p += n

versions = []
for rom_path in sys.argv[1:]:
    rom = open(rom_path, 'rb').read()
    crc = zlib.crc32(rom)
    # identify the release from build_patch.py's VERSIONS table
    import re
    src = open(os.path.join(ROOT, 'build_patch.py')).read()
    table = dict(re.findall(r"0x([0-9A-F]{8}): \('\w+', '([^']+)'\)", src))
    name = table.get('%08X' % crc)
    if not name: raise SystemExit('unrecognised ROM %s' % rom_path)
    ips = open(os.path.join(ROOT, 'patch', 'Toki Redux - %s.ips' % name), 'rb').read()
    out = apply_ips(rom, ips)
    versions.append({'name': name, 'crc': '%08X' % crc, 'out': '%08X' % zlib.crc32(out),
                     'ips': base64.b64encode(ips).decode()})

build = subprocess.run(['git', '-C', ROOT, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip() or 'local'
html = open(os.path.join(HERE, 'patcher_template.html')).read()
html = (html.replace('__VERSIONS__', json.dumps(versions))
            .replace('__HEART__', json.dumps(heart_art.HEART))
            .replace('__BUILD__', build))
os.makedirs(os.path.join(ROOT, 'docs'), exist_ok=True)
open(os.path.join(ROOT, 'docs', 'index.html'), 'w').write(html)
for v in versions: print('%-40s %s -> %s' % (v['name'], v['crc'], v['out']))
