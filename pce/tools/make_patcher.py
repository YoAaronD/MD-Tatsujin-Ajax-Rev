#!/usr/bin/env python3
"""Build docs/pce.html: the in-browser patcher for the PC Engine version, from the MD patcher's template
(md/tools/patcher_template.html), with the PCE patch embedded.
    python3 pce/tools/make_patcher.py "Tatsujin (Japan) (En).pce"
The ROM is only used to build the patch and work out the patched CRC32; it is not embedded.
Headered dumps (512-byte copier header) are accepted: the page strips the header first.
"""
import re, base64, json, os, subprocess, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
PCE = os.path.dirname(HERE)
REPO = os.path.dirname(PCE)
sys.path.insert(0, PCE)
import build_patch

SUPPORTED = {0xA6088275: 'Japan (HuCard, HC92052)'}
NAME = 'Tatsujin Ajax Rev.'
OUTFILE = 'tatsujin ajax rev.pce'

src = open(sys.argv[1], 'rb').read()
if len(src) % 0x2000 == 512: src = src[512:]
crc = zlib.crc32(src)
if crc not in SUPPORTED: raise SystemExit('unsupported ROM %s (CRC32 %08X)' % (sys.argv[1], crc))
orig, out, r = build_patch.build(src)
ips = build_patch.make_ips(orig, out)
assert build_patch.apply_ips(orig, ips) == out
os.makedirs(os.path.join(PCE, 'patch'), exist_ok=True)
open(os.path.join(PCE, 'patch', 'tatsujin_ajax_rev.ips'), 'wb').write(ips)
versions = [{'name': SUPPORTED[crc], 'crc': '%08X' % crc, 'out': '%08X' % zlib.crc32(out),
             'ips': base64.b64encode(ips).decode()}]
build = subprocess.run(['git', '-C', REPO, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip() or 'local'

html = open(os.path.join(REPO, 'md', 'tools', 'patcher_template.html')).read()

def banner(name):
    w = name.split(); t = ' '.join(w[0].upper()) + '   ' + ' '.join(w[1:]).lower()
    W = 46
    return ' ' + '_' * W + '\n|' + ' ' * W + '|\n|' + t.center(W) + '|\n|' + '_' * W + '|'

def sub(old, new):
    global html
    assert old in html, 'template changed: ' + old
    html = html.replace(old, new)

# console-specific text and file handling
sub('mega drive / genesis tatsujin (truxton)', 'pc engine tatsujin (hucard)')
sub('accept=".md,.bin,.gen,.zip"', 'accept=".pce,.zip"')
sub(r'/\.(md|bin|gen|smd)$/i', r'/\.pce$/i')
sub("if (data.length === 0x80000 + 512) throw new Error('this looks like an interleaved .smd dump; convert it to .bin/.md first');",
    "if (data.length % 0x2000 === 512) data = data.subarray(512);   // copier header")
sub("filename: outName.replace(/\\.bin$/i, '.md')", "filename: outName")
# controller note (placeholder: the playtester fills in the wording)
sub(" nothing leaves your machine.", " controls on mister .. [TODO: button III / 6-button pad setting]\n\n nothing leaves your machine.")
html = (html.replace('__TITLE__', NAME.lower().rstrip('.')).replace('__BANNER__', banner(NAME))
            .replace('__OUTFILE_TXT__', OUTFILE).replace('__CRC_IN__', '%08X' % crc).replace('__NAME__', NAME)
            .replace('__OUTFILE__', json.dumps(OUTFILE)).replace('__VERSIONS__', json.dumps(versions))
            .replace('__BUILD__', build))
# the MD template's marker preview (if any) is MD-specific: leave the placeholder empty
html = html.replace('__MARKER__', '[]')
assert not re.search(r'__[A-Z][A-Z_]*[A-Z]__', html), 'unfilled placeholder'
open(os.path.join(REPO, 'docs', 'pce.html'), 'w').write(html)
for v in versions: print('%-34s %s -> %s  (%d bytes of patch)' % (v['name'], v['crc'], v['out'], len(ips)))
