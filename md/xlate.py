"""Translate JP (JuJu Densetsu) ROM addresses to another release of the same game.

For an address X we take short byte windows near X from the JP ROM, skip any window
that contains something that looks like a ROM pointer (those differ between releases),
and look each one up in the target ROM. A window found exactly once gives the delta;
all agreeing windows must give the same delta, or we refuse.
"""
import struct

def _ptrlike(w):
    for i in range(0, len(w) - 3, 2):
        v = struct.unpack('>I', w[i:i+4])[0]
        if 0x200 <= v < 0x80000: return True
    return False

class Xlate:
    def __init__(self, src, dst, win=12):
        self.src, self.dst, self.win = src, dst, win
        self.cache = {}
        if src == dst: self.ident = True
        else: self.ident = False

    def __call__(self, x):
        if self.ident or x >= 0xFF0000: return x
        if x in self.cache: return self.cache[x]
        try:
            y = self._direct(x)
        except ValueError:
            y = None
            # fall back to a nearby address's delta, but only if the bytes agree once
            # pointer-like longs are masked out
            for k in range(2, 130, 2):
                for n in (x - k, x + k):
                    try: d = self._direct(n) - n
                    except ValueError: continue
                    if self._masked_eq(x, x + d, 24): y = x + d; break
                if y is not None: break
            if y is None: raise ValueError('cannot locate $%X in target ROM' % x)
        self.cache[x] = y
        return y

    def _direct(self, x):
        deltas = {}
        for off in range(-48, 49, 2):
            s = x + off
            w = self.src[s:s+self.win]
            if len(w) < self.win or _ptrlike(w) or w.count(w[0]) == len(w): continue
            i = self.dst.find(w)
            if i < 0 or self.dst.find(w, i + 1) >= 0: continue
            dl = i - s
            deltas[dl] = deltas.get(dl, 0) + 1
        if not deltas: raise ValueError('cannot locate $%X in target ROM' % x)
        best = max(deltas, key=deltas.get)
        # the winner must clearly dominate
        if sum(deltas.values()) - deltas[best] > deltas[best] // 3:
            raise ValueError('ambiguous translation for $%X: %s' % (x, {hex(k): v for k, v in deltas.items()}))
        return x + best

    def _masked_eq(self, s, d, n):
        a = bytearray(self.src[s:s+n]); b = bytearray(self.dst[d:d+n])
        if len(a) != n or len(b) != n: return False
        for buf in (a, b):
            for i in range(0, n - 3, 2):
                v = struct.unpack('>I', buf[i:i+4])[0]
                if 0x200 <= v < 0x80000: buf[i:i+4] = b'\0\0\0\0'
        return a == b

    def relocate(self, bytestr):
        """Translate ROM-pointer longs inside a byte string (e.g. 'jsr $ABF0' operands)."""
        b = bytearray(bytestr)
        for i in range(0, len(b) - 3, 2):
            v = struct.unpack('>I', b[i:i+4])[0]
            if 0x200 <= v < 0x80000:
                b[i:i+4] = struct.pack('>I', self(v))
        return bytes(b)
