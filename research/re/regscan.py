import struct
data=open('ak/lib/arm64-v8a/libcrashlytics.so','rb').read()
enc=0xF9400000|(0x6b8<<10)
hits=[]
for o in range(0x164000,0x57ff7c,4):
    w=struct.unpack_from('<I',data,o)[0]
    if (w & 0xFFFFFC00)==enc:
        hits.append((o,w))
print('exact ldr xN,[xM,#0x6b8] sites:',len(hits))
for o,w in hits:
    print(f'  0x{o:x}  Rt=x{w&31} Rn=x{(w>>5)&31}')
