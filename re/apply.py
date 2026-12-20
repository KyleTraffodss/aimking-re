import struct, shutil
from elftools.elf.elffile import ELFFile
SRC='ak/lib/arm64-v8a/libcrashlytics.so'; DST='re/libcrashlytics.patched.so'
shutil.copy(SRC,DST)
d=bytearray(open(DST,'rb').read())
claim=open('re/claim.bin','rb').read(); report=open('re/report.bin','rb').read()

# 1) extend RX PT_LOAD (index 2) filesz/memsz 0x441670 -> 0x442000
e=ELFFile(open(SRC,'rb'))
segs=list(e.iter_segments())
idx=[i for i,s in enumerate(segs) if s['p_type']=='PT_LOAD' and s['p_vaddr']==0x140000][0]
ph=e['e_phoff']+idx*e['e_phentsize']
print('PT_LOAD idx',idx,'phdr@0x%x'%ph,'filesz@0x%x'%(ph+32),'memsz@0x%x'%(ph+40))
struct.pack_into('<Q',d,ph+32,0x442000)
struct.pack_into('<Q',d,ph+40,0x442000)

# 2) wrappers + strings
d[0x581670:0x581670+len(claim)]=claim
d[0x581700:0x581700+len(report)]=report
d[0x5817c0:0x5817c0+8]=b'AKCLAIM\0'
d[0x5817d0:0x5817d0+10]=b'%lld %lld\0'
d[0x5817f0:0x5817f0+9]=b'AKREPORT\0'
d[0x581800:0x581800+19]=b'%lld %lld %d %f %f\0'

# 3) patch rela.dyn addends
patches={0x3390:0x581670, 0x3348:0x581700}   # claim imp, report imp
for off,val in patches.items():
    old=struct.unpack_from('<Q',d,off)[0]
    struct.pack_into('<Q',d,off,val)
    print('rela addend @0x%x: 0x%x -> 0x%x'%(off,old,val))
open(DST,'wb').write(d)
print('written',DST,len(d))
