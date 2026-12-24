#!/usr/bin/env python3
"""Verify target field lookup and match its metadata to the raw root DEX."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
sys.path.insert(0,str(BASE/'research'/'ordinary-jni'))
from validate import DexBytes,uleb
APK=Path('C:/Users/acera/Downloads/king-mc-3.6.8.apk')
subprocess.run([sys.executable,'-X','utf8',str(HERE/'verify_target_prefix.py')],check=True)
subprocess.run([sys.executable,'-X','utf8',str(HERE/'probe_nested.py'),'--target-findclass-boundary'],check=True)
subprocess.run([sys.executable,'-X','utf8',str(HERE/'probe_nested.py'),'--target-id-boundary'],check=True)
with zipfile.ZipFile(APK) as z:
 raw=z.read('lib/arm64-v8a/libcrashlytics-tranpoline.so')
 dex=DexBytes(z.read('classes.dex'))
assert sha256(raw).hexdigest()=='155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0'
assert sha256(APK.read_bytes()).hexdigest()=='e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd'
elf=ELFFile(BytesIO(raw))
loads=[p for p in elf.iter_segments() if p.header.p_type=='PT_LOAD']
def at(rva,size):
 for segment in loads:
  if segment.header.p_vaddr<=rva and rva+size<=segment.header.p_vaddr+segment.header.p_filesz:
   off=segment.header.p_offset+rva-segment.header.p_vaddr
   return raw[off:off+size]
 raise AssertionError((hex(rva),size))
def asm(rva):
 ins=next(Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN).disasm(at(rva,4),rva))
 return f'{ins.mnemonic} {ins.op_str}'.strip()

first=json.loads((HERE/'target-findclass.json').read_text())
full=json.loads((HERE/'target-field-metadata.json').read_text())
for data,count in [(first,106),(full,135)]:
 assert data['original_instruction_records']==count
 for i,item in enumerate(data['original_target_trace']):
  address=int(item['rva'],16)
  assert at(address,4).hex()==item['bytes_hex'],(i,address)
  assert asm(address)==item['assembly'],(i,address)
 assert data['bound_original_definition_plus_model_only_inputs']['argument_register_start']==20
 assert len(data['final_state']['register_values'])==26
 assert len(data['final_state']['reference_flags'])==26
 assert data['final_state']['register_values'][12]==data['final_state']['register_values'][20]=='0x306100'
 assert data['final_state']['reference_flags'][12]==1
 assert not data['complete_method_or_native_java_body_recovered']
 assert data['original_Dalvik_bodies_recovered']=='0/1412'
first_end=first['terminal_before_unexecuted_callback_or_return'][0]
assert first_end['boundary']=='before_unexecuted_FindClass'
assert first_end['source_rva']=='0x127c84' and first_end['called'] is False
assert first_end['class_lookup_name_from_native_argument']=='com/core/loadering/guest/IliL1'
assert first_end['name_pointer']=='0x747f6'
assert at(0x747F6,31)==b'com/core/loadering/guest/IliL1\0'
assert len(first['model_only_events'])==1
assert first['model_only_events'][0]['kind']=='model_only_NewLocalRef'
assert len(full['model_only_events'])==2
assert full['model_only_events'][0]['kind']=='model_only_NewLocalRef'
assert full['model_only_events'][1]['kind']=='model_only_FindClass'
assert full['model_only_events'][1]['returned_opaque_class_sentinel']=='0x365000'
assert full['model_only_events'][1]['actual_android_jni_executed'] is False
end=full['terminal_before_unexecuted_callback_or_return'][0]
assert end['boundary']=='before_unexecuted_field_lookup'
assert end['lookup']=='GetFieldID' and end['jni_table_offset']=='0x2f0'
assert end['called'] is False and end['actual_field_id_returned'] is False
FIELD_OWNER=full['model_only_events'][1]['actual_original_metadata_owner']
FIELD_NAME=end['field_name_from_native_argument']
FIELD_TYPE=end['field_signature_from_native_argument']
CLASS='L'+FIELD_OWNER+';'
assert CLASS=='Lcom/core/loadering/guest/IliL1;'
assert FIELD_NAME=='liI1lll11'
assert FIELD_TYPE=='Lcom/core/loadering/guest/Oo0OOo$IIi1i;'
assert end['owner_class_sentinel']=='0x365000'
# Verify the real dispatch and receiver/operand positions, without treating
# the second code unit as a proved DEX field_id.
dispatches={x.entry.r_offset:x.entry.r_addend for x in elf.get_section_by_name('.rela.dyn').iter_relocations() if x.entry.r_info_type==1027}
assert dispatches[0x152EF8+0xA0*8]==0x129A14
assert struct.unpack_from('<H',at(0xAD0E6,942),4)[0]==0xC0A0
assert struct.unpack_from('<H',at(0xAD0E6,942),6)[0]==0x0105
assert dispatches[0x1537B8]==0x12F880
assert asm(0x12F754)=='adrp x0, #0x153000'
assert asm(0x12F758)=='add x0, x0, #0x6f8'
assert asm(0x12F880)=='ldr x8, [x0]'
assert asm(0x12F884)=='ldr x3, [x8, #0x2f8]'
assert asm(0x12F888)=='br x3'
assert asm(0x129A14)=='ubfx x8, x23, #0xc, #0x14'
assert asm(0x129A18)=='ldr x24, [x28, w8, uxtw #3]'
assert (0xC0A0>>12)==12
assert asm(0x129A1C)=='cbz x24, #0x12c7d4'
assert asm(0x129A24)=='ldrh w1, [x27, #2]'
assert asm(0x129A50)=='ubfx x21, x23, #8, #4'
assert ((0xC0A0>>8)&0xf)==0
# Verify selected GetFieldID, including the instance/static branch instruction.
for addr,text in [(0x127C54,'ldr x9, [x0]'),(0x127C64,'ldr x9, [x9, #0x30]'),
                  (0x127CE4,'tbz w21, #0, #0x127d18'),
                  (0x127D18,'ldr x8, [x8, #0x2f0]'),
                  (0x127D24,'mov x2, x23'),(0x127D28,'blr x8')]:
 assert asm(addr)==text,(hex(addr),asm(addr),text)
addresses={ins['rva'] for ins in full['original_target_trace']}
assert '0x127ce8' not in addresses and '0x127d18' in addresses
assert '0x127d2c' not in addresses
# Independently read DEX field_id table and class_data encoded_fields.
field_count,field_records=struct.unpack_from('<II',dex.raw,0x50)
assert 0<field_count<65536 and field_records+field_count*8<=len(dex.raw)
matching_by_id=[]
for index in range(field_count):
 owner_index,type_index,name_index=struct.unpack_from('<HHI',dex.raw,field_records+index*8)
 if (dex.types[owner_index],dex.string(name_index),dex.types[type_index])==(CLASS,FIELD_NAME,FIELD_TYPE):
  matching_by_id.append({'field_id':index,'owner':CLASS,'name':FIELD_NAME,'type':FIELD_TYPE})
assert len(matching_by_id)==1,matching_by_id
field_id=matching_by_id[0]['field_id']
declarations=[]
for class_index in range(dex.class_count):
 cls_idx,access,super_idx,interfaces,source_item,annotations,class_data,static_values=struct.unpack_from('<IIIIIIII',dex.raw,dex.class_offset+class_index*32)
 if dex.types[cls_idx]!=CLASS:
  continue
 assert class_data>16 and class_data<len(dex.raw)
 counts=[]
 pos=class_data
 for _ in range(4):
  n,pos=uleb(dex.raw,pos)
  assert n<=field_count
  counts.append(n)
 for group_index,count in enumerate(counts[:2]):
  index=0
  for _ in range(count):
   delta,pos=uleb(dex.raw,pos)
   flags,pos=uleb(dex.raw,pos)
   index+=delta
   if index==field_id:
    declarations.append({'field_id':index,'encoded_group':('static','instance')[group_index],
                       'access_flags':hex(flags),'dex_def_index':class_index})
assert len(declarations)==1,declarations
assert declarations[0]['encoded_group']=='instance'
# Public JNI function-table reference parsed directly from OpenJDK jni.h.
jni_reference='https://raw.githubusercontent.com/openjdk/jdk/2c90cf519f15c4e118f7f76c27f95e04032eaf49/src/java.base/share/native/include/jni.h'
result={'status':'PASS','original_apk_sha256':sha256(APK.read_bytes()).hexdigest(),
 'class_boundary_original_instruction_records':106,'field_lookup_original_instruction_records':135,
 'shared_prefix_warning':'These are separate conditional paths; records are not unique instruction totals.',
 'owner':FIELD_OWNER,'field_name':FIELD_NAME,'field_type':FIELD_TYPE,
 'field_id_from_root_dex_table':field_id,'native_resolver_operand':'0x0105',
 'root_dex_definition':declarations[0],
 'lookup':'GetFieldID +0x2f0','lookup_called':False,
 'real_Android_FindClass_or_GetFieldID_executed':False,
 'opaque_inputs':['one NewLocalRef identity alias','one FindClass sentinel only after exact owner match'],
 'field_value_retrieved':False,'field_id_fabricated':False,
 'object_field_get_structure':{'native_handler':'0x129a14','source_register':12,'destination_register':0,
   'lookup_helper_target':'0x12f880','JNI_GetObjectField_offset':'0x2f8',
   'cache_and_field_id_required':True,'actual_value_read':False},
 'JNI_ABI_reference':jni_reference,
 'expected_object_type_signature_not_a_live_class_observation':True,
 'original_full_Java_Dalvik_bodies':'0/1412'}
(HERE/'target-field-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('TARGET_FIELD_LOOKUP_AND_ROOT_DEX_PROOF_PASS')
print('OWNER',FIELD_OWNER,'FIELD',FIELD_NAME,'TYPE',FIELD_TYPE)
print('ROOT_DEX_FIELD_ID',field_id,'FLAGS',declarations[0]['access_flags'],'GROUP',declarations[0]['encoded_group'])
print('PENDING GetFieldID ONLY; no field id, read value, Android object or full Java body recovered')
