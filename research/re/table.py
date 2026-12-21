import struct
from elftools.elf.elffile import ELFFile
f=open('ak/lib/arm64-v8a/libcrashlytics.so','rb'); data=f.read()
e=ELFFile(open('ak/lib/arm64-v8a/libcrashlytics.so','rb'))
# build reloc map for .rela.dyn
rel={}
for sec in e.iter_sections():
    if sec.name in ('.rela.dyn','.rela.plt'):
        for r in sec.iter_relocations():
            rel[r['r_offset']]=(r['r_info_type'], r['r_addend'])
def cstr(a):
    if a==0: return None
    s=data[a:data.index(b'\0',a)]
    return s.decode('latin1')
def resolve(a):
    if a in rel:
        t,add=rel[a]
        return add, f'RELOC type={t}'
    return a,'raw'
base=0x585678
for i in range(6):
    o=base+i*24
    name,sig,fn=struct.unpack_from('<QQQ',data,o)
    fnv,note=resolve(o+16)
    print(f'[{i}] @0x{o:x} name=0x{name:x} {cstr(name)!r}')
    print(f'      sig=0x{sig:x} {cstr(sig)!r}')
    print(f'      fn=0x{fn:x} -> 0x{fnv:x} ({note})')
