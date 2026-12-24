#!/usr/bin/env python3
"""Verify execution of the two pending native VM handlers after branch resolution."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zipfile
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
APK = Path('C:/Users/acera/Downloads/king-mc-3.6.8.apk')


def run(*args):
    env = os.environ.copy()
    env.setdefault('TMPDIR', tempfile.gettempdir())
    result = subprocess.run([sys.executable, '-X', 'utf8', *(str(x) for x in args)],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            env=env)
    if result.returncode:
        print(result.stdout)
        raise AssertionError((args, result.returncode))


# Preserve the complete earlier boolean/control/branch validation chain.
run(HERE / 'verify_branch_destinations.py')
for value in (0, 1):
    run(HERE / 'probe_nested.py', '--target-boolean-result', value,
        '--follow-boolean-control', '--follow-branch-offset', '--follow-next-handler')

with zipfile.ZipFile(APK) as z:
    raw = z.read('lib/arm64-v8a/libcrashlytics-tranpoline.so')
elf = ELFFile(BytesIO(raw))
segments = [p for p in elf.iter_segments() if p.header.p_type == 'PT_LOAD']
segments.sort(key=lambda p: p.header.p_offset)


def at(rva, size):
    for part in segments:
        if part.header.p_vaddr <= rva and rva + size <= part.header.p_vaddr + part.header.p_filesz:
            off = part.header.p_offset + rva - part.header.p_vaddr
            return raw[off:off + size]
    raise AssertionError((hex(rva), size))


def asm(rva):
    ins = next(Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN).disasm(at(rva, 4), rva))
    return f'{ins.mnemonic} {ins.op_str}'.strip()


rels = {x.entry.r_offset: x.entry.r_addend
        for x in elf.get_section_by_name('.rela.dyn').iter_relocations()
        if x.entry.r_info_type == 1027}
assert rels[0x152EF8 + 0x07 * 8] == 0x1286D4
assert rels[0x152EF8 + 0xB1 * 8] == 0x1286FC
expected = {
    0: {
        'old_records': 317, 'records': 326, 'handler': '0x1286d4',
        'stored': '0x1', 'pointer': '0xad118', 'next_fetch': '0x128478',
        'next_payload': '0x207', 'fetch_offset': 2, 'consumed_units': 2,
        'appended_first': '0x128fdc',
        'appended': ['0x128fdc', '0x1286d4', '0x1286d8', '0x1286dc',
                     '0x1286f0', '0x1286f4', '0x1286f8', '0x128470', '0x128474'],
    },
    1: {
        'old_records': 315, 'records': 323, 'handler': '0x1286fc',
        'stored': '0x2f', 'pointer': '0xad0f8', 'next_fetch': '0x128728',
        'next_payload': '0x72', 'fetch_offset': 4, 'consumed_units': 4,
        'appended_first': '0x1290f8',
        'appended': ['0x1290f8', '0x1286fc', '0x128700', '0x128704',
                     '0x128708', '0x12871c', '0x128720', '0x128724'],
    },
}
fixed_asm = {
    0x128FDC: 'br x8',
    0x1286D4: 'ubfx x21, x23, #8, #4',
    0x1286D8: 'ldrb w8, [x20, x21]',
    0x1286DC: 'cbz w8, #0x1286f0',
    0x1286F0: 'sbfx w8, w23, #0xc, #4',
    0x1286F4: 'mov w8, w8',
    0x1286F8: 'b #0x128470',
    0x128470: 'str x8, [x28, x21, lsl #3]',
    0x128474: 'strb wzr, [x20, x21]',
    0x128478: 'ldrh w23, [x27, #2]!',
    0x1290F8: 'br x8',
    0x1286FC: 'lsr x21, x23, #8',
    0x128700: 'ldrb w8, [x20, x21]',
    0x128704: 'ldrsh x22, [x27, #2]',
    0x128708: 'cbz w8, #0x12871c',
    0x12871C: 'and x8, x22, #0xffffffff',
    0x128720: 'str x8, [x28, x21, lsl #3]',
    0x128724: 'strb wzr, [x20, x21]',
    0x128728: 'ldrh w23, [x27, #4]!',
}
for rva, expected_asm in fixed_asm.items():
    assert asm(rva) == expected_asm, (hex(rva), asm(rva), expected_asm)

cases = []
for choice, need in expected.items():
    data = json.loads((HERE / f'target-handler-{choice}.json').read_text(encoding='utf-8'))
    trace = data['original_target_trace']
    assert data['original_instruction_records'] == len(trace) == need['records']
    for index, record in enumerate(trace):
        address = int(record['rva'], 16)
        assert at(address, 4).hex() == record['bytes_hex'], (choice, index, hex(address))
        assert asm(address) == record['assembly'], (choice, index, hex(address))
    old = json.loads((HERE / f'target-branch-{choice}.json').read_text(encoding='utf-8'))
    assert need['old_records'] == old['original_instruction_records']
    assert trace[:need['old_records']] == old['original_target_trace'], choice
    appended = trace[need['old_records']:]
    assert [x['rva'] for x in appended] == need['appended'], (choice, appended)
    assert appended[0]['rva'] == need['appended_first']
    assert appended[-1]['rva'] == (hex(0x128474) if choice == 0 else hex(0x128724))
    assert len(data['terminal_before_unexecuted_callback_or_return']) == 1
    end = data['terminal_before_unexecuted_callback_or_return'][0]
    assert end['boundary'] == 'after_pending_native_handler_before_next_fetch'
    assert end['chosen_model_input'] == choice
    assert end['native_control_route'] == ('native_zero_relative_branch' if choice == 0
                                           else 'native_nonzero_sequential_advance')
    assert end['resolved_dispatch_pointer'] == need['pointer']
    assert end['dispatched_payload'] == ('0x1007' if choice == 0 else '0xb1')
    assert end['native_handler_executed'] == need['handler']
    assert end['stored_destination_register'] == 0
    assert end['stored_value_by_original_native_code'] == need['stored']
    assert end['destination_reference_flag_after_native_store'] == 0
    assert end['stream_pointer_before_next_fetch'] == need['pointer']
    assert end['next_fetch_not_executed'] == need['next_fetch']
    assert end['next_fetch_preindex_bytes'] == need['fetch_offset']
    assert end['next_payload_at_preindexed_target_not_fetched'] == need['next_payload']
    assert end['original_native_handler_consumed_units'] == need['consumed_units']
    assert end['actual_android_jni_executed'] is False
    pointer = int(need['pointer'], 16)
    assert struct.unpack('<H', at(pointer + need['fetch_offset'], 2))[0] == int(need['next_payload'], 16)
    assert need['next_fetch'] not in [record['rva'] for record in appended]
    assert fixed_asm[int(need['next_fetch'], 16)].startswith('ldrh w23, [x27, #')
    state = data['final_state']
    assert state['pc'] == need['next_fetch']
    assert state['code_pointer'] == need['pointer']
    assert state['payload'] == (0x1007 if choice == 0 else 0xB1)
    assert state['register_values'][0] == need['stored']
    assert state['register_values'][1] == '0x2'
    assert state['reference_flags'][:2] == [0, 0]
    events = data['model_only_events']
    assert len(events) == 12
    assert events == old['model_only_events']
    assert all(x['actual_android_jni_executed'] is False for x in events)
    assert data['complete_method_or_native_java_body_recovered'] is False
    assert data['original_Dalvik_bodies_recovered'] == '0/1412'
    cases.append({
        'chosen_model_input': choice,
        'original_native_instruction_records': need['records'],
        'prior_branch_records_preserved_as_prefix': need['old_records'],
        'newly_executed_native_records': len(appended),
        'dispatched_payload': end['dispatched_payload'],
        'native_handler_executed': need['handler'],
        'stored_destination_register': 0,
        'stored_value_by_original_native_code': need['stored'],
        'destination_reference_flag_after_store': 0,
        'stream_pointer_before_next_fetch': need['pointer'],
        'next_fetch_not_executed': need['next_fetch'],
        'next_payload_not_fetched': need['next_payload'],
        'actual_android_jni_executed': False,
    })

result = {
    'status': 'PASS',
    'original_apk_sha256': sha256(APK.read_bytes()).hexdigest(),
    'original_library_sha256': sha256(raw).hexdigest(),
    'cases': cases,
    'zero_input_handler_note': 'executes same native handler 0x1286d4 previously used for literal2 to v1; here payload 0x1007 stores 0x1 to v0 and stops before its next fetch',
    'nonzero_input_handler_note': 'executes native handler 0x1286fc on payload 0xb1: stores signed-halfword-backed 0x2f to v0, clears ref flag, stops before pre-indexed next fetch; Java/Dalvik semantic label remains UNKNOWN',
    'conditional_boundary': 'Boolean inputs 0 and 1 remain separately chosen synthetic model values, never observed game state',
    'actual_android_jni_executed': False,
    'full_original_Java_Dalvik_bodies': '0/1412',
}
(HERE / 'handler-continuation-validation.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
for case in cases:
    print('HANDLER_CONTINUATION_VALIDATED', case)
print('Pending handlers executed on original ARM64 with explicit conditional inputs; next fetch not executed.')
