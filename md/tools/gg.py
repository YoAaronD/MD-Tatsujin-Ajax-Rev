import sys,struct
A="ABCDEFGHJKLMNPRSTVWXYZ0123456789"
def dec(c):
    c=c.replace('-','')
    bits=''.join(format(A.index(ch),'05b') for ch in c)
    lay="ijklmnopIJKLMNOPABCDEFGHdefghabcQRSTUVWX"
    m=dict(zip(lay,bits))
    addr=int(''.join(m[x] for x in "ABCDEFGHIJKLMNOPQRSTUVWX"),2)
    data=int(''.join(m[x] for x in "abcdefghijklmnop"),2)
    return addr,data
rom=open('rom.bin','rb').read()
for line in sys.stdin:
    if not line.strip(): continue
    code,desc=line.strip().split(' ',1)
    a,d=dec(code)
    orig=struct.unpack('>H',rom[a:a+2])[0] if a<len(rom) else None
    print(f"{code} {a:06X} new={d:04X} orig={orig:04X}  {desc}")
