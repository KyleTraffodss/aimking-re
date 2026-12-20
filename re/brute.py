data=open('ak/lib/arm64-v8a/libcrashlytics.so','rb').read()
M=0x7fde12a594b38c6d
def rol(x,r): r&=7; return ((x<<r)|(x>>(8-r)))&0xff if r else x
def ror(x,r): r&=7; return ((x>>r)|(x<<(8-r)))&0xff if r else x
off,ln,key=0x1032fa,0x23,0x63c7f527c7379329
src=data[off:off+ln]
print('raw:',src.hex())
# required a per index given candidate plaintext
def req(P):
    A={}
    for i in range(ln):
        rot=(i%5)+1; c=src[i]
        if i%3==0: A[i]=P[i]^ror(c,rot)
        elif i%3==1: A[i]=P[i]^rol(c,rot)
        else: A[i]=None  # a^b
    return A
for cand in [b'com/aimline/pro/jnihooklib/MethodUtils', b'com/aimline/pro/jnihooklib/JniHook',
             b'com/aimline/pro/jnihooklib/ReflectCore']:
    P=cand[:ln].ljust(ln,b'\0')
    A=req(P)
    # check consistency: a[i] should equal byte(i&7) of key
    ok=True; keyb={}
    for i,v in A.items():
        if v is None: continue
        k=i&7
        if k in keyb and keyb[k]!=v: ok=False
        keyb[k]=v
    print(cand[:ln], 'consistent' if ok else 'INCONSISTENT', {k:hex(v) for k,v in sorted(keyb.items())})
