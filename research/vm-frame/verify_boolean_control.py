#!/usr/bin/env python3
"""Prove static literal 2 executes, then distinguish both native CBZ continuations."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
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
run(HERE/'verify_boolean_outcomes.py')
for choice in (0,1):
    run(HERE/'probe_nested.py','--target-boolean-result',choice,'--follow-boolean-control')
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
relocs = {x.entry.r_offset:x.entry.r_addend for x in elf.get_section_by_name('.rela.dyn').iter_relocations()
          if x.entry.r_info_type==1027}
assert relocs[0x152EF8+0x6C*8] == 0x1290E0
for address, expected in [(0x1290E0,'ubfx x8, x23, #8, #0x18'),
                          (0x1290E4,'ldr x8, [x28, w8, uxtw #3]'),
                          (0x1290E8,'cbz w8, #0x128fc8'),
                          (0x1290EC,'ldrh w23, [x27, #4]!'),
                          (0x1286D4,'ubfx x21, x23, #8, #4'),
                          (0x1286F0,'sbfx w8, w23, #0xc, #4'),
                          (0x128470,'str x8, [x28, x21, lsl #3]'),
                          (0x128474,'strb wzr, [x20, x21]'),
                          (0x128478,'ldrh w23, [x27, #2]!')]:
    assert asm(address) == expected,(hex(address),asm(address),expected)
choices = []
for value in (0,1):
    data = json.loads((HERE/f'target-follow-boolean-{value}.json').read_text(encoding='utf-8'))
    trace = data['original_target_trace']
    assert data['original_instruction_records'] == len(trace) == 312
    for i,record in enumerate(trace):
        address = int(record['rva'],16)
        assert at(address,4).hex() == record['bytes_hex'],(value,i,hex(address))
        assert asm(address) == record['assembly'],(value,i,hex(address))
    state = data['final_state']
    assert state['register_values'][0] == hex(value)
    assert state['register_values'][1] == '0x2'
    assert state['reference_flags'][:2] == [0,0]
    assert state['reference_flags'][12] == 1
    assert state['code_pointer'] == '0xad0f4'
    assert state['payload'] == 0x6C
    events = data['model_only_events']
    assert len(events) == 12
    assert all(event['actual_android_jni_executed'] is False for event in events)
    assert events[-2]['kind'] == 'model_only_GetBooleanField'
    assert events[-2]['chosen_hypothetical_return'] == value
    assert events[-1]['kind'] == 'model_only_DeleteLocalRef'
    assert events[-1]['deleted_opaque_token'] == '0x375000'
    end = data['terminal_before_unexecuted_callback_or_return']
    assert len(end) == 1
    end = end[0]
    expected_address = 0x128FC8 if value == 0 else 0x1290EC
    assert end['boundary'] == 'native_control_split_from_explicit_boolean_model'
    assert end['chosen_hypo_model_input'] == value
    assert end['literal_value_stored_in_original_native_r1'] == 2
    assert end['r0_after_original_boolean_model_store'] == value
    assert end['conditional_handler_rva'] == '0x1290e0'
    assert end['conditional_cbz_rva'] == '0x1290e8'
    assert end['actual_stop_before_rva'] == hex(expected_address)
    assert end['code_pointer'] == '0xad0f4'
    assert end['original_unit_value'] == '0x6c'
    assert end['subsequent_code_or_payload_not_executed'] is True
    assert state['pc'] == hex(expected_address)
    assert '0x1286d4' in [x['rva'] for x in trace]
    assert '0x1286f0' in [x['rva'] for x in trace]
    assert '0x128470' in [x['rva'] for x in trace]
    assert trace[-1]['rva'] == '0x1290e8'
    assert trace[-1]['assembly'] == 'cbz w8, #0x128fc8'
    assert all(int(x['rva'],16) != expected_address for x in trace)
    if value == 0:
        assert all(int(x['rva'],16) != 0x1290EC for x in trace)
    else:
        assert all(int(x['rva'],16) != 0x128FC8 for x in trace)
    assert data['complete_method_or_native_java_body_recovered'] is False
    assert data['original_Dalvik_bodies_recovered'] == '0/1412'
    choices.append({'chosen_model_value':value,'original_instruction_records':312,
                    'r0_from_model_projection':value,'r1_stored_by_original_const_handler':2,
                    'native_cbz_selected_stop_before_rva':hex(expected_address),
                    'actual_Android_or_runtime_field_observed':False})
result = {'status':'PASS','original_apk_sha256':sha256(APK.read_bytes()).hexdigest(),
          'original_elf_sha256':sha256(raw).hexdigest(),'actual_executed_VM_operation':'const/4 v1,#2',
          'control_cases':choices,
          'native_operation_handler':'0x1286d4','literal_native_store':'0x128470',
          'literal_flag_clear':'0x128474','one_unit_advance':'0x128478',
          'conditional_unit':'0x006c','conditional_original_handler':'0x1290e0',
          'conditional_actual_instruction':'cbz w8,0x128fc8',
          'zero_target_not_executed':'0x128fc8','immediate_nonzero_continuation_not_executed':'0x1290ec',
          'overlap_warning':'Both shares almost all tracing inputs;312 records are separate conditional paths, not unique coverage or bodies',
          'actual_GetBooleanField_or_object_value_from_Android':False,
          'actual_class_field_value_or_lifetime':'UNKNOWN',
          'full_original_Java_Dalvik_bodies':'0/1412'}
(HERE/'boolean-control-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('BOOLEAN_TYPE_CONTROL_SPLIT_PROOF_PASS',[(x['chosen_model_value'],x['native_cbz_selected_stop_before_rva'])for x in choices])
print('Original const/4 v1,#2 executed only in these two explicitly conditional model runs.')
print('No application boolean value or following branch was observed; all original byte checks passed.')
