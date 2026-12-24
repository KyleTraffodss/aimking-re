#!/usr/bin/env python3
"""Check both explicitly hypothetical boolean returns through original native code."""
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
    result = subprocess.run([sys.executable,'-X','utf8',*(str(x) for x in args)],
                            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    if result.returncode:
        print(result.stdout)
        raise AssertionError((args,result.returncode))
run(HERE/'verify_target_primitive.py')
for model in (0,1):
    run(HERE/'probe_nested.py','--target-boolean-result',model)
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
rels = {x.entry.r_offset:x.entry.r_addend for x in elf.get_section_by_name('.rela.dyn').iter_relocations()
        if x.entry.r_info_type == 1027}
assert rels[0x152EF8+0x07*8] == 0x1286D4
assert rels[0x1537F0] == 0x12F8D4
# Concrete native cleanup, result store, flag clear and following-unit dispatch.
for address, expected in [(0x129AC8,'and x8, x24, #0xff'),
                          (0x129ACC,'str x8, [x28, x21, lsl #3]'),
                          (0x129AD0,'strb wzr, [x20, x21]'),
                          (0x129AD4,'b #0x128bd8'),
                          (0x12F8D8,'ldr x2, [x8, #0xb8]'),
                          (0x12F8DC,'br x2'),
                          (0x1286D4,'ubfx x21, x23, #8, #4'),
                          (0x1286F0,'sbfx w8, w23, #0xc, #4'),
                          (0x128470,'str x8, [x28, x21, lsl #3]'),
                          (0x128474,'strb wzr, [x20, x21]'),
                          (0x128478,'ldrh w23, [x27, #2]!')]:
    assert asm(address) == expected,(hex(address),asm(address),expected)
# This is an independent static decoder of the next payload, not a claim that
# Boolean 0/1 was observed or that following branch took a particular value.
next_payload = struct.unpack('<H',at(0xAD0F2,2))[0]
assert next_payload == 0x2107
literal = (next_payload>>12)&0xF
if literal & 8:
    literal -= 16
assert ((next_payload>>8)&0xF,literal) == (1,2)
kind_order = ['model_only_NewLocalRef','model_only_FindClass','model_only_GetFieldID',
              'model_only_DeleteLocalRef','native_field_cache_store_path_observed',
              'model_only_GetObjectField','model_only_FindClass','model_only_GetFieldID',
              'model_only_DeleteLocalRef','native_field_cache_store_path_observed',
              'model_only_GetBooleanField','model_only_DeleteLocalRef']
cases = []
for choice in (0,1):
    data = json.loads((HERE/f'target-boolean-{choice}.json').read_text(encoding='utf-8'))
    trace = data['original_target_trace']
    assert data['original_instruction_records'] == len(trace) == 290
    for index,record in enumerate(trace):
        address = int(record['rva'],16)
        assert at(address,4).hex() == record['bytes_hex'],(choice,index,hex(address))
        assert asm(address) == record['assembly'],(choice,index,hex(address))
    assert data['complete_method_or_native_java_body_recovered'] is False
    assert data['original_Dalvik_bodies_recovered'] == '0/1412'
    assert data['final_state']['register_values'][0] == hex(choice)
    assert data['final_state']['register_values'][1] == '0x0'
    assert data['final_state']['reference_flags'][0] == 0
    assert data['final_state']['reference_flags'][1] == 0
    assert data['final_state']['register_values'][12] == '0x306100'
    addresses = [int(item['rva'],16) for item in trace]
    assert 0x12F78C in addresses # real wrapper branch executed, calling explicit model stub
    assert 0x129AD4 not in addresses # no following unit has been dispatched yet
    assert 0x128BE0 not in addresses
    assert 0x1286D4 not in addresses
    events = data['model_only_events']
    assert [x['kind'] for x in events] == kind_order
    assert all(x['actual_android_jni_executed'] is False for x in events)
    boolean, cleanup = events[-2:]
    assert boolean['kind'] == 'model_only_GetBooleanField'
    assert boolean['chosen_hypothetical_return'] == choice
    assert boolean['conditioned_field_id_token'] == '0x372200'
    assert boolean['conditioned_object_value_opaque_NOT_real'] == '0x375000'
    assert cleanup['kind'] == 'model_only_DeleteLocalRef'
    assert cleanup['deleted_opaque_token'] == '0x375000'
    assert cleanup['deleted_input_role'] == 'hypothetical_first_object_result'
    assert cleanup['delete_lifecycle_semantics'] == 'not modeled; no native memory freed'
    end = data['terminal_before_unexecuted_callback_or_return']
    assert len(end) == 1
    end = end[0]
    assert end['boundary'] == 'before_next_stream_fetch_after_synthetic_boolean_store'
    assert end['chosen_model_input_value'] == choice
    assert end['value_stored_by_original_native_code'] == choice
    assert end['stored_destination_register'] == end['destination_reference_flag'] == 0
    assert end['native_store_rva'] == '0x129acc'
    assert end['native_clear_flag_rva'] == '0x129ad0'
    assert end['current_branch_not_executed'] == '0x129ad4'
    assert end['code_pointer_before_fetch'] == '0xad0ee'
    assert end['next_payload_not_executed'] == '0x2107'
    assert end['actual_android_jni_executed'] is False
    cases.append({'case_number':choice,'chosen_hypo_model_input':choice,
                  'original_native_records':290,'r0_after_original_store':choice,
                  'reference_flag_after_original_store':0,'actual_Android_or_game_value_observed':False})
result = {'status':'PASS','original_apk_sha256':sha256(APK.read_bytes()).hexdigest(),
          'original_library_sha256':sha256(raw).hexdigest(),'boolean_input_cases':cases,
          'shared_prefix_warning':'0 and1 separate explicitly chosen hypothetical runs; do not sum overlapping coverage',
          'cleanup_actual_native_helper':'0x12f8d4','cleanup_actual_JNI':'DeleteLocalRef +0xb8',
          'actual_native_value_mask':'and x8,x24,#0xff', 'actual_store':'0x129acc',
          'actual_reference_flag_clear':'0x129ad0','next_dispatch_not_executed':'0x129ad4',
          'real_getObjectField_observed':False,'real_GetBooleanField_observed':False,
          'actual_object_class_or_object_lifecycle':'UNKNOWN',
          'live_Android_object_or_field_identity':'UNKNOWN',
          'static_next_unit_decoding':{'payload':'0x2107','semantic':'const/4 v1,#2',
              'handler':hex(rels[0x152EF8+7*8]),'decoder_bit_lsb':12,'decoder_width':4,
              'destination_shift':8,'destination_width':4,'executed_on_this_probe':False},
          'full_original_Dalvik_Java_bodies':'0/1412'}
(HERE/'boolean-outcome-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('TWO_HYPOTHETICAL_BOOLEAN_STORE_PATHS_PASS',290,290,'different input r0 values, same conditional native structure')
print('No actual Boolean value/object/Android/JNI call was observed. Next const/4 v1,#2 is static-only.')
print('All previous pre-Boolean and native field prefix validations rerun successfully.')
