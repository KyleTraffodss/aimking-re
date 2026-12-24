#!/usr/bin/env python3
"""Direct byte/provenance checks for the newly resolved protected target.

No method ID, invocation success, allocator identity or JNI callback result is
assumed. A PLT symbol name does not recover the function body selected at runtime.
The registered native wrapper itself provides the stream and argument-frame data.
"""
from hashlib import sha256
from io import BytesIO
import csv
import json
from pathlib import Path
import struct
import zipfile
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
sys.path.insert(0,str(BASE/'research'/'ordinary-jni'))
from validate import DexBytes

APK=Path('C:/Users/acera/Downloads/king-mc-3.6.8.apk')
APK_SHA='e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd'
VM_SHA='155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0'
CLASS='Lcom/core/loadering/guest/IliL1;'
NAME='ooo0oOoo0OO'
SIGNATURE='(Ljava/lang/String;Ljava/lang/String;Ljava/util/List;Ljava/lang/String;Lorg/json/JSONObject;)V'

assert sha256(APK.read_bytes()).hexdigest()==APK_SHA
with zipfile.ZipFile(APK) as z:
    raw=z.read('lib/arm64-v8a/libcrashlytics-tranpoline.so')
    dex=DexBytes(z.read('classes.dex'))
assert len(raw)==1403544 and sha256(raw).hexdigest()==VM_SHA
elf=ELFFile(BytesIO(raw))
loads=[p for p in elf.iter_segments() if p.header.p_type=='PT_LOAD']
def at(rva,size):
    for segment in loads:
        if segment.header.p_vaddr<=rva and rva+size<=segment.header.p_vaddr+segment.header.p_filesz:
            offset=segment.header.p_offset+rva-segment.header.p_vaddr
            return raw[offset:offset+size]
    raise AssertionError((hex(rva),size,'not file backed'))

def asm(rva):
    i=next(Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN).disasm(at(rva,4),rva))
    return f'{i.mnemonic} {i.op_str}'.strip()

raw_declaration=[]
for item in dex.class_items({CLASS})[CLASS]:
    owner,name,sig=dex.method_ref(item['method_id'])
    if name==NAME and sig==SIGNATURE:
        assert dex.types[owner]==CLASS
        assert item['method_id']==31207
        assert item['access']==0x102 and item['code_off']==0
        raw_declaration.append({'method_id':item['method_id'],'access_flags':hex(item['access']),'code_off':item['code_off']})
assert len(raw_declaration)==1
with (BASE/'research/nmm-recovery/nmm_method_map_verified.csv').open(encoding='utf-8-sig') as f:
    rows=[row for row in csv.DictReader(f) if row['class']==CLASS and row['name']==NAME and row['signature']==SIGNATURE]
assert len(rows)==1
row=rows[0]
assert int(row['method_id_index'])==31207 and int(row['access_flags'])==0x102
wrapper=int(row['native_wrapper_rva'])
record=int(row['method_record_rva'])
assert wrapper==0x115B28 and record==0x1510D8
rels=[]
for rel in elf.get_section_by_name('.rela.dyn').iter_relocations():
    if rel.entry.r_offset==record+8:
        assert rel.entry.r_info_type==1027 and rel.entry.r_addend==wrapper
        rels.append(rel)
assert len(rels)==1
required={
    0x115B28:'sub sp, sp, #0x90',
    0x115B50:'mov x24, x1', 0x115B54:'mov x25, x0',
    0x115B58:'mov w0, #0x1a', 0x115B5C:'mov w1, #9',
    0x115B60:'mov x19, x6', 0x115B64:'mov x20, x5', 0x115B68:'mov x21, x4',
    0x115B6C:'mov x22, x3', 0x115B70:'mov x23, x2',
    0x115B78:'bl #0x14c1f0',
    0x115B7C:'add x8, x0, #0xd0',
    0x115B84:'adrp x10, #0xad000', 0x115B9C:'add x10, x10, #0xe6',
    0x115B90:'stp x24, x23, [x0, #0xa0]',
    0x115B94:'stp x22, x21, [x0, #0xb0]',
    0x115B98:'stp x20, x19, [x0, #0xc0]',
    0x115BA4:'str w9, [x0, #0xe4]', 0x115BA8:'strh w9, [x0, #0xe8]',
    0x115BA0:'mov w11, #0x1d7', 0x115BBC:'str x10, [sp]',
    0x115BC0:'str w11, [sp, #8]', 0x115BC8:'bl #0x14c1e0',
}
for address,expected in required.items():
    assert asm(address)==expected,(hex(address),asm(address),expected)
