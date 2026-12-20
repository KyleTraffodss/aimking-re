import struct,sys,re
from capstone import *
data=open('ak/lib/arm64-v8a/libcrashlytics.so','rb').read()
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
lo,hi=int(sys.argv[1],16),int(sys.argv[2],16)
ins=list(md.disasm(data[lo:hi],lo))
for idx,i in enumerate(ins):
    if i.mnemonic=='bl' and i.op_str=='#0x167034':
        key=0; ln=None; src=None
        for j in range(idx-1,max(0,idx-40),-1):
            p=ins[j]; m=p.op_str
            if p.mnemonic=='mov' and m.startswith('x2, #'):
                key=int(m.split('#')[1],16)
            elif p.mnemonic=='movk' and m.startswith('x2, #'):
                mm=re.match(r'x2, #(0x[0-9a-f]+), lsl #(\d+)',m)
                if mm: key|=int(mm.group(1),16)<<int(mm.group(2))
            elif p.mnemonic=='mov' and m.startswith('w1, #') and ln is None:
                ln=int(m.split('#')[1],16)
            elif p.mnemonic=='add' and m.startswith('x11, x11, #') and src is None:
                off=int(m.split('#')[1],16)
                for k in range(j-1,max(0,j-4),-1):
                    if ins[k].mnemonic=='adrp' and ins[k].op_str.startswith('x11, #'):
                        src=int(ins[k].op_str.split('#')[1],16)+off; break
        print(f'bl@0x{i.address:x} key=0x{key:x} len={ln} src={hex(src) if src else "?"}')
