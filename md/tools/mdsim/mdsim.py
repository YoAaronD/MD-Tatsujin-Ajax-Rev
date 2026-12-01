"""Python driver for the mdsim headless Mega Drive emulator.

    from mdsim import MD
    m = MD('rom.bin')
    m.run(120)                      # frames
    m.press('S', 2); m.run(60)      # hold Start for 2 frames
    m.shot('out.png')
    m.ram(0xFF003A, 2)              # bytes
"""
import ctypes, os, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, 'libmdsim.so')
BUTTONS = {'U': 1, 'D': 2, 'L': 4, 'R': 8, 'A': 16, 'B': 32, 'C': 64, 'S': 128}

def build():
    srcs = [os.path.join(HERE, f) for f in ('m68k.c', 'md.c', 'z80.c', 'sound.c') if os.path.exists(os.path.join(HERE, f))]
    newest = max(os.path.getmtime(s) for s in srcs + [os.path.join(HERE, 'm68k.h')])
    if not os.path.exists(LIB) or os.path.getmtime(LIB) < newest:
        subprocess.check_call(['gcc', '-O2', '-shared', '-fPIC', '-o', LIB] + srcs + ['-lm'])

class CPU(ctypes.Structure):
    _fields_ = [('d', ctypes.c_uint32 * 8), ('a', ctypes.c_uint32 * 8), ('pc', ctypes.c_uint32),
                ('sr', ctypes.c_uint32), ('usp', ctypes.c_uint32), ('ssp', ctypes.c_uint32),
                ('cyc', ctypes.c_uint32), ('irq', ctypes.c_int), ('stopped', ctypes.c_int),
                ('halted', ctypes.c_int), ('bad', ctypes.c_int), ('bad_op', ctypes.c_uint32),
                ('bad_pc', ctypes.c_uint32), ('trace_pc', ctypes.c_void_p)]

