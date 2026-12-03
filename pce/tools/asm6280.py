#!/usr/bin/env python3
"""Small two-pass HuC6280 assembler (the opcode table is dis6280.py's, inverted).

    from asm6280 import assemble
    code, labels = assemble(src, org=0xD982, syms={'RAM_RULES': 0x36F7})

Syntax, one statement per line, ';' starts a comment:
    name:                    label
    NAME = expr              constant (must not be a forward reference)
    LDA #expr  LDA #<expr  LDA #>expr      immediate (< low byte, > high byte)
    LDA expr   LDA expr,X  LDA expr,Y  LDA (expr)  LDA (expr,X)  LDA (expr),Y  JMP (expr)  JMP (expr,X)
    ASL A      BBS3 zp,label   TII src,dst,len   TST #imm,expr[,X]
    .db 1,2,"TEXT"   .dw expr,...
Expressions are Python with $hex numbers. Zero page is used only for an operand written as a 1-2 digit number
($05, 38), a constant defined that way (ZP = $26) or an expression of such constants (ZP+1); $0000-style (3-4 digit) numbers, labels and other
constants are absolute, so the I/O page ($0000 VDC, $0400 VCE) is never turned into zero page.
"""
import re, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dis6280 import T, M

OPS = {}
for code, (name, mode) in T.items():
    OPS.setdefault(name, {})[mode] = code
OPS['INC']['acc'] = 0x1A; OPS['DEC']['acc'] = 0x3A


class AsmError(Exception):
    pass


def _expr(s, syms, required):
    s = s.strip()
    py = re.sub(r'\$([0-9A-Fa-f]+)', lambda m: '0x' + m.group(1), s)
    try:
        return eval(py, {'__builtins__': {}}, syms)
    except NameError:
        if required:
            raise AsmError('undefined symbol in: ' + s)
        return None


def _val(e, syms, req):
    e = e.strip()
    if e.startswith('<'): v = _expr(e[1:], syms, req); return None if v is None else v & 0xFF
    if e.startswith('>'): v = _expr(e[1:], syms, req); return None if v is None else (v >> 8) & 0xFF
    return _expr(e, syms, req)


def _split_args(s):
    out, depth, cur, q = [], 0, '', False
    for ch in s:
        if ch == '"': q = not q
        if not q and ch == '(':
            depth += 1
        elif not q and ch == ')':
            depth -= 1
        if ch == ',' and depth == 0 and not q:
            out.append(cur); cur = ''
        else:
            cur += ch
    out.append(cur)
    return [x.strip() for x in out]


ZPSYMS = set()


def _short(text):
    """Zero-page form: only 1-2 digit hex / small decimal literals and zero-page constants (e.g. PTR+1)."""
    t = text.strip()
    if re.search(r'\$[0-9A-Fa-f]{3,}', t): return False
    names = re.findall(r'[A-Za-z_]\w*', re.sub(r'\$[0-9A-Fa-f]+', '', t))
    return all(n in ZPSYMS for n in names) and bool(names or re.fullmatch(r'\$[0-9A-Fa-f]{1,2}|\d{1,3}', t))


def assemble(src, org, syms=None):
    ZPSYMS.clear()
    syms = dict(syms or {})
    for k, v in syms.items():
        if isinstance(v, int) and v < 0x100: ZPSYMS.add(k)
    lines = []
    for n, raw in enumerate(src.splitlines(), 1):
        line = raw.split(';')[0].rstrip()
        if not line.strip():
            continue
        lines.append((n, line))
    sizes = {}
    decisions = {}
    for pas in (1, 2):
        pc = org
        out = bytearray()
        for n, line in lines:
            try:
                s = line.strip()
                m = re.match(r'^([A-Za-z_][\w]*):\s*(.*)$', s)
                if m:
                    if pas == 1:
                        if m.group(1) in syms: raise AsmError('duplicate label ' + m.group(1))
                        syms[m.group(1)] = pc
                    s = m.group(2).strip()
                    if not s: continue
                m = re.match(r'^([A-Za-z_]\w*)\s*=\s*(.+)$', s)
                if m:
                    if pas == 1:
                        syms[m.group(1)] = _expr(m.group(2), syms, True)
                        if _short(m.group(2)): ZPSYMS.add(m.group(1))
                    continue
                parts = s.split(None, 1)
                mn = parts[0].upper(); arg = parts[1].strip() if len(parts) > 1 else ''
                b = _stmt(mn, arg, pc, syms, pas, n, decisions)
                if pas == 1: sizes[n] = len(b)
                elif len(b) != sizes[n]: raise AsmError('size changed between passes')
                out += b; pc += len(b)
            except AsmError as e:
                raise AsmError('line %d: %s\n    %s' % (n, e, line.strip()))
    labels = {k: v for k, v in syms.items()}
    return bytes(out), labels


