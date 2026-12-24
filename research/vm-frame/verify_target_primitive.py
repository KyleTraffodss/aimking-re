#!/usr/bin/env python3
"""Independent checks for pending GetBooleanField; never model a boolean value."""
from io import BytesIO
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
APK = Path('C:/Users/acera/Downloads/king-mc-3.6.8.apk')
def run(*args):
    proc = subprocess.run([sys.executable,'-X','utf8',*(str(x) for x in args)],
                          stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    if proc.returncode:
        print(proc.stdout)
        raise AssertionError((args,proc.returncode))
run(HERE/'verify_target_get_boundary.py')
run(HERE/'analyze_next_field.py')
run(HERE/'probe_nested.py','--target-primitive-boundary')
data = json.loads((HERE/'target-primitive-boundary.json').read_text(encoding='utf-8'))
previous = json.loads((HERE/'target-get-boundary-validation.json').read_text(encoding='utf-8'))
next_field = json.loads((HERE/'next-field-evidence.json').read_text(encoding='utf-8'))
with zipfile.ZipFile(APK) as z:
    raw = z.read('lib/arm64-v8a/libcrashlytics-tranpoline.so')
elf = ELFFile(BytesIO(raw))
segments = [p for p in elf.iter_segments() if p.header.p_type == 'PT_LOAD']
segments.sort(key=lambda p:p.header.p_offset)
def at(rva,size):
    for p in segments:
        if p.header.p_vaddr <= rva and rva+size <= p.header.p_vaddr+p.header.p_filesz:
            off = p.header.p_offset+rva-p.header.p_vaddr
            return raw[off:off+size]
    raise AssertionError((hex(rva),size))
def asm(rva):
    ins = next(Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN).disasm(at(rva,4),rva))
    return f'{ins.mnemonic} {ins.op_str}'.strip()

assert previous['original_instruction_records'] == 162
assert next_field['raw_root_DEX_field_id'] == 35580
assert next_field['JNI_function'] == 'GetBooleanField'
trace = data['original_target_trace']
assert data['original_instruction_records'] == len(trace) == 276
for i,record in enumerate(trace):
    address = int(record['rva'],16)
    assert at(address,4).hex() == record['bytes_hex'],(i,hex(address))
    assert asm(address) == record['assembly'],(i,hex(address))
assert data['final_state']['pc'] == '0x12f78c'
assert data['final_state']['code_pointer'] == '0xad0ee'
assert struct.unpack_from('<6H',at(0xAD0E6,12)) == (0xC87,0x14,0xC0A0,0x0105,0x0028,0x019B)
assert data['final_state']['payload'] == 0x0028
assert data['final_state']['register_values'][0] == '0x375000'
assert data['final_state']['register_values'][12] == '0x306100'
assert data['final_state']['reference_flags'][0] == data['final_state']['reference_flags'][12] == 1
assert data['final_state']['reference_flags'][20:26] == [1]*6
assert data['complete_method_or_native_java_body_recovered'] is False
assert data['original_Dalvik_bodies_recovered'] == '0/1412'
# Confirm the two measured resolver cache addresses are the actual sites dictated
# by the original add/madd-chain and nonzero GetFieldID path.
for address, expected in [
    (0x127C1C,'adrp x25, #0x16d000'),(0x127C20,'add x25, x25, #0x908'),
    (0x127C24,'add x20, x25, w1, uxtw #4'),(0x127C2C,'ldr x8, [x24, #8]!'),
    (0x127D44,'cbz x21, #0x127d50'),(0x127D48,'str x21, [x24]'),
    (0x129A44,'mov x0, x19'),(0x129A48,'mov x1, x24'),
    (0x12F888,'br x3'),(0x129AA8,'blr x8'),
    (0x12F784,'ldr x8, [x0]'),(0x12F788,'ldr x3, [x8, #0x300]'),
    (0x12F78C,'br x3')]:
    assert asm(address) == expected,(hex(address),asm(address),expected)
site_rvas = [0x16D908+index*16+8 for index in [0x0105,0x019B]]
assert site_rvas == [0x16E960,0x16F2C0]
# Events must have precisely this sequence, not a permissive blanket callback adapter.
events = data['model_only_events']
kinds = [e['kind'] for e in events]
assert kinds == ['model_only_NewLocalRef','model_only_FindClass','model_only_GetFieldID',
                 'model_only_DeleteLocalRef','native_field_cache_store_path_observed',
                 'model_only_GetObjectField','model_only_FindClass','model_only_GetFieldID',
                 'model_only_DeleteLocalRef','native_field_cache_store_path_observed'], kinds
