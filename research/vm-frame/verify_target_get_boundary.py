#!/usr/bin/env python3
"""Verify the original path to an unexecuted get-object-field, never a field value."""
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
# This also verifies the original raw DEX declaration and preceding native paths.
subprocess.run([sys.executable, '-X', 'utf8', str(HERE/'verify_target_field.py')], check=True)
subprocess.run([sys.executable, '-X', 'utf8', str(HERE/'probe_nested.py'),
                '--target-getter-boundary'], check=True)
data = json.loads((HERE/'target-get-boundary.json').read_text(encoding='utf-8'))
validated_field = json.loads((HERE/'target-field-validation.json').read_text(encoding='utf-8'))
assert validated_field['field_id_from_root_dex_table'] == 30712
assert validated_field['root_dex_definition']['access_flags'] == '0x2'
assert validated_field['root_dex_definition']['encoded_group'] == 'instance'
assert validated_field['lookup_called'] is False
assert validated_field['field_value_retrieved'] is False
with zipfile.ZipFile(APK) as z:
    raw = z.read('lib/arm64-v8a/libcrashlytics-tranpoline.so')
elf = ELFFile(BytesIO(raw))
loads = [p for p in elf.iter_segments() if p.header.p_type == 'PT_LOAD']
loads.sort(key=lambda p: p.header.p_offset)
def at(rva, size):
    for part in loads:
        if part.header.p_vaddr <= rva and rva + size <= part.header.p_vaddr + part.header.p_filesz:
            offset = part.header.p_offset + rva - part.header.p_vaddr
            return raw[offset:offset+size]
    raise AssertionError((hex(rva), size, 'not file-backed'))
def asm(rva):
    ins = next(Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN).disasm(at(rva, 4), rva))
    return f'{ins.mnemonic} {ins.op_str}'.strip()

assert data['original_instruction_records'] == 162
assert len(data['original_target_trace']) == 162
for i, item in enumerate(data['original_target_trace']):
    address = int(item['rva'], 16)
    assert at(address, 4).hex() == item['bytes_hex'], (i, hex(address))
    assert asm(address) == item['assembly'], (i, hex(address))
assert data['bound_original_definition_plus_model_only_inputs']['argument_register_start'] == 20
assert data['bound_original_definition_plus_model_only_inputs']['native_frame_factory_executed'] is False
# Inputs, exactly one single-purpose opaque token model and a constrained no-op
# release model. No opaque field value is returned or even stored in r0.
events = data['model_only_events']
kinds = [e['kind'] for e in events]
assert kinds == ['model_only_NewLocalRef', 'model_only_FindClass',
                 'model_only_GetFieldID', 'model_only_DeleteLocalRef',
                 'native_field_cache_store_path_observed'], kinds
newref, classref, idmodel, delete, cache = events
assert newref['incoming_opaque_jni_value'] == newref['returned_opaque_alias'] == '0x306100'
assert classref['actual_original_metadata_owner'] == 'com/core/loadering/guest/IliL1'
assert classref['returned_opaque_class_sentinel'] == '0x365000'
assert idmodel['field_name'] == 'liI1lll11'
assert idmodel['field_signature'] == 'Lcom/core/loadering/guest/Oo0OOo$IIi1i;'
assert idmodel['returned_opaque_field_id_token'] == '0x372100'
assert idmodel['live_jfieldID_or_class_initialization_observed'] is False
assert delete['deleted_opaque_class_sentinel'] == '0x365000'
assert delete['delete_lifecycle_semantics'] == 'not modeled; no native memory freed'
assert cache['opaque_cached_field_id_token'] == '0x372100'
for e in events:
    assert e['actual_android_jni_executed'] is False
