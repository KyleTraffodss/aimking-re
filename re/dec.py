data=open('ak/lib/arm64-v8a/libcrashlytics.so','rb').read()
M=0x7fde12a594b38c6d
def rol(x,r): r&=7; return ((x<<r)|(x>>(8-r)))&0xff if r else x
def ror(x,r): r&=7; return ((x>>r)|(x<<(8-r)))&0xff if r else x
def dec(src_off,ln,key):
    key2=(key^M)+ln
    out=bytearray(data[src_off:src_off+ln])
    for i in range(ln):
        a=(key>>((i&7)*8))&0xff
        b=(key2>>((i%7)*8))&0xff
        rot=(i%5)+1; c=out[i]
        if i%3==0: out[i]=a^ror(c,rot)
        elif i%3==1: out[i]=a^rol(c,rot)
        else: out[i]=a^b^c
    return bytes(out)
if __name__=='__main__':
    for off,ln,key,lab in [
        (0x1032fa,0x23,0x63c7f527c7379329,'class'),
        (0x10331d,0x0d,0x03eb779f35a3cf53,'m0'),
        (0x10332a,0x0e,0x6585b717db47f717,'m1'),
        (0x103338,0x0e,0x535767197f83d927,'m2'),
        (0x103346,0x0e,0x85c9333d0d914945,'m3'),
    ]:
        print(lab, dec(off,ln,key))
