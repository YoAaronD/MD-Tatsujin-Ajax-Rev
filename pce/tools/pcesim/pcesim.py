"""Python driver for pcesim, the headless PC Engine used to test the Ajax Rev. hack.

    import sys; sys.path.insert(0, 'pce/tools/pcesim')
    from pcesim import PCE
    p = PCE('rom.pce')
    p.run(300)                 # frames
    p.press('S')               # tap Run
    p.run(60, pad='2U')        # hold II + Up
    p.shot('frame.png')
    p.ram(0x00, 16)            # bytes of work RAM ($2000 logical = RAM offset 0)
    st = p.save_state(); p.load_state(st)
    p.psg_log(True); p.run(60); log = p.psg_events()

Buttons: U D L R, 1 (button I), 2 (button II), s (Select), S (Run); 3-6 (buttons III-VI, 6-button pad only:
p.pad_type(6)). A 3-button pad (Avenue Pad 3 switched to SEL) is just 's' for button III.
"""
import ctypes, os, subprocess, struct

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, 'libpcesim.so')
BUTTONS = {'U': 1, 'R': 2, 'D': 4, 'L': 8, '1': 16, '2': 32, 's': 64, 'S': 128, '3': 256, '4': 512, '5': 1024, '6': 2048}

def build():
    src = os.path.join(HERE, 'pce.c')
    if not os.path.exists(LIB) or os.path.getmtime(LIB) < os.path.getmtime(src):
        subprocess.check_call(['gcc', '-O2', '-shared', '-fPIC', '-o', LIB, src, '-lm'])

class PsgLog(ctypes.Structure):
    _fields_ = [('frame', ctypes.c_uint32), ('cyc', ctypes.c_uint16), ('reg', ctypes.c_uint8),
                ('val', ctypes.c_uint8), ('ch', ctypes.c_uint8), ('pc', ctypes.c_uint16), ('bank', ctypes.c_uint8)]

class WLog(ctypes.Structure):
    _fields_ = [('frame', ctypes.c_uint32), ('addr', ctypes.c_uint16), ('pc', ctypes.c_uint16),
                ('val', ctypes.c_uint8), ('bank', ctypes.c_uint8)]

class BLog(ctypes.Structure):
    _fields_ = [('frame', ctypes.c_uint32), ('pc', ctypes.c_uint16), ('a', ctypes.c_uint8), ('x', ctypes.c_uint8),
                ('y', ctypes.c_uint8), ('bank', ctypes.c_uint8), ('mpr', ctypes.c_uint8 * 8), ('line', ctypes.c_uint16)]

