import struct
from capstone import *
data=open('ak/lib/arm64-v8a/libcrashlytics.so','rb').read()
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM); md.detail=True
TEXT_S,TEXT_E=0x164000,0x57ff7c
# find add xN,xN,#imm encodings
def find_add(imm):
    enc=0x91000000|(imm<<10)
    hits=[]
    for o in range(TEXT_S,TEXT_E,4):
        w=struct.unpack_from('<I',data,o)[0]
        if (w & 0xFFC003FF)==(enc & 0xFFC003FF):
            hits.append((o,w))
    return hits
for imm in (0x678,):
    hits=find_add(imm)
    print('add #%x hits:'%imm, len(hits))
    for o,w in hits:
        rn=(w>>5)&31; rd=w&31
        # look back up to 6 instrs for adrp rd
        for k in range(1,7):
            p=o-4*k
            pw=struct.unpack_from('<I',data,p)[0]
            if (pw & 0x9F00001F)==0x90000000:
                prd=pw&31
                if prd==rn:
                    immlo=(pw>>29)&3; immhi=(pw>>5)&0x7ffff
                    v=(immhi<<2)|immlo
                    if v&(1<<20): v-=1<<21
                    tgt=(p & ~0xfff)+(v<<12)
                    print(f'  @0x{o:x} add x{rd},x{rn},#0x{imm:x}  <- adrp @0x{p:x} x{prd} = 0x{tgt:x}  => 0x{tgt+imm:x}')
                    break
