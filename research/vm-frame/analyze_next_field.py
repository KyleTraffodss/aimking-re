#!/usr/bin/env python3
"""Prove the next target stream's field metadata and getter ABI, without field values."""
import os
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import struct
import sys
import urllib.request
import zipfile
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
sys.path.insert(0, str(BASE/'research'/'ordinary-jni'))
from validate import DexBytes, uleb

APK = Path('C:/Users/acera/Downloads/king-mc-3.6.8.apk')
APK_HASH = 'e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd'
assert sha256(APK.read_bytes()).hexdigest() == APK_HASH
with zipfile.ZipFile(APK) as z:
    raw = z.read('lib/arm64-v8a/libcrashlytics-tranpoline.so')
    dex = DexBytes(z.read('classes.dex'))
assert sha256(raw).hexdigest() == '155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0'
elf = ELFFile(BytesIO(raw))
loads = [p for p in elf.iter_segments() if p.header.p_type == 'PT_LOAD']
loads.sort(key=lambda p: p.header.p_offset)
def at(rva, size):
    for part in loads:
        if part.header.p_vaddr <= rva and rva+size <= part.header.p_vaddr + part.header.p_filesz:
            off = part.header.p_offset + rva-part.header.p_vaddr
            return raw[off:off+size]
    raise AssertionError((hex(rva), size, 'not file-backed'))
def u32(rva):
    return struct.unpack('<I', at(rva, 4))[0]
def asm(rva):
    ins = next(Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN).disasm(at(rva,4), rva))
    return f'{ins.mnemonic} {ins.op_str}'.strip()

# Exact bases and integer stride learned from the resolver instructions, not
# extrapolated table counts. Reject any invalid encoding/file-backed boundary.
for address, expected in [
    (0x127C34,'adrp x9, #0x85000'), (0x127C3C,'mov w8, #0xc'),
    (0x127C40,'add x9, x9, #0x42c'), (0x127C44,'madd x28, x26, x8, x9'),
    (0x127C48,'ldrh w27, [x28]'), (0x127CB0,'ldr w9, [x28, #4]')]:
    assert asm(address) == expected
operand = 0x19B
metadata = 0x8542C + operand*12
assert metadata == 0x86770
selector_class, selector_name, selector_type = struct.unpack('<HxxIHxx',at(metadata,12))
def label(index, gate=None):
    intermediate = u32(gate+index*4) if gate is not None else index
    offset = u32(0x81088 + intermediate*4)
    pointer = 0x6C6F4 + offset
    value = bytearray()
    for n in range(256):
        byte = at(pointer+n,1)
        if byte == b'\0':
            break
        value += byte
    else:
        raise AssertionError('unterminated selector string')
    assert value and value.endswith(b'\0') is False
    return {'selector':index,'intermediate':intermediate,'byte_offset':hex(offset),
            'pointer':hex(pointer),'literal_utf8':value.decode('utf-8')}
owner = label(selector_class,0x83F9C)
name = label(selector_name)
type_ = label(selector_type,0x84A04)
class_desc = 'L'+owner['literal_utf8']+';'
field_name = name['literal_utf8']
field_type = type_['literal_utf8']
# Read ALL raw DEX field ID candidates, never assume the pooled value 0x19b is
# equivalent to DEX field_id. Then check owning class_data encoded declaration.
count,records = struct.unpack_from('<II',dex.raw,0x50)
assert 0 < count < 65536 and records + count*8 <= len(dex.raw)
candidates = []
for field_id in range(count):
    class_idx,type_idx,name_idx = struct.unpack_from('<HHI',dex.raw,records+field_id*8)
    if (dex.types[class_idx],dex.string(name_idx),dex.types[type_idx]) == (class_desc,field_name,field_type):
        candidates.append(field_id)
assert len(candidates) == 1, candidates
field_id = candidates[0]
owner_defs = [index for index in range(dex.class_count)
              if dex.types[struct.unpack_from('<I',dex.raw,dex.class_offset+index*32)[0]] == class_desc]
assert len(owner_defs) == 1
def_idx = owner_defs[0]
class_data = struct.unpack_from('<I',dex.raw,dex.class_offset + def_idx*32 + 24)[0]
assert 16 < class_data < len(dex.raw)
pos = class_data
counts = []
for _ in range(4):
    n,pos = uleb(dex.raw,pos)
    assert n <= count
    counts.append(n)