end = data['terminal_before_unexecuted_callback_or_return'][0]
assert len(data['terminal_before_unexecuted_callback_or_return']) == 1
assert end['boundary'] == 'before_unexecuted_GetObjectField'
assert end['source_rva'] == '0x12f888' and end['called'] is False
assert end['jni_table_offset'] == '0x2f8'
assert end['incoming_object_from_register'] == 12
assert end['incoming_opaque_object'] == '0x306100'
assert end['opaque_field_id_token'] == '0x372100'
assert end['field_id_is_not_live_jfieldID'] is True
assert end['field_value_returned_or_modeled'] is False
assert end['destination_value_unchanged_not_recovered'] is True
assert end['actual_android_jni_executed'] is False
assert end['opaque_field_id_token'] != hex(validated_field['field_id_from_root_dex_table'])
assert data['complete_method_or_native_java_body_recovered'] is False
assert data['original_Dalvik_bodies_recovered'] == '0/1412'
assert data['android_object_lifecycles_verified'] is False
state = data['final_state']
assert state['pc'] == '0x12f888'
assert state['register_values'][12] == state['register_values'][20] == '0x306100'
assert state['register_values'][0] == '0x0'
assert state['reference_flags'][0] == 0
assert state['reference_flags'][12] == 1
assert state['reference_flags'][20:26] == [1]*6
addresses = [int(ins['rva'], 16) for ins in data['original_target_trace']]
for expected in [0x127D28, 0x127D40, 0x127D48, 0x127D4C, 0x127D84,
                 0x129A54, 0x12F880, 0x12F884]:
    assert expected in addresses, hex(expected)
for forbidden in [0x12F888, 0x129AAC]:
    assert forbidden not in addresses, hex(forbidden)
ref_call_index = addresses.index(0x12FBB8)
assert data['original_target_trace'][ref_call_index]['assembly'] == 'br x2'
assert addresses[ref_call_index+1:ref_call_index+5] == [0x128550, 0x128554, 0x128558, 0x12856C]
assert data['original_target_trace'][ref_call_index-1]['rva'] == '0x12fbb4'
assert addresses[-1] == 0x12F884
# Actual field-get wrapper and the field cache/lookup path from original ELF.
for address, code in [(0x127D18, 'ldr x8, [x8, #0x2f0]'),
                      (0x127D28, 'blr x8'), (0x127D2C, 'ldr x8, [x19]'),
                      (0x127D3C, 'ldr x8, [x8, #0xb8]'), (0x127D40, 'blr x8'),
                      (0x127D48, 'str x21, [x24]'), (0x12F880, 'ldr x8, [x0]'),
                      (0x12F884, 'ldr x3, [x8, #0x2f8]'), (0x12F888, 'br x3')]:
    assert asm(address) == code, (hex(address), asm(address), code)
assert asm(0x129A4C) == 'ldr x8, [x8, #0xc0]'
assert asm(0x129A54) == 'blr x8'
dispatch = {s.entry.r_offset: s.entry.r_addend for s in elf.get_section_by_name('.rela.dyn').iter_relocations() if s.entry.r_info_type == 1027}
assert dispatch[0x1537B8] == 0x12F880
result = {'status': 'PASS', 'original_apk_sha256': sha256(APK.read_bytes()).hexdigest(),
          'original_elf_sha256': sha256(raw).hexdigest(),
          'original_instruction_records': 162,
          'shared_prefix_warning': 'Overlapping paths, not additive totals. No in-game execution.',
          'field_declaration_DEX_index': validated_field['field_id_from_root_dex_table'],
          'field_native_resolver_index': 261,
          'field_name': idmodel['field_name'],
          'field_type': idmodel['field_signature'],
          'opaque_model_inputs': ['one NewLocalRef alias', 'one exact-owner FindClass sentinel',
                                  'one exact-field GetFieldID token', 'one class-sentinel DeleteLocalRef no-op'],
          'opaque_field_id_model': idmodel['returned_opaque_field_id_token'],
          'real_Android_class_field_lookup_or_get_executed': False,
          'all_callback_semantics_simulated_above_are_not_observed_Android_behavior': True,
          'actual_jfieldID_retrieved': False,
          'GetObjectField_executed': False,
          'field_value_stored_or_read': False,
          'native_dataflow_before_get': 'source r12 to getter; destination r0 still zero before call',
          'actual_receiver_class_or_object_lifecycle': 'UNKNOWN',
          'full_original_Java_Dalvik_bodies_recovered': '0/1412'}
(HERE/'target-get-boundary-validation.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
print('TARGET_BEFORE_GETOBJECTFIELD_VALIDATION_PASS', len(data['original_target_trace']), 'records')
print('Opaque ID model is not an actual jfieldID. Getter was not entered; r0 value is NOT recovered.')
print('All older VM field/body-prefix modes revalidated. Actual Android behavior remains unknown.')
