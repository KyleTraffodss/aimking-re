#!/usr/bin/env python3
"""Byte semantics and control-flow proof for the 26-register first operation."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

HERE=Path(__file__).resolve().parent
subprocess.run([sys.executable,'-X','utf8',str(HERE/'verify_nested_lookup.py')],check=True)
for args,name in [(['--target-frame'],'target-native-prefix.json'),(['--target-frame','--model-local-refs'],'target-local-prefix.json')]:
 subprocess.run([sys.executable,'-X','utf8',str(HERE/'probe_nested.py')]+args,check=True)
with zipfile.ZipFile('C:/Users/acera/Downloads/king-mc-3.6.8.apk') as archive:
 raw=archive.read('lib/arm64-v8a/libcrashlytics-tranpoline.so')
assert sha256(raw).hexdigest()=='155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0'
elf=ELFFile(BytesIO(raw))
loads=[p for p in elf.iter_segments() if p.header.p_type=='PT_LOAD']
def at(rva,size):
 for segment in loads:
  if segment.header.p_vaddr<=rva and rva+size<=segment.header.p_vaddr+segment.header.p_filesz:
   offset=segment.header.p_offset+rva-segment.header.p_vaddr
   return raw[offset:offset+size]
 raise AssertionError(('not file-backed',hex(rva),size))

def asm(rva):
 ins=next(Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN).disasm(at(rva,4),rva))
 return f'{ins.mnemonic} {ins.op_str}'.strip()

for datafile,records in [('target-native-prefix.json',50),('target-local-prefix.json',59)]:
 data=json.loads((HERE/datafile).read_text(encoding='utf-8'))
 assert data['original_instruction_records']==records
 for index,item in enumerate(data['original_target_trace']):
  address=int(item['rva'],16)
  assert at(address,4).hex()==item['bytes_hex'],(datafile,index,address)
  assert asm(address)==item['assembly'],(datafile,index,address)
 assert len(data['final_state']['register_values'])==26
 assert len(data['final_state']['reference_flags'])==26
 assert data['bound_original_definition_plus_model_only_inputs']['argument_register_start']==20
 assert data['bound_original_definition_plus_model_only_inputs']['opaque_argument_count']==6
 assert data['bound_original_definition_plus_model_only_inputs']['native_frame_factory_executed'] is False
 assert data['final_state']['flags']=='0x3060d0' # 26 eight-byte slots in the modeled frame
 assert data['final_state']['reference_flags'][20:]==[1]*6
 assert data['original_Dalvik_bodies_recovered']=='0/1412'
 assert data['complete_method_or_native_java_body_recovered'] is False
 assert data['android_object_lifecycles_verified'] is False
# Native dispatch and source-index semantics, not a generic public opcode mapping.
stream=at(0xAD0E6,942)
assert sha256(stream).hexdigest()=='4cd9032a2c7d9c18edaa747f1f67e3c0229231e6c825e8201c4b19743483c393'
assert struct.unpack_from('<HH',stream,0)==(0x0c87,0x0014)
assert (0x0c87>>8)==12
assert struct.unpack_from('<H',stream,2)[0]==20
relocs={r.entry.r_offset:r.entry.r_addend for r in elf.get_section_by_name('.rela.dyn').iter_relocations() if r.entry.r_info_type==1027}
assert relocs[0x152EF8+(0x0c87&255)*8]==0x128534
for address, expected in [(0x128534,'ldrh w8, [x27, #2]'),
                          (0x128540,'lsr x21, x23, #8'),
                          (0x128544,'ldr x1, [x28, x8, lsl #3]'),
                          (0x128548,'ldr x9, [x9, #0x2e0]'),
                          (0x128550,'ldrb w8, [x20, x21]'),
                          (0x128558,'cbz w8, #0x12856c'),
                          (0x128570,'str x24, [x28, x21, lsl #3]'),
                          (0x128574,'strb w8, [x20, x21]'),
                          (0x129330,'ldrh w23, [x27, #4]!')]:
 assert asm(address)==expected,(hex(address),asm(address),expected)
strict=json.loads((HERE/'target-native-prefix.json').read_text())
assert strict['final_state']['pc']=='0x12fbb8'
assert strict['final_state']['payload']==0x0c87
assert strict['final_state']['code_pointer']=='0xad0e6'
assert strict['final_state']['register_values'][12]=='0x0'
assert strict['final_state']['reference_flags'][12]==0
assert strict['final_state']['register_values'][20:]==[hex(x) for x in range(0x306100,0x306700,0x100)]
assert strict['model_only_events']==[]
term=strict['terminal_before_unexecuted_callback_or_return']
assert len(term)==1 and term[0]['callback_before_execution']['name']=='NewLocalRef'
assert term[0]['callback_before_execution']['incoming_jni_argument_at_call']=='0x306100'
assert term[0]['callback_before_execution']['called'] is False
model=json.loads((HERE/'target-local-prefix.json').read_text())
assert len(model['model_only_events'])==1
one=model['model_only_events'][0]
assert one['kind']=='model_only_NewLocalRef'
assert one['incoming_opaque_jni_value']==one['returned_opaque_alias']=='0x306100'
assert one['actual_android_jni_executed'] is False
end=model['terminal_before_unexecuted_callback_or_return']
assert len(end)==1
end=end[0]
assert end['boundary']=='before_next_stream_payload_fetch'
assert end['first_payload']=='0x0c87'
assert end['source_register']==20 and end['destination_register']==12
assert end['second_code_unit']==20
assert end['destination_from_model_new_local_ref']=='0x306100'
assert end['destination_reference_flag']==1
assert end['next_stream_rva']=='0xad0ea' and end['next_payload']=='0xc0a0'
assert end['next_payload_executed'] is False
assert end['actual_android_jni_executed'] is False
assert model['final_state']['pc']=='0x129330'
assert model['final_state']['register_values'][12]==model['final_state']['register_values'][20]=='0x306100'
assert model['final_state']['reference_flags'][12]==1
assert model['final_state']['register_values'][20:]==strict['final_state']['register_values'][20:]
assert model['original_target_trace'][-1]['rva']=='0x12932c'
assert asm(0x129330)=='ldrh w23, [x27, #4]!'
result={'status':'PASS',
        'strict_original_instruction_records':50,
        'model_localref_original_instruction_records':59,
        'all_records_byte_and_assembly_checked':True,
        'first_native_reference_operation':{'code_units':['0x0c87','0x0014'],
          'source_index':20,'destination_index':12,
          'original_handler':'0x128534',
          'destination':'opaque NewLocalRef alias of source under opt-in model',
          'reference_flag_after_store':1,'consumed_two_code_units':True},
        'next_payload':'0xc0a0','next_payload_executed':False,
        'factory_called':False,'real_JNI_or_Android_executed':False,
        'uninitialized_state':'zero only as explicit hypothetical input, not observed Android memory',
        'old_models_74_198_226':'revalidated through verify_nested_lookup.py',
        'full_bodies_recovered':'0/1412'}
(HERE/'target-prefix-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('TARGET_FIRST_REFERENCE_OPERATION_PASS: 50 strict and 59 conditional original records')
print('r20 -> r12 local reference-copy verified under one opaque alias model; next payload 0xc0a0 not executed')
print('No factory/JNI/Android invocation, no full method reconstruction')