stream=0xAD0E6
unit_count=0x1D7
byte_count=unit_count*2
stream_bytes=at(stream,byte_count)
assert len(stream_bytes)==byte_count
assert 0xD0%8==0 and 0xD0//8==26
argument_placeholders=[]
for i,(offset,source) in enumerate(((0xA0,'x1'),(0xA8,'x2'),(0xB0,'x3'),(0xB8,'x4'),(0xC0,'x5'),(0xC8,'x6')),20):
    assert offset//8==i
    argument_placeholders.append({'register_index':i,'from':source,'relative_value_offset':hex(offset)})
assert 0xE4-0xD0==20 and 0xE8-0xD0==24
# Flag w9 literal0x01010101 followed by truncated halfword0x0101.
assert asm(0x115B80)=='mov w9, #0x1010101'
assert at(0x115B80,4)==bytes.fromhex('e9c30032') # mov w9,#0x01010101
imports={}
for entry in elf.get_section_by_name('.rela.plt').iter_relocations():
    symbols=list(elf.get_section_by_name('.dynsym').iter_symbols())
    symbol=symbols[entry.entry.r_info_sym]
    imports[entry.entry.r_offset]={'name':symbol.name,'defined_local':symbol.entry.st_shndx!='SHN_UNDEF'}
assert imports[0x156F78]['name']=='vmInterpret'
assert imports[0x156F90]['name']=='strlen'
assert imports[0x156F98]['name']=='__strncpy_chk'
out={
 'status':'PASS','original_apk_sha256':APK_SHA,'original_elf_sha256':VM_SHA,
 'method_identity':{'class':CLASS,'name':NAME,'signature':SIGNATURE,
                    'raw_root_dex_declarations':raw_declaration,
                    'record_rva':hex(record),'wrapper':hex(wrapper)},
 'arg_frame_layout':{'returned_pointer_read_by_wrapper':'x0','other_registers':'UNKNOWN',
                     'flags_pointer':'x0+0xd0','derived_register_count':26,
                     'preserved_inputs':argument_placeholders,'reference_flags_20_25':[1]*6},
 'target_vm_stream':{'rva':hex(stream),'unit_count':unit_count,'byte_count':byte_count,
                    'raw_sha256':sha256(stream_bytes).hexdigest(),
                    'first_16_code_units':[hex(u) for u in struct.unpack('<16H',stream_bytes[:32])]},
 'literal_asm_proofs':{hex(addr):asm(addr) for addr in required},
 'imports':{hex(k):v for k,v in imports.items() if k in (0x156F78,0x156F90,0x156F98)},
 'strict_unknowns':[
    'actual function body selected through each dynamic import/PLT at runtime',
    'helper return semantics, helper allocation identity, and actual lifetime of x0 memory',
    'any method ID, GetMethodID success, or real invocation of this target',
    'actual classes, JNI objects, type-specific values, and uninitialized registers',
    'both VK/Java/business behavior and network/SDK purpose'],
 'original_java_dalvik_body_reconstructed':False,'full_body_count':'0/1412'}
(HERE/'next-stream-evidence.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print('NEW_TARGET_WRAPPER_AND_NATIVE_STREAM_PASS')
print('STREAM',hex(stream),'UNITS',unit_count,'BYTES',byte_count,'SHA256',out['target_vm_stream']['raw_sha256'])
print('INPUT_INDICES',[x['register_index'] for x in argument_placeholders])
print('RAW_DEX_NMM_RELOCATION_CHECKED; HELPER SEMANTICS AND ANDROID LOOKUP REMAIN UNKNOWN')
