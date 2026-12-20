from elftools.elf.elffile import ELFFile
f=open('ak/lib/arm64-v8a/libcrashlytics.so','rb'); data=f.read()
e=ELFFile(open('ak/lib/arm64-v8a/libcrashlytics.so','rb'))
# collect all RELATIVE relocs: offset -> addend
rel={}
for sec in e.iter_sections():
    if sec.name=='.rela.dyn':
        for r in sec.iter_relocations():
            rel[r['r_offset']]=r['r_addend']
print('total rela.dyn', len(rel))
# find strings of interest
import re
targets={}
for m in re.finditer(rb'native[A-Za-z0-9_]{2,40}\x00', data):
    targets[m.start()]=m.group()[:-1].decode()
print('native* strings:', len(targets))
for a,s in sorted(targets.items()):
    print(hex(a), s)
