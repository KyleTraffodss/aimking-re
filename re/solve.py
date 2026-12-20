data=open('ak/lib/arm64-v8a/libcrashlytics.so','rb').read()
M=0x7fde12a594b38c6d
def rol(x,r): r&=7; return ((x<<r)|(x>>(8-r)))&0xff if r else x
def ror(x,r): r&=7; return ((x>>r)|(x<<(8-r)))&0xff if r else x
off,ln,key=0x1032fa,0x23,0x63c7f527c7379329
key2=(key^M)+ln
src=data[off:off+ln]
print('key2=%016x'%key2)
for i in range(ln):
    a=(key>>((i&7)*8))&0xff
    b=(key2>>(((i+(i%7))&7)*8))&0xff
    rot=(i%5)+1
    c=src[i]
    if i%3==0: v=a^ror(c,rot)
    elif i%3==1: v=a^rol(c,rot)
    else: v=a^b^c
    print(i, i%3, 'a=%02x b=%02x rot=%d c=%02x -> %02x %r'%(a,b,rot,c,v,chr(v) if 32<=v<127 else '.'))