declarations = []
for group,count_ in enumerate(counts[:2]):
    index = 0
    for _ in range(count_):
        delta,pos = uleb(dex.raw,pos)
        flags,pos = uleb(dex.raw,pos)
        index += delta
        if index == field_id:
            declarations.append({'encoded_group':('static','instance')[group],
                                 'access_flags':hex(flags),'dex_def_index':def_idx})
assert len(declarations) == 1,declarations

# Exact native descriptor and JNI-table load for the NEXT target handler.
rels = { x.entry.r_offset:x.entry.r_addend
         for x in elf.get_section_by_name('.rela.dyn').iter_relocations()
         if x.entry.r_info_type == 1027 }
assert rels[0x152EF8 + 0x28*8] == 0x129A68
assert rels[0x153710] == 0x12F784
for address,expected in [
    (0x129A68,'ubfx x8, x23, #0xc, #0x14'), (0x129A6C,'ldr x24, [x28, w8, uxtw #3]'),
    (0x129A78,'ldrh w1, [x27, #2]'), (0x129A80,'mov w2, wzr'),
    (0x129AA0,'ldr x8, [x8, #0x18]'), (0x12F784,'ldr x8, [x0]'),
    (0x12F788,'ldr x3, [x8, #0x300]'), (0x12F78C,'br x3')]:
    assert asm(address) == expected,(hex(address),asm(address),expected)
# Read the official C declaration to verify the jobject-field ABI table order.
url = ('https://raw.githubusercontent.com/openjdk/jdk/'
       '2c90cf519f15c4e118f7f76c27f95e04032eaf49/src/java.base/share/native/include/jni.h')
cache = Path(os.environ['TMPDIR'])/'aimking-openjdk-jni-2c90cf519f15c4e118f7f76c27f95e04032eaf49.h'
try:
    header = cache.read_bytes() if cache.is_file() else urllib.request.urlopen(url,timeout=30).read()
    assert 50000 < len(header) < 500000
    assert sha256(header).hexdigest() == '42330664d1cccf2e4aa7b46e38674a1598f57a9822923aabdeb45649cb25842b'
    cache.write_bytes(header)
except OSError as error:
    raise RuntimeError('JNI ABI header unavailable; cannot rely on remembered slot') from error
names = re.findall(rb'\(JNICALL\s*\*([A-Za-z_][A-Za-z0-9_]*)\)\s*\(',header)
jni_indexes = {n.decode('ascii'):8*(index+4) for index,n in enumerate(names)}
assert jni_indexes['GetFieldID'] == 0x2F0
assert jni_indexes['GetObjectField'] == 0x2F8
assert jni_indexes['GetBooleanField'] == 0x300
assert jni_indexes['GetByteField'] == 0x308
assert field_type == 'Z'
assert name['literal_utf8']
result = {'status':'PASS','analysis_scope':'One explicit native metadata entry and one original next JNI helper only; no live field read',
          'original_apk_sha256':APK_HASH,'original_library_sha256':sha256(raw).hexdigest(),
          'next_payload':'0x0028','native_pool_operand':operand,'native_metadata_entry':hex(metadata),
          'native_metadata_bytes':at(metadata,12).hex(),
          'owner':owner,'field_name':name,'field_type':type_,
          'raw_root_DEX_field_id':field_id,'root_DEX_declaration':declarations[0],
          'handler_rva':'0x129a68','source_register':0,'destination_register':0,
          'helper_descriptor':'0x153710','helper_original_function':'0x12f784',
          'JNI_function':'GetBooleanField','JNI_offset':hex(jni_indexes['GetBooleanField']),
          'JNI_header_url':url,'JNI_header_sha256':sha256(header).hexdigest(),
          'previous_object_field_is_runtime_UNKNOWN':True,'next_native_operand_executed':False,
          'actual_field_value_read_or_stored':False,'actual_live_Java_or_Android_run':False,
          'full_original_Java_Dalvik_bodies':'0/1412'}
(HERE/'next-field-evidence.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('NEXT_FIELD_METADATA_AND_NATIVE_HELPER_PASS')
print('POOL',hex(operand),'ENTRY',hex(metadata),'DEX_FIELD_ID',field_id)
print('OWNER',class_desc,'NAME',field_name,'TYPE',field_type,'FLAGS',declarations[0])
print('NATIVE_GETTER GetBooleanField +0x300, NOT GetByteField +0x308; no actual getter or field value observed')
