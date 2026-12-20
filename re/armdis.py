import sys
from capstone import *
from capstone.arm64 import *
data=open('ak/lib/arm64-v8a/libcrashlytics.so','rb').read()
md=Cs(CS_ARCH_ARM64, CS_MODE_ARM)
md.detail=True
def dis(start,end,label=''):
    print(f'--- {label} {hex(start)}..{hex(end)} ---')
    for i in md.disasm(data[start:end], start):
        print(f'{i.address:08x}: {i.bytes.hex():<10} {i.mnemonic:<8} {i.op_str}')
if __name__=='__main__':
    a=int(sys.argv[1],16); b=int(sys.argv[2],16)
    dis(a,b)