def _stmt(mn, arg, pc, syms, pas, n, dec):
    req = pas == 2
    if mn == '.DB':
        b = bytearray()
        for a in _split_args(arg):
            if a.startswith('"'):
                b += a[1:-1].encode('ascii')
            else:
                v = _val(a, syms, req); b.append((v or 0) & 0xFF)
        return bytes(b)
    if mn == '.DW':
        b = bytearray()
        for a in _split_args(arg):
            v = _val(a, syms, req) or 0; b += bytes([v & 0xFF, (v >> 8) & 0xFF])
        return bytes(b)
    if mn not in OPS:
        raise AsmError('unknown mnemonic ' + mn)
    modes = OPS[mn]

    def val(e): return _val(e, syms, req)

    def rel(target, at):
        if not req: return 0
        d = target - at
        if not -128 <= d < 128: raise AsmError('branch out of range (%d)' % d)
        return d & 0xFF

    if not arg or arg.upper() == 'A':
        mode = 'acc' if 'acc' in modes and (arg.upper() == 'A' or 'imp' not in modes) else 'imp'
        if mode not in modes: raise AsmError('mode')
        return bytes([modes[mode]])
    if 'rel' in modes:
        t = val(arg) or 0
        return bytes([modes['rel'], rel(t, pc + 2)])
    if 'zrel' in modes:
        zp, lab = _split_args(arg)
        if not _short(zp): raise AsmError('%s needs a zero-page operand, not %s' % (mn, zp))
        z = val(zp) or 0; t = val(lab) or 0
        return bytes([modes['zrel'], z & 0xFF, rel(t, pc + 3)])
    if 'blk' in modes:
        a = [val(x) or 0 for x in _split_args(arg)]
        b = bytes([modes['blk']])
        for v in a: b += bytes([v & 0xFF, (v >> 8) & 0xFF])
        return b
    if mn == 'TST':
        a = _split_args(arg)
        im = val(a[0][1:]) or 0; t = val(a[1]); x = len(a) > 2
        key = (n, 'tst')
        if pas == 1: dec[key] = t is not None and t < 0x100 and _short(a[1])
        mode = ('imzx' if x else 'imzp') if dec[key] else ('imax' if x else 'imab')
        t = t or 0
        return bytes([modes[mode], im & 0xFF]) + (bytes([t & 0xFF]) if dec[key] else bytes([t & 0xFF, t >> 8]))
    if arg.startswith('#'):
        v = val(arg[1:]) or 0
        return bytes([modes['imm'], v & 0xFF])
    m = re.match(r'^\((.+),\s*[Xx]\)$', arg)
    if m:
        v = val(m.group(1)) or 0
        if 'iax' in modes: return bytes([modes['iax'], v & 0xFF, v >> 8])
        return bytes([modes['izx'], v & 0xFF])
    m = re.match(r'^\((.+)\),\s*[Yy]$', arg)
    if m:
        v = val(m.group(1)) or 0
        return bytes([modes['izy'], v & 0xFF])
    m = re.match(r'^\((.+)\)$', arg)
    if m:
        v = val(m.group(1)) or 0
        if 'ind' in modes: return bytes([modes['ind'], v & 0xFF, v >> 8])
        return bytes([modes['izp'], v & 0xFF])
    idx = ''
    m = re.match(r'^(.+),\s*([XxYy])$', arg)
    if m: arg, idx = m.group(1), m.group(2).upper()
    v = val(arg)
    key = (n, 'zp')
    if pas == 1:
        zpm = {'': 'zp', 'X': 'zpx', 'Y': 'zpy'}[idx]
        dec[key] = v is not None and v < 0x100 and zpm in modes and _short(arg)
    if dec[key]:
        mode = {'': 'zp', 'X': 'zpx', 'Y': 'zpy'}[idx]
        return bytes([modes[mode], (v or 0) & 0xFF])
    mode = {'': 'abs', 'X': 'abx', 'Y': 'aby'}[idx]
    if mode not in modes: raise AsmError('no %s mode' % mode)
    v = v or 0
    return bytes([modes[mode], v & 0xFF, (v >> 8) & 0xFF])


if __name__ == '__main__':
    code, lab = assemble(open(sys.argv[1]).read(), int(sys.argv[2], 0))
    print(code.hex())
