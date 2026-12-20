from elftools.elf.elffile import ELFFile
import struct
data=open('ak/lib/arm64-v8a/libcrashlytics.so','rb').read()
e=ELFFile(open('ak/lib/arm64-v8a/libcrashlytics.so','rb'))
rel={}
for sec in e.iter_sections():
    if sec.name=='.rela.dyn':
        for r in sec.iter_relocations():
            rel[r['r_offset']]=r['r_addend']
names={0x97391:'nativeAutoQueueTick',0x9c971:'nativeTouchesMove',0xa1f32:'nativeTouchesEnd',
 0xa396f:'nativePhysicsBlocked',0xb3945:'nativeRealGestureReport',0xbbc44:'nativeTouchesCancel',
 0xbf241:'nativeRealGestureClaim',0xbf2a9:'nativeLoad',0xbf412:'nativeTouchesBegin',0xc0e99:'nativeMark'}
# reverse: addend -> list of offsets
rev={}
for off,add in rel.items():
    rev.setdefault(add,[]).append(off)
for a,n in names.items():
    hits=rev.get(a,[])
    print(f'{n} @0x{a:x}: {len(hits)} reloc refs', [hex(h) for h in hits])