assert all(e['actual_android_jni_executed'] is False for e in events)
alias,class1,id1,delete1,cache1,getobject,class2,id2,delete2,cache2 = events
assert alias['incoming_opaque_jni_value'] == alias['returned_opaque_alias'] == '0x306100'
assert class1['actual_original_metadata_owner'] == 'com/core/loadering/guest/IliL1'
assert class1['returned_opaque_class_sentinel'] == '0x365000'
assert id1['native_owner'] == class1['actual_original_metadata_owner']
assert id1['field_name'] == 'liI1lll11'
assert id1['field_signature'] == 'Lcom/core/loadering/guest/Oo0OOo$IIi1i;'
assert id1['returned_opaque_field_id_token'] == '0x372100'
assert delete1['deleted_opaque_class_sentinel'] == class1['returned_opaque_class_sentinel']
assert cache1['opaque_cached_field_id_token'] == id1['returned_opaque_field_id_token']
assert int(cache1['original_cache_slot_rva'],16) == site_rvas[0]
assert getobject['conditioned_receiver_opaque'] == '0x306100'
assert getobject['conditioned_field_token'] == '0x372100'
assert getobject['returned_opaque_NOT_observed_real_object'] == '0x375000'
assert getobject['expected_declared_field_type'] == id1['field_signature']
owner = next_field['owner']['literal_utf8']
assert class2['actual_original_metadata_owner'] == owner
assert class2['returned_opaque_class_sentinel'] == '0x366000'
assert id2['native_owner'] == owner
assert id2['field_name'] == next_field['field_name']['literal_utf8'] == 'IIi1i'
assert id2['field_signature'] == next_field['field_type']['literal_utf8'] == 'Z'
assert id2['returned_opaque_field_id_token'] == '0x372200'
assert delete2['deleted_opaque_class_sentinel'] == class2['returned_opaque_class_sentinel']
assert cache2['opaque_cached_field_id_token'] == id2['returned_opaque_field_id_token']
assert int(cache2['original_cache_slot_rva'],16) == site_rvas[1]
end = data['terminal_before_unexecuted_callback_or_return']
assert len(end) == 1
end = end[0]
assert end == {'boundary':'before_unexecuted_GetBooleanField','source_rva':'0x12f78c',
               'called':False,'native_call_site':'0x129aa8','helper_entry':'0x12f784',
               'jni_table_offset':'0x300','incoming_opaque_NOT_real_object':'0x375000',
               'opaque_field_id_token':'0x372200','boolean_value_returned_or_modeled':False,
               'actual_android_jni_executed':False}
addresses = [int(record['rva'],16) for record in trace]
assert 0x12F888 in addresses # The real branch instruction itself was executed before model dispatch.
assert 0x12F78C not in addresses # Boolean getter itself was never dispatched.
assert 0x129AAC not in addresses # No numeric cleanup/value store following Boolean getter.
result = {'status':'PASS','original_apk_sha256':sha256(APK.read_bytes()).hexdigest(),
          'original_library_sha256':sha256(raw).hexdigest(),'original_instruction_records':276,
          'shared_prefix_warning':'Conditional overlapping prefixes, not additive native coverage or recovered bodies',
          'prior_real_getter_boundary_records':162,
          'declared_field1_root_DEX_field_id':previous['field_declaration_DEX_index'],
          'declared_field2_root_DEX_field_id':next_field['raw_root_DEX_field_id'],
          'field2_metadata_entry':next_field['native_metadata_entry'],
          'native_cache_slots_from_original_code':[hex(x) for x in site_rvas],
          'conditional_not_runtime_inputs':['opaque NewLocalRef alias','two exact-owner class sentinels',
                                            'two exact field declaration ID tokens',
                                            'one hypothetical prior object-field result'],
          'hypothetical_object_field_value_model':'0x375000; NOT a discovered real object or verified type',
          'Boolean_function':'GetBooleanField +0x300',
          'Boolean_getter_called':False,'boolean_value_returned':False,'Boolean_value_stored':False,
          'real_Android_JNI_calls_executed':False,
          'actual_first_object_field_value':'UNKNOWN', 'actual_runtime_object_type_or_lifecycle':'UNKNOWN',
          'original_complete_Java_Dalvik_bodies':'0/1412'}
(HERE/'target-primitive-boundary-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('TARGET_BOOLEAN_GETTER_BOUNDARY_VALIDATION_PASS',len(trace),'original instructions')
print('Two field metadata/cache paths checked. Field-object input is hypothetical only; boolean is NEVER returned.')
print('Old 162 boundary plus all 74/198/226/50/59/106/135 and static metadata paths revalidated; no Android.')
