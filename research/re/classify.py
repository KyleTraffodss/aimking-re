import sys
from capstone import *
data=open('ak/lib/arm64-v8a/libcrashlytics.so','rb').read()
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
def stats(lo,hi,label):
    ins=list(md.disasm(data[lo:hi],lo))
    movk=sum(1 for i in ins if i.mnemonic=='movk' and ', lsl #16' in i.op_str)
    cmp=sum(1 for i in ins if i.mnemonic=='cmp')
    beq=sum(1 for i in ins if i.mnemonic.startswith('b.') )
    br=sum(1 for i in ins if i.mnemonic in ('br','blr'))
    print(f'{label:34s} 0x{lo:x}-0x{hi:x} n={len(ins):4d} movk16={movk:3d} cmp={cmp:3d} b.cond={beq:3d} br/blr={br:3d}')
stats(0x165cd0,0x165d04,'nativeRealGestureClaim')
stats(0x165d04,0x165d0c,'nativePhysicsBlocked')
stats(0x165c7c,0x165cd0,'nativeRealGestureReport')
stats(0x165d0c,0x166590,'nativeAutoQueueTick')
stats(0x2a16fc,0x2a1800,'claim impl 0x2a16fc')
stats(0x2a12a4,0x2a1400,'report impl 0x2a12a4')
stats(0x167034,0x167298,'decrypt (known flattened)')
stats(0x1c1604,0x1c2000,'reg-fn (known flattened)')
