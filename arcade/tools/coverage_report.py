#!/usr/bin/env python3
"""Summarise unread program-ROM ranges from one or more cover.bin files (OR-ed together).
   coverage_report.py PROG.bin MIN_RUN cover.bin [cover.bin ...]"""
import sys
prog = open(sys.argv[1], 'rb').read(); minrun = int(sys.argv[2])
cov = bytearray(len(prog))
for f in sys.argv[3:]:
    for i, b in enumerate(open(f, 'rb').read()):
        cov[i] |= b
print('read', sum(cov), 'unread', len(cov) - sum(cov))
runs, s = [], None
for i, b in enumerate(bytes(cov) + b'\1'):
    if not b and s is None: s = i
    if b and s is not None:
        if i - s >= minrun: runs.append((s, i))
        s = None
print('runs >= %d bytes: %d, total %d bytes' % (minrun, len(runs), sum(e - s for s, e in runs)))
for s, e in runs:
    blk = prog[s:e]
    print('%06X-%06X %6d  00:%3d%%  FF:%3d%%' % (s, e - 1, e - s, 100 * blk.count(0) // (e - s), 100 * blk.count(255) // (e - s)))
