#!/usr/bin/env python3
"""Verify native zero-relative and nonzero-sequential VM branch destinations."""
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

HERE = Path(__file__).resolve().parent
APK = Path('C:/Users/acera/Downloads/king-mc-3.6.8.apk')
def run(*args):
    result = subprocess.run([sys.executable,'-X','utf8',*(str(x) for x in args)],
                            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    if result.returncode:
        print(result.stdout)
        raise AssertionError((args,result.returncode))
run(HERE/'verify_boolean_control.py')
for value in (0,1):
    run(HERE/'probe_nested.py','--target-boolean-result',value,
        '--follow-boolean-control','--follow-branch-offset')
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
rels = {x.entry.r_offset:x.entry.r_addend for x in elf.get_section_by_name('.rela.dyn').iter_relocations() if x.entry.r_info_type == 1027}
for rva, expected in [(0x128FC8,'ldrsh x8, [x27, #2]'),(0x128FCC,'add x27, x27, x8, lsl #1'),
                      (0x128FD0,'ldrh w23, [x27]'),(0x128FD4,'and x8, x23, #0xff'),
                      (0x128FD8,'ldr x8, [x24, x8, lsl #3]'),(0x128FDC,'br x8'),
                      (0x1290EC,'ldrh w23, [x27, #4]!'),(0x1290F8,'br x8')]:
    assert asm(rva) == expected,(hex(rva),asm(rva),expected)
assert rels[0x152EF8+0x07*8] == 0x1286D4
assert rels[0x152EF8+0xB1*8] == 0x1286FC
assert struct.unpack('<h',at(0xAD0F6,2))[0] == 0x0012
expected = {0: {'records':317,'route':'native_zero_relative_branch','pointer':'0xad118',
                'payload':'0x1007','stop':'0x128fdc','handler':'0x1286d4',
                'signed_operand':18,'sequential_advance':None},
            1: {'records':315,'route':'native_nonzero_sequential_advance','pointer':'0xad0f8',
                'payload':'0xb1','stop':'0x1290f8','handler':'0x1286fc',
                'signed_operand':None,'sequential_advance':2}}
cases = []
for choice,need in expected.items():
    data = json.loads((HERE/f'target-branch-{choice}.json').read_text(encoding='utf-8'))
    trace = data['original_target_trace']
    assert data['original_instruction_records'] == len(trace) == need['records']
    for index,record in enumerate(trace):
        address = int(record['rva'],16)
        assert at(address,4).hex() == record['bytes_hex'],(choice,index,hex(address))
        assert asm(address) == record['assembly'],(choice,index,hex(address))
    end = data['terminal_before_unexecuted_callback_or_return'][0]
    assert len(data['terminal_before_unexecuted_callback_or_return']) == 1
    assert end['boundary'] == 'native_conditional_destination_resolved'
    assert end['chosen_model_input'] == choice
    assert end['native_control_route'] == need['route']
    assert end['relative_operand_as_seen_at_plus2'] == '0x12'
    assert end['pointer_before'] == '0xad0f4'
    assert end['computed_stream_pointer_from_original_instructions'] == need['pointer']
    assert end['payload_loaded_from_new_position'] == need['payload']
    assert end['next_native_dispatch_not_executed'] == need['stop']
    assert end['next_handler_target_in_x8'] == need['handler']
    assert end['actual_android_jni_executed'] is False
    if choice == 0:
        assert end['operand_used_for_signed_relative_jump'] == 18
        assert end['sequential_advance_units_if_nonzero'] is None
        assert end['computed_stream_pointer_from_original_instructions'] == hex(0xAD0F4+0x0012*2)
        assert trace[-1]['rva'] == '0x128fd8'
        assert '0x128fdc' not in [x['rva'] for x in trace]
        assert struct.unpack('<H',at(int(need['pointer'],16),2))[0] == 0x1007
        # Only a statically decoded later operation; not entered during this trace.
        next_word = 0x1007
        assert ((next_word>>12)&0xF,(next_word>>8)&0xF,next_word&0xFF) == (1,0,7)
        pending = {'scope':'statically decoded, UNEXECUTED dispatch target',
                   'payload':'0x1007','candidate_operation':'const/4 v0,#1'}
    else:
        assert end['operand_used_for_signed_relative_jump'] is None
        assert end['sequential_advance_units_if_nonzero'] == 2
        assert end['computed_stream_pointer_from_original_instructions'] == hex(0xAD0F4+2*2)
        assert trace[-1]['rva'] == '0x1290f4'
        assert '0x1290f8' not in [x['rva'] for x in trace]
        assert struct.unpack('<H',at(int(need['pointer'],16),2))[0] == 0x00B1
        pending = {'scope':'raw continuation only, UNEXECUTED dispatch target',
                   'payload':'0xb1','handler':need['handler'],'semantic':'UNKNOWN'}
    for required in ('0x1286d4','0x128470','0x128474','0x128478','0x1290e0','0x1290e8'):
        assert required in [record['rva'] for record in trace],(choice,required)
    state = data['final_state']
    assert state['pc'] == need['stop']
    assert state['code_pointer'] == need['pointer']
    assert state['register_values'][0] == hex(choice)
    assert state['register_values'][1] == '0x2'
    assert state['reference_flags'][:2] == [0,0]
    events = data['model_only_events']
    assert len(events) == 12
    assert all(x['actual_android_jni_executed'] is False for x in events)
    assert events[-2]['chosen_hypothetical_return'] == choice
    assert events[-1]['deleted_input_role'] == 'hypothetical_first_object_result'
    assert data['complete_method_or_native_java_body_recovered'] is False
    assert data['original_Dalvik_bodies_recovered'] == '0/1412'
    cases.append({'chosen_model_value':choice,'original_records':need['records'],
                  'native_control_route':need['route'],'stream_destination':need['pointer'],
                  'pending_next_payload':need['payload'],
                  'not_executed_next_dispatch':need['stop'],
                  'verified_pending_operation':pending})
result = {'status':'PASS','original_apk_sha256':sha256(APK.read_bytes()).hexdigest(),
          'original_library_sha256':sha256(raw).hexdigest(),'conditional_destinations':cases,
          'zero_relative_rule':'old pointer plus signed16(codeunit_at_[old+2])*2',
          'nonzero_sequential_rule':'old pointer plus4bytes/twostandardcodeunits',
          'shared_branch_offset_word':'0x0012 positive signed 16-bit',
          'actual_runtime_condition_value': 'UNKNOWN; 0 and1 are separately chosen inputs, never observed app boolean',
          'shared_prefix_warning':'Overlapping 317/315 records on conditional model inputs are NOT additive original-method counts',
          'real_Android_jni_class_object_value_observed':False,
          'full_original_Java_Dalvik_bodies':'0/1412'}
(HERE/'branch-destination-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
for case in cases:
    print('BRANCH_DESTINATION_VALIDATED',case)
print('Only relative/sequential addressing proven; outgoing dispatch handlers are NOT executed in this phase.')
