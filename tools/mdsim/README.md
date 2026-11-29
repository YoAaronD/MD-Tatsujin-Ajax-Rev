# mdsim

Headless Mega Drive emulator for testing this hack without a real emulator: 68000, VDP (planes, window,
sprites, scroll modes, DMA), 3-button pad, VInt/HInt. Written from scratch in C, driven from Python.
Audio: Z80 (runs the game's own sound driver), YM2612 FM (operators, algorithms, feedback, envelopes,
timers, DAC, LFO) and PSG. Approximate: right notes and timing, timbre not reference-accurate.

```python
import sys; sys.path.insert(0, 'tools/mdsim')
from mdsim import MD
m = MD('rom.bin', region='jp')   # 'jp' shows TATSUJIN, 'us' TRUXTON
m.run(300)                       # frames
m.press('S')                     # tap Start
m.run(120, pad='AU')             # hold A + Up for 120 frames
m.shot('frame.png')
m.w(0xFF0050)                    # read RAM (bombs)
st = m.save_state(); m.load_state(st)
```

Builds `libmdsim.so` with gcc on first use. Runs about 800 frames/s.
Not cycle-exact: good for checking logic, screens and RAM, not timing-sensitive raster tricks.

Clips with audio (MP4, needs ffmpeg):

```python
m.clip('out.mp4', 600, script=lambda i: 'A' if i > 60 else '')
```