class MD:
    def __init__(self, rom, region='us'):
        build()
        self.L = L = ctypes.CDLL(LIB)
        for f in ('md_fb', 'md_ram', 'md_vram', 'md_regs', 'md_brk_hits'): getattr(L, f).restype = ctypes.POINTER(ctypes.c_uint8)
        L.md_cram.restype = ctypes.POINTER(ctypes.c_uint16)
        L.md_vsram.restype = ctypes.POINTER(ctypes.c_uint16)
        L.md_brk_hits.restype = ctypes.POINTER(ctypes.c_uint32)
        L.md_cpu.restype = ctypes.POINTER(CPU)
        L.md_read16.restype = L.md_read8.restype = ctypes.c_uint32
        data = open(rom, 'rb').read() if isinstance(rom, str) else rom
        L.md_load(data, len(data))
        L.md_set_version({'us': 0xA0, 'jp': 0x20, 'eu': 0xE0}[region])
        L.md_reset()
        self.pad = 0
        self.frames = 0
        self.audio = hasattr(L, 'snd_buf')
        if self.audio:
            L.snd_buf.restype = ctypes.POINTER(ctypes.c_int16)
            L.snd_rate.restype = ctypes.c_double

    # --- running ---
    def run(self, n=1, pad=None, every=None):
        """Run n frames. pad: buttons held (e.g. 'S', 'UR', 'A'). every(frame_index) callback."""
        if pad is not None: self.set_pad(pad)
        for i in range(n):
            self.L.md_frame(); self.frames += 1
            if every: every(i)
            self._check()
        return self

    def set_pad(self, buttons):
        self.pad = sum(BUTTONS[c] for c in buttons) if isinstance(buttons, str) else buttons
        self.L.md_set_pad(0, self.pad)

    def press(self, buttons, frames=2, release=2):
        """Hold buttons for some frames, then release for some frames (a clean edge for the game)."""
        self.run(frames, pad=buttons); self.run(release, pad='')
        return self

    def _check(self):
        c = self.cpu
        if c.bad:
            raise RuntimeError('illegal opcode %04X at %06X (frame %d)' % (c.bad_op, c.bad_pc, self.frames))

    # --- inspection ---
    @property
    def cpu(self): return self.L.md_cpu().contents
    def ram(self, addr, n=1):
        p = self.L.md_ram(); a = addr & 0xFFFF
        return bytes(p[a:a + n])
    def w(self, addr): return self.L.md_read16(addr)
    def b(self, addr): return self.L.md_read8(addr)
    def poke8(self, addr, v): self.L.md_write8(addr, v)
    def poke16(self, addr, v): self.L.md_write16(addr, v)
    def vram(self): return bytes(self.L.md_vram()[0:0x10000])
    def cram(self): return [self.L.md_cram()[i] for i in range(64)]
    def cov_on(self, on=True): self.L.md_cov_set(1 if on else 0)
    def cov(self):
        self.L.md_cov_ptr.restype = ctypes.POINTER(ctypes.c_uint8)
        return bytes(self.L.md_cov_ptr()[0:0x100000])
    def regs(self): return bytes(self.L.md_regs()[0:24])

    def frame_bytes(self):
        return bytes(self.L.md_fb()[0:320 * 224 * 3])
    def image(self):
        from PIL import Image
        im = Image.frombytes('RGB', (320, 224), self.frame_bytes())
        w = self.L.md_width()
        return im.crop((0, 0, w, 224)) if w != 320 else im
    def shot(self, path, scale=2):
        from PIL import Image
        im = self.image()
        if scale != 1: im = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
        im.save(path); return path

    # --- states ---
    def save_state(self):
        n = self.L.md_state_size(); buf = ctypes.create_string_buffer(n)
        self.L.md_state_save(buf); return (buf.raw, self.frames)
    def load_state(self, st):
        raw, fr = st; self.L.md_state_load(raw); self.frames = fr

    # --- breakpoints (hit counters, no stopping) ---
    def breaks(self, pcs):
        arr = (ctypes.c_uint32 * len(pcs))(*pcs); self.L.md_set_breaks(arr, len(pcs)); self._bps = list(pcs)
    def hits(self):
        h = self.L.md_brk_hits(); return {pc: h[i] for i, pc in enumerate(self._bps)}

    # --- audio / clips ---
    def take_audio(self):
        """Return and clear the audio produced since the last call (bytes, int16 stereo)."""
        n = self.L.snd_count(); buf = ctypes.string_at(self.L.snd_buf(), n * 4); self.L.snd_clear()
        return buf

    def clip(self, path, frames, script=None, scale=2):
        """Record frames to an MP4 with audio. script(i) -> buttons string for frame i (optional)."""
        import tempfile, wave
        w = self.L.md_width()
        tmpd = tempfile.mkdtemp()
        raw = os.path.join(tmpd, 'v.rgb'); wav = os.path.join(tmpd, 'a.wav')
        self.take_audio()
        audio = bytearray()
        with open(raw, 'wb') as vf:
            for i in range(frames):
                if script: self.set_pad(script(i) or '')
                self.L.md_frame(); self.frames += 1; self._check()
                vf.write(self.frame_bytes())
                audio += self.take_audio()
        with wave.open(wav, 'wb') as wf:
            wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(int(round(self.L.snd_rate()))); wf.writeframes(bytes(audio))
        vfilter = 'crop=%d:224:0:0,scale=%d:%d:flags=neighbor' % (w, w * scale, 224 * scale)
        subprocess.check_call(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '320x224',
                               '-r', '59.922743', '-i', raw, '-i', wav, '-vf', vfilter, '-c:v', 'libx264', '-preset', 'veryfast',
                               '-pix_fmt', 'yuv420p', '-crf', '18', '-c:a', 'aac', '-b:a', '160k', '-ar', '44100',
                               '-shortest', path])
        return path