class PCE:
    def __init__(self, rom, region='jp'):
        build()
        self.L = L = ctypes.CDLL(LIB)
        for f in ('pce_ram', 'pce_rom'): getattr(L, f).restype = ctypes.POINTER(ctypes.c_uint8)
        for f in ('pce_vram', 'pce_cram', 'pce_sat', 'pce_regs', 'pce_fb'): getattr(L, f).restype = ctypes.POINTER(ctypes.c_uint16)
        L.pce_cov.restype = L.pce_hits.restype = ctypes.POINTER(ctypes.c_uint32)
        L.pce_plog.restype = ctypes.POINTER(PsgLog)
        L.pce_wlog.restype = ctypes.POINTER(WLog)
        L.pce_audio.restype = ctypes.POINTER(ctypes.c_int16)
        L.pce_read.restype = ctypes.c_uint8
        data = open(rom, 'rb').read() if isinstance(rom, str) else bytes(rom)
        self.romdata = data
        L.pce_load(data, len(data))
        L.pce_set_region(1 if region == 'jp' else 0)
        L.pce_reset()
        self.frames = 0
        self._audio = []
        self.record_audio = False

    # --- running ---
    def set_pad(self, buttons):
        v = 0
        for ch in buttons: v |= BUTTONS[ch]
        self.L.pce_set_pad(v)

    def pad_type(self, buttons):
        self.L.pce_set_pad_type(1 if buttons == 6 else 0)

    def run(self, n=1, pad=None, every=None):
        if pad is not None: self.set_pad(pad)
        for i in range(n):
            self.L.pce_frame(); self.frames += 1
            if self.record_audio:
                k = self.L.pce_audio_n(); a = self.L.pce_audio()
                self._audio.append(ctypes.string_at(a, k * 4))
            if every: every(i)
        return self

    def press(self, buttons, hold=3, after=3):
        self.run(hold, pad=buttons); self.run(after, pad='')
        return self

    # --- memory ---
    def ram(self, off, n=1):
        r = self.L.pce_ram()
        return bytes(r[(off + i) & 0x1FFF] for i in range(n))
    def r8(self, off): return self.L.pce_ram()[off & 0x1FFF]
    def r16(self, off): r = self.L.pce_ram(); return r[off & 0x1FFF] | r[(off + 1) & 0x1FFF] << 8
    def w8(self, off, v): self.L.pce_ram()[off & 0x1FFF] = v & 0xFF
    def read(self, logical): return self.L.pce_read(logical)
    def cpu(self):
        out = (ctypes.c_int * 16)(); self.L.pce_cpu(out)
        k = ['a', 'x', 'y', 's', 'p', 'pc'] + ['mpr%d' % i for i in range(8)] + ['slow', 'frame']
        return dict(zip(k, out))
    def vram(self): return self.L.pce_vram()
    def regs(self): r = self.L.pce_regs(); return [r[i] for i in range(32)]

    # --- states ---
    def save_state(self):
        n = self.L.pce_state_size(); b = (ctypes.c_uint8 * n)(); self.L.pce_save(b); return bytes(b)
    def load_state(self, st):
        if len(st) != self.L.pce_state_size():
            raise ValueError('save state from a different pcesim build (%d bytes, expected %d)' % (len(st), self.L.pce_state_size()))
        b = (ctypes.c_uint8 * len(st)).from_buffer_copy(st); self.L.pce_load_state(b)

    # --- instrumentation ---
    def hits(self, pc): return self.L.pce_hits()[pc & 0xFFFF]
    def clear_hits(self): self.L.pce_clear_hits()
    def coverage(self, path):
        """Write 'PHYS LOGICAL' lines for every executed instruction (for dis6280.py --cov)."""
        cov = self.L.pce_cov(); n = len(self.romdata) - (512 if len(self.romdata) % 0x2000 == 512 else 0)
        with open(path, 'w') as f:
            for i in range(n):
                if cov[i]: f.write('%05X %04X\n' % (i, cov[i] - 1))
    def breakpoints(self, pcs):
        """Log (frame, pc, a, x, y, bank) every time one of these logical PCs executes (up to 16)."""
        self.L.pce_bp_clear()
        for i, pc in enumerate(pcs): self.L.pce_bp_set(i, pc)
    def bp_events(self):
        self.L.pce_blog.restype = ctypes.POINTER(BLog)
        n = self.L.pce_blog_n(); b = self.L.pce_blog()
        out = [(b[i].frame, b[i].pc, b[i].a, b[i].x, b[i].y, b[i].bank) for i in range(n)]
        self.last_bp_line = [b[i].line for i in range(n)]
        self.last_bp_mpr = [tuple(b[i].mpr) for i in range(n)]
        self.L.pce_blog_reset(); return out
    def psg_log(self, on=True): self.L.pce_plog_enable(1 if on else 0)
    def psg_events(self):
        n = self.L.pce_plog_n(); p = self.L.pce_plog()
        out = [(p[i].frame, p[i].reg, p[i].val, p[i].ch, p[i].pc, p[i].bank) for i in range(n)]
        self.L.pce_plog_clear(); return out
    def watch(self, lo, hi):
        """Log writes to RAM offsets lo..hi (offset = logical - $2000 with MPR1 = $F8)."""
        self.L.pce_wlog_set(lo, hi)
    def vwatch(self, lo, hi):
        """Log VRAM word writes in lo..hi (through the VDC data port)."""
        self.L.pce_vlog_set(lo, hi)
    def vwrites(self):
        self.L.pce_vlog.restype = ctypes.POINTER(WLog)
        n = self.L.pce_vlog_n(); w = self.L.pce_vlog()
        return [(w[i].frame, w[i].addr, w[i].val, w[i].pc, w[i].bank) for i in range(n)]
    def writes(self):
        n = self.L.pce_wlog_n(); w = self.L.pce_wlog()
        return [(w[i].frame, w[i].addr, w[i].val, w[i].pc, w[i].bank) for i in range(n)]

    # --- video ---
    def frame_rgb(self):
        from PIL import Image
        import numpy as np
        w, h = self.L.pce_fb_w(), self.L.pce_fb_h()
        fb = np.ctypeslib.as_array(self.L.pce_fb(), shape=(256 * 512,)).reshape(256, 512)[:h, :w].astype(np.uint16)
        rgb = np.stack([(fb >> 3) & 7, (fb >> 6) & 7, fb & 7], -1).astype(np.uint16) * 255 // 7
        return Image.fromarray(rgb.astype(np.uint8), 'RGB')
    def shot(self, path, scale=2):
        img = self.frame_rgb()
        if scale != 1: img = img.resize((img.width * scale, img.height * scale), 0)
        img.save(path); return path

    # --- audio ---
    def clip(self, path, frames, script=None, every=None):
        """Record frames to an MP4 (video + audio). script(i) -> pad string."""
        import wave, tempfile
        tmp = tempfile.mkdtemp()
        self._audio = []; self.record_audio = True
        for i in range(frames):
            if script: self.set_pad(script(i))
            self.run(1)
            if every: every(i)
            self.frame_rgb().save(os.path.join(tmp, 'f%05d.png' % i))
        self.record_audio = False
        wav = os.path.join(tmp, 'a.wav')
        with wave.open(wav, 'wb') as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); w.writeframes(b''.join(self._audio))
        subprocess.check_call(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '59.82', '-i', os.path.join(tmp, 'f%05d.png'),
                               '-i', wav, '-vf', 'scale=iw*2:ih*2:flags=neighbor', '-c:v', 'libx264', '-preset', 'veryfast',
                               '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', path])
        return path
    def wav(self, path, frames, script=None):
        import wave
        self._audio = []; self.record_audio = True
        for i in range(frames):
            if script: self.set_pad(script(i))
            self.run(1)
        self.record_audio = False
        with wave.open(path, 'wb') as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); w.writeframes(b''.join(self._audio))
        return path

class PsgCh(ctypes.Structure):
    _fields_ = [('freq', ctypes.c_uint16), ('ctrl', ctypes.c_uint8), ('bal', ctypes.c_uint8), ('noise', ctypes.c_uint8),
                ('wave', ctypes.c_uint8 * 32), ('widx', ctypes.c_uint8), ('dda', ctypes.c_uint8), ('phase', ctypes.c_double),
                ('nlfsr', ctypes.c_uint32), ('nacc', ctypes.c_double)]

def psg_channels(p):
    """Current PSG channel registers: list of 6 dicts (freq, ctrl, bal, noise)."""
    p.L.pce_psg_state.restype = ctypes.POINTER(PsgCh * 6)
    assert p.L.pce_psg_ch_size() == ctypes.sizeof(PsgCh)
    chs = p.L.pce_psg_state().contents
    return [dict(freq=c.freq, ctrl=c.ctrl, bal=c.bal, noise=c.noise) for c in chs]
PCE.psg = psg_channels
