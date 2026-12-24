#!/usr/bin/env python3
"""Decode one proven native field-resolver pool entry, without JNI callbacks.

Every lookup base is tied to the original resolver instructions. Only operand
0x0105 is decoded; no global pool count, global DEX id, or actual Java object is
inferred. Root DEX declaration proof is separately read from target-field-validation.
"""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import zipfile
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

HERE=Path(__file__).resolve().parent
APK=Path('C:/Users/acera/Downloads/king-mc-3.6.8.apk')
root_proof=json.loads((HERE/'target-field-validation.json').read_text())
assert root_proof['status']=='PASS'
with zipfile.ZipFile(APK) as z: raw=z.read('lib/arm64-v8a/libcrashlytics-tranpoline.so')
assert sha256(raw).hexdigest()=='155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0'
assert sha256(APK.read_bytes()).hexdigest()=='e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd'
elf=ELFFile(BytesIO(raw));loads=[p for p in elf.iter_segments() if p.header.p_type=='PT_LOAD']
def at(rva,size):
 for segment in loads:
  if segment.header.p_vaddr<=rva and rva+size<=segment.header.p_vaddr+segment.header.p_filesz:
   offset=segment.header.p_offset+rva-segment.header.p_vaddr
   return raw[offset:offset+size]
 raise AssertionError({'not_file_backed':hex(rva),'size':size})
def u32(rva):return struct.unpack('<I',at(rva,4))[0]
def asm(rva):
 ins=next(Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN).disasm(at(rva,4),rva))
 return f'{ins.mnemonic} {ins.op_str}'.strip()

# Exact original instructions that define the lookup terms. If these don't match,
# this particular format is unknown, not a generic JNI-like guess.
proof={0x127C34:'adrp x9, #0x85000',0x127C3C:'mov w8, #0xc',
 0x127C40:'add x9, x9, #0x42c',0x127C44:'madd x28, x26, x8, x9',
 0x127C48:'ldrh w27, [x28]',
 0x127C4C:'adrp x8, #0x83000',0x127C50:'add x8, x8, #0xf9c',
 0x127C58:'ldr w8, [x8, x27, lsl #2]',
 0x127C60:'add x10, x10, #0x88',0x127C68:'ldr w8, [x10, x8, lsl #2]',
 0x127C78:'add x23, x10, x8',
 0x127C8C:'ldrh w8, [x28, #8]',0x127C94:'add x9, x9, #0xa04',
 0x127C9C:'ldr w8, [x9, x8, lsl #2]',0x127CBC:'add x3, x11, x8',
 0x127CB0:'ldr w9, [x28, #4]',0x127CC4:'ldr w9, [x12, x9, lsl #2]',0x127CE0:'add x23, x11, x9'}
for a,e in proof.items():assert asm(a)==e,(hex(a),asm(a),e)
operand=0x0105
metadata=0x8542C+operand*12
assert metadata==0x86068
class_selector,name_selector,type_selector=struct.unpack('<HxxIHxx',at(metadata,12))

# This is deliberately a bounded single-entry decoder, not a universe of strings.
def read_selector_label(index,gate=None):
 middle=u32(gate+index*4) if gate is not None else index
 byte_offset=u32(0x81088+middle*4)
 pointer=0x6C6F4+byte_offset
 data=bytearray()
 for n in range(256):
  byte=at(pointer+n,1)
  if byte==b'\0':break
  data.extend(byte)
 else:raise AssertionError('selector string exceeds explicit bound')
 return {'selector':index,'intermediate':middle,
         'byte_offset':hex(byte_offset),'pointer':hex(pointer),
         'literal_utf8':bytes(data).decode('utf-8')}
owner=read_selector_label(class_selector,0x83F9C)
name=read_selector_label(name_selector)
signature=read_selector_label(type_selector,0x84A04)
trace=json.loads((HERE/'target-field-metadata.json').read_text())
end=trace['terminal_before_unexecuted_callback_or_return'][0]
assert end['called'] is False and end['actual_field_id_returned'] is False
assert owner['literal_utf8']==root_proof['owner']
assert name['literal_utf8']==root_proof['field_name']
assert signature['literal_utf8']==root_proof['field_type']
assert end['field_name_from_native_argument']==name['literal_utf8']
assert end['field_signature_from_native_argument']==signature['literal_utf8']
assert owner['literal_utf8']=='com/core/loadering/guest/IliL1'
assert name['literal_utf8']=='liI1lll11'
assert signature['literal_utf8']=='Lcom/core/loadering/guest/Oo0OOo$IIi1i;'
assert root_proof['field_id_from_root_dex_table']==30712
assert root_proof['lookup_called'] is False and root_proof['field_value_retrieved'] is False
result={'status':'PASS','native_operand':hex(operand),'native_metadata_entry_rva':hex(metadata),
 'native_metadata_bytes':at(metadata,12).hex(),
 'class_selector':owner,'field_name_selector':name,'field_type_selector':signature,
 'raw_dex_field_id':root_proof['field_id_from_root_dex_table'],
 'dex_declaration_access_flags':root_proof['root_dex_definition']['access_flags'],
 'dex_encoded_group':root_proof['root_dex_definition']['encoded_group'],
 'callback_metadata_agreement':True,
 'actual_GetFieldID_or_GetObjectField_called':False,
 'decoder_scope':'Single measured native operand only; no whole-pool discovery or Java-value claim.',
 'actual_runtime_class_object_or_field_value':'UNKNOWN',
 'full_original_Java_Dalvik_bodies_recovered':'0/1412',
 'original_apk_sha256':sha256(APK.read_bytes()).hexdigest(),
 'original_elf_sha256':sha256(raw).hexdigest(),
 'root_declaration_validation' : root_proof}
(HERE/'field-meta-evidence.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('FIELD_META_ONE_ENTRY_PROVEN',hex(metadata),owner['literal_utf8'],name['literal_utf8'],signature['literal_utf8'])
print('NATIVE_FIELD_SELECTOR_VALUES',class_selector,name_selector,type_selector)
print('CONFIRMED SEPARATE DEX FIELD ID',root_proof['field_id_from_root_dex_table'])
print('NO JNI FIELD CALL or runtime field value was fabricated')
