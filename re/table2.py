from elftools.elf.elffile import ELFFile
import struct
data=open('ak/lib/arm64-v8a/libcrashlytics.so','rb').read()
e=ELFFile(open('ak/lib/arm64-v8a/libcrashlytics.so','rb'))
rel={}
for sec in e.iter_sections():
    if sec.name in ('.rela.dyn','.rela.plt'):
        for r in sec.iter_relocations():
            rel[r['r_offset']]=(r['r_info_type'], r['r_addend'])
def cstr(a):
    if not a: return None
    try: return data[a:data.index(b'\0',a)].decode('latin1')
    except ValueError: return '<no NUL>'
def val(o):
    if o in rel:
        t,add=rel[o]; return add, f'rel{t}'
    return struct.unpack_from('<Q',data,o)[0], 'raw'
def dump(base,n,label):
    print(f'=== {label} @0x{base:x} ({n} entries) ===')
    for i in range(n):
        o=base+i*24
        nv,nt=val(o); sv,st=val(o+8); fv,ft=val(o+16)
        print(f'[{i}] 0x{o:x}  name=0x{nv:x} {cstr(nv)!r}')
        print(f'          sig =0x{sv:x} {cstr(sv)!r}')
        print(f'          imp =0x{fv:x} ({ft})')
dump(0x585678,6,'BallDataNative')
dump(0x585ab0,6,'table@0x585ab0')
