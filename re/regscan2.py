import struct
from capstone import *
from capstone.arm64 import *
data=open('ak/lib/arm64-v8a/libcrashlytics.so','rb').read()
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM); md.detail=True
hits=[]
for i in md.disasm(data[0x164000:0x57ff7c],0x164000):
    if i.id==ARM64_INS_LDR and len(i.operands)==2 and i.operands[1].type==ARM64_OP_MEM:
        m=i.operands[1].mem
        if m.disp==0x6b8 and m.index==0:
            hits.append((i.address,i.op_str))
print('ldr with disp 0x6b8:',len(hits))
for a,s in hits: print(f'  0x{a:x}  {s}')
