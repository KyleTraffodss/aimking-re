#!/usr/bin/env python3
"""Bounded execution of the original nested stream's *actual* vmInterpret.

The only inputs not fixed by the original simple JNI wrapper are opaque arguments,
uninitialized Java locals, and a synthetic JNIEnv table. Default mode makes no
callback succeed. The explicit local-reference option returns opaque aliases
for measured callbacks only, and is never an Android call observation. `getJNIWrapper` is patched to
its defined ELF entry (not fabricated); file-backed .rela.dyn targets are preserved.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import zipfile

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UcError, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_PROT_ALL
from unicorn.arm64_const import (
    UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_SP, UC_ARM64_REG_X0,
    UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3, UC_ARM64_REG_X8, UC_ARM64_REG_X9,
    UC_ARM64_REG_X16, UC_ARM64_REG_X17, UC_ARM64_REG_X20, UC_ARM64_REG_X21, UC_ARM64_REG_X23, UC_ARM64_REG_X22,
    UC_ARM64_REG_X24, UC_ARM64_REG_X25, UC_ARM64_REG_X26, UC_ARM64_REG_X27,
    UC_ARM64_REG_X28, UC_ARM64_REG_X29,
)

HERE = Path(__file__).resolve().parent
APK = Path("C:/Users/acera/Downloads/king-mc-3.6.8.apk")
APK_SHA = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
VM_SHA = "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
STREAM = 0xACB68
UNITS = (0x407, 0x507,0x609D, 0x719D, 0x829D, 0x939D, 0x619, 0x39D, 0, 0x52)
EXPECTED = (0x1155B4, 0x1155B8, 0x1155F0, 0x1155F4, 0x1155FC,
            0x1155DC, 0x115600, 0x1155D4, 0x115604, 0x115608, 0x11560C,
            0x115610, 0x115614, 0x115618)
RETURN = 0x390000


def u64(data: bytes) -> int:
    return struct.unpack("<Q", data)[0]


def main(local_ref_model=False, class_lookup_model=False, target_frame=False,
         target_findclass_boundary=False, target_id_boundary=False,
         target_getter_boundary=False, target_primitive_boundary=False,
         target_boolean_result=None, follow_boolean_control=False,
         follow_branch_offset=False, follow_next_handler=False) -> None:
    if follow_next_handler:
        assert follow_branch_offset and target_boolean_result in (0,1)
    if follow_branch_offset:
        assert follow_boolean_control and target_boolean_result in (0,1)
    if follow_boolean_control:
        assert target_boolean_result in (0,1)
    if target_boolean_result is not None:
        assert target_boolean_result in (0,1)
        target_primitive_boundary = True
        target_getter_boundary = True
    if target_primitive_boundary:
        target_getter_boundary = True
        next_field = json.loads((HERE/'next-field-evidence.json').read_text(encoding='utf-8'))
        assert next_field['original_apk_sha256'] == APK_SHA
        assert next_field['raw_root_DEX_field_id'] == 35580
        assert next_field['root_DEX_declaration'] == {'encoded_group': 'instance', 'access_flags': '0x11', 'dex_def_index': 4358}
        assert next_field['JNI_function'] == 'GetBooleanField' and next_field['JNI_offset'] == '0x300'
    if target_findclass_boundary and (target_id_boundary or target_getter_boundary):
        raise ValueError('choose exactly one bounded target stop')
    if target_getter_boundary or target_id_boundary:
        target_frame = True
        local_ref_model = True
        class_lookup_model = True
    if target_findclass_boundary:
        target_frame = True
        local_ref_model = True
        assert not class_lookup_model
    if target_frame and class_lookup_model and not (target_id_boundary or target_getter_boundary):
        raise ValueError('target-frame probe requires the separately bounded ID lookup mode')
    assert sha256(APK.read_bytes()).hexdigest() == APK_SHA
    with zipfile.ZipFile(APK) as apk:
        raw = apk.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
    assert len(raw) == 1403544 and sha256(raw).hexdigest() == VM_SHA
    elf = ELFFile(BytesIO(raw))
    loads = []
    for segment in elf.iter_segments():
        if segment.header.p_type == "PT_LOAD":
            loads.append({"rva": segment.header.p_vaddr, "offset": segment.header.p_offset,
                          "size": segment.header.p_filesz})
    def file_at(rva, size):
        for part in loads:
            if part["rva"] <= rva and rva + size <= part["rva"] + part["size"]:
                return part["offset"] + rva - part["rva"]
        raise AssertionError((hex(rva), size, "not file-backed"))

    assert list(struct.unpack("<10H", raw[file_at(STREAM, 20):file_at(STREAM, 20)+20])) == list(UNITS)
    # The interpreter and the first handler are defined code, not guessed PLT or unresolved addresses.
    symbols = list(elf.get_section_by_name(".dynsym").iter_symbols())
    interpreter = [s for s in symbols if s.name == "vmInterpret"]
    wrapper = [s for s in symbols if s.name == "getJNIWrapper"]
    assert len(interpreter) == len(wrapper) == 1
    assert interpreter[0].entry.st_value == 0x1282E8 and interpreter[0].entry.st_size == 0x5C74
    assert wrapper[0].entry.st_value == 0x12F754
    file_at(interpreter[0].entry.st_value, 4)
    file_at(0x12B578, 4)
    file_at(0x12B510, 4)
    file_at(0x12B588, 4)

    stack = 0x350000
    caller = 0x305000
    regs = 0x306000
    # Starting point is the *modeled caller layout* at the interpreter entry.
    # It does not execute the PLT frame factory or imply allocator behavior.
    arg_count = 6 if target_frame else 4
    arg_start = 20 if target_frame else 6
    register_count = 26 if target_frame else 10
    stream = 0xAD0E6 if target_frame else STREAM
    unit_count = 0x1D7 if target_frame else len(UNITS)
    flags = regs + register_count * 8
    env = 0x307000
    vtable = 0x308000
    tls = 0x309000
    opaque_args = [0x306100+i*0x100 for i in range(arg_count)]
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(0, 0x200000, UC_PROT_ALL)
    uc.mem_map(0x300000, 0x100000, UC_PROT_ALL)
    for segment in loads:
        uc.mem_write(segment["rva"], raw[segment["offset"]:segment["offset"]+segment["size"]])
    for entry in elf.get_section_by_name(".rela.dyn").iter_relocations():
        if entry.entry.r_info_type == 1027:
            uc.mem_write(entry.entry.r_offset, struct.pack("<Q", entry.entry.r_addend))
    linked = []
    for entry in elf.get_section_by_name(".rela.plt").iter_relocations():
        symbol = symbols[entry.entry.r_info_sym]
        if symbol.name in ("vmInterpret", "getJNIWrapper") and symbol.entry.st_shndx != "SHN_UNDEF":
            uc.mem_write(entry.entry.r_offset, struct.pack("<Q", symbol.entry.st_value))
            linked.append({"slot": hex(entry.entry.r_offset), "symbol": symbol.name,
                           "entry_rva": hex(symbol.entry.st_value), "defined_in_original": True})
    assert {x["symbol"] for x in linked} == {"vmInterpret", "getJNIWrapper"}
    uc.reg_write(UC_ARM64_REG_SP, stack)
    uc.reg_write(UC_ARM64_REG_LR, RETURN)
    uc.mem_write(stack + 0x10, struct.pack("<Q", tls))
    uc.mem_write(tls + 0x28, struct.pack("<Q", 0xA7C19E5C552D30FF))
    uc.mem_write(caller, struct.pack("<Q", stream))
    uc.mem_write(caller + 8, struct.pack("<I", unit_count))
    uc.mem_write(caller + 0x10, struct.pack("<Q", regs))
    uc.mem_write(caller + 0x18, struct.pack("<Q", flags))
    uc.mem_write(caller + 0x20, struct.pack("<Q", 0))
    # X1..X4 (small) or X1..X6 (large) at the measured frame indices.
    for index, value in enumerate(opaque_args, arg_start):
        uc.mem_write(regs + index * 8, struct.pack("<Q", value))
    uc.mem_write(flags + arg_start, bytes([1] * arg_count))
    uc.mem_write(env, struct.pack("<Q", vtable))
    synthetic_local = 0x370000
    synthetic_class_stub = 0x371000
    synthetic_class = 0x365000
    owner_classes = {'com/core/loadering/guest/IliL1': synthetic_class}
    field_ids = {('com/core/loadering/guest/IliL1',
                  'liI1lll11', 'Lcom/core/loadering/guest/Oo0OOo$IIi1i;'): 0x372100}
    class_owners = {value: key for key,value in owner_classes.items()}
    opaque_object_value = 0x375000
    get_object_stub = 0x374000
    if target_primitive_boundary:
        nested_owner = next_field['owner']['literal_utf8']
        assert nested_owner not in owner_classes
        owner_classes[nested_owner] = 0x366000
        class_owners[owner_classes[nested_owner]] = nested_owner
        field_ids[(nested_owner, 'IIi1i', 'Z')] = 0x372200
        uc.mem_write(vtable + 0x2F8, struct.pack('<Q', get_object_stub))
    synthetic_field_id_stub = 0x372000
    synthetic_field_id = 0x372100
    synthetic_delete_ref = 0x373000
    if target_getter_boundary:
        # Explicit opaque mapping after the separately validated field metadata.
        # It is not a live jfieldID, class initialization or a field-value model.
        uc.mem_write(vtable + 0x2F0, struct.pack("<Q", synthetic_field_id_stub))
        uc.mem_write(vtable + 0xB8, struct.pack("<Q", synthetic_delete_ref))
        if target_boolean_result is not None:
            uc.mem_write(vtable + 0x300, struct.pack("<Q", 0x376000))
    if class_lookup_model:
        # Return only an opaque stand-in for a class. No initialization/loader is executed.
        local_ref_model = True
        uc.mem_write(vtable + 0x30, struct.pack("<Q", synthetic_class_stub))
    if local_ref_model:
        # Strictly opt-in: an opaque local-reference alias, never a real jobject
        # observation. All other entries remain zero and fail closed.
        uc.mem_write(vtable + 0xC8, struct.pack("<Q", synthetic_local))
    uc.reg_write(UC_ARM64_REG_X0, env)
    uc.reg_write(UC_ARM64_REG_X1, caller)
    uc.reg_write(UC_ARM64_REG_X2, 0x152EC8)

    decoder = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    trace = []
    events = []
    terminal = []
    resume_operand = None
    next_dispatch = None
    manifest = {"original_stream_rva": hex(stream),
                "selected_modeled_frame": "26-register target wrapper" if target_frame else "ten-register nested wrapper",
                "argument_register_start": arg_start,
                "opaque_argument_count": arg_count,
                "native_frame_factory_executed": False,
                "argument_storage_model": {str(index): hex(v) for index,v in enumerate(opaque_args,arg_start)},
                "uninitialized_registers": "zero; hypothetical locals, NOT recovered runtime values",
                "incoming_arg_lifetime_or_classes": "UNKNOWN",
                "jni_vtable": "zero by default; only the requested opaque alias or class sentinel after CLI opt-in",
                "original_symbol_bindings": linked}

    if target_primitive_boundary:
        manifest['hypothetical_object_field_value'] = {
            'token': hex(opaque_object_value),
            'modeled_from_declared_field': {'native_pool_operand': 261, 'root_dex_field_id': 30712, 'field_name': 'liI1lll11'},
            'declared_type_not_runtime_class_proven': 'Lcom/core/loadering/guest/Oo0OOo$IIi1i;',
            'actual_object_or_boolean_value_observed': False}

    def cu16(address):
        return struct.unpack("<H", bytes(uc.mem_read(address, 2)))[0]

    def read_ascii(pointer):
        data = bytearray()
        for offset in range(256):
            value = bytes(uc.mem_read(pointer+offset,1))
            if value == b"\0":
                break
            assert 32 <= value[0] < 127
            data += value
        assert data
        return data.decode('ascii')

    def Hook(_, address, size, _data):
        nonlocal resume_operand, synthetic_field_id, next_dispatch
        try:
            if address == synthetic_local:
                incoming = uc.reg_read(UC_ARM64_REG_X1)
                assert local_ref_model and (incoming in opaque_args or
                          (target_primitive_boundary and incoming == opaque_object_value))
                events.append({"kind": "model_only_NewLocalRef",
                               "incoming_opaque_jni_value": hex(incoming),
                               "returned_opaque_alias": hex(incoming),
                               "next_operand": hex(cu16(uc.reg_read(UC_ARM64_REG_X27))),
                               "actual_android_jni_executed": False,
                               "input_object_class_or_lifecycle": "UNKNOWN"})
                uc.reg_write(UC_ARM64_REG_X0, incoming)
                uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
                return
            if address == synthetic_class_stub:
                owner = read_ascii(uc.reg_read(UC_ARM64_REG_X1))
                assert class_lookup_model and owner in owner_classes
                returned_class = owner_classes[owner]
                events.append({"kind": "model_only_FindClass",
                               "actual_original_metadata_owner": owner,
                               "returned_opaque_class_sentinel": hex(returned_class),
                               "actual_android_jni_executed": False,
                               "actual_classloader_initialization_lifecycle": "UNKNOWN_NOT_MODELED"})
                uc.reg_write(UC_ARM64_REG_X0, returned_class)
                uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
                return
            if address == synthetic_field_id_stub:
                assert target_getter_boundary
                owner = class_owners.get(uc.reg_read(UC_ARM64_REG_X1))
                assert owner is not None
                field_name = read_ascii(uc.reg_read(UC_ARM64_REG_X2))
                signature = read_ascii(uc.reg_read(UC_ARM64_REG_X3))
                synthetic_field_id = field_ids[(owner, field_name, signature)]
                events.append({"kind": "model_only_GetFieldID",
                               "lookup": "GetFieldID", "native_owner": owner,
                               "field_name": field_name, "field_signature": signature,
                               "returned_opaque_field_id_token": hex(synthetic_field_id),
                               "actual_android_jni_executed": False,
                               "live_jfieldID_or_class_initialization_observed": False})
                uc.reg_write(UC_ARM64_REG_X0, synthetic_field_id)
                uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
                return
            if address == synthetic_delete_ref:
                assert target_getter_boundary
                deleted = uc.reg_read(UC_ARM64_REG_X1)
                assert deleted in class_owners or (target_boolean_result is not None and deleted == opaque_object_value)
                deleted_role = ('class_sentinel' if deleted in class_owners else
                                'hypothetical_first_object_result')
                events.append({"kind": "model_only_DeleteLocalRef",
                               "deleted_opaque_class_sentinel": hex(deleted),
                               "deleted_opaque_token": hex(deleted),
                               "deleted_input_role": deleted_role,
                               "actual_android_jni_executed": False,
                               "delete_lifecycle_semantics": "not modeled; no native memory freed"})
                uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
                return
            if address == 0x376000:
                assert target_boolean_result in (0,1)
                assert uc.reg_read(UC_ARM64_REG_X1) == opaque_object_value
                assert uc.reg_read(UC_ARM64_REG_X2) == 0x372200
                events.append({'kind': 'model_only_GetBooleanField',
                               'conditioned_object_value_opaque_NOT_real': hex(opaque_object_value),
                               'conditioned_field_id_token': '0x372200',
                               'chosen_hypothetical_return': target_boolean_result,
                               'actual_android_jni_executed': False})
                uc.reg_write(UC_ARM64_REG_X0, target_boolean_result)
                uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
                return
            if address == get_object_stub:
                assert target_primitive_boundary
                assert uc.reg_read(UC_ARM64_REG_X1) == opaque_args[0]
                assert uc.reg_read(UC_ARM64_REG_X2) == 0x372100
                events.append({'kind': 'model_only_GetObjectField',
                               'conditioned_receiver_opaque': hex(opaque_args[0]),
                               'conditioned_field_token': '0x372100',
                               'expected_declared_field_type': 'Lcom/core/loadering/guest/Oo0OOo$IIi1i;',
                               'returned_opaque_NOT_observed_real_object': hex(opaque_object_value),
                               'actual_android_jni_executed': False})
                uc.reg_write(UC_ARM64_REG_X0, opaque_object_value)
                uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
                return
            if address == RETURN:
                terminal.append({"boundary": "vmInterpret_returned",
                                 "caller_code_units_consumed": (uc.reg_read(UC_ARM64_REG_X27) - stream)//2,
                                 "code_rva": hex(address)})
                uc.emu_stop()
                return
            if target_frame and local_ref_model and not (target_findclass_boundary or target_id_boundary or target_getter_boundary) and address == 0x129330:
                assert struct.unpack('<HH', bytes(uc.mem_read(stream, 4))) == (0x0C87, 0x0014)
                source = struct.unpack('<Q', bytes(uc.mem_read(regs + 20*8, 8)))[0]
                destination = struct.unpack('<Q', bytes(uc.mem_read(regs + 12*8, 8)))[0]
                assert source == destination == opaque_args[0]
                assert bytes(uc.mem_read(flags+12,1)) == b'\x01'
                terminal.append({'boundary':'before_next_stream_payload_fetch',
                                 'first_payload':'0x0c87','source_register':20,
                                 'second_code_unit':20,'destination_register':12,
                                 'destination_from_model_new_local_ref':hex(destination),
                                 'destination_reference_flag':1,
                                 'next_stream_rva':hex(stream+4),
                                 'next_payload':hex(struct.unpack('<H',bytes(uc.mem_read(stream+4,2)))[0]),
                                 'next_payload_executed':False,
                                 'actual_android_jni_executed':False})
                uc.emu_stop()
                return
            if address == 0x12F888 and target_getter_boundary and not target_primitive_boundary:
                # Stop on the final wrapper branch, before performing a field read.
                assert uc.reg_read(UC_ARM64_REG_X2) == synthetic_field_id
                assert uc.reg_read(UC_ARM64_REG_X3) == 0
                assert u64(bytes(uc.mem_read(regs + 12*8, 8))) == opaque_args[0]
                assert u64(bytes(uc.mem_read(regs, 8))) == 0
                assert bytes(uc.mem_read(flags, 1)) == b"\0"
                terminal.append({"boundary": "before_unexecuted_GetObjectField",
                                 "source_rva": hex(address), "called": False,
                                 "lookup_helper_entry_rva": "0x12f880",
                                 "jni_table_offset": "0x2f8",
                                 "incoming_object_from_register": 12,
                                 "incoming_opaque_object": hex(uc.reg_read(UC_ARM64_REG_X1)),
                                 "opaque_field_id_token": hex(uc.reg_read(UC_ARM64_REG_X2)),
                                 "field_id_is_not_live_jfieldID": True,
                                 "field_value_returned_or_modeled": False,
                                 "destination_register": 0,
                                 "destination_value_unchanged_not_recovered": True,
                                 "actual_android_jni_executed": False})
                uc.emu_stop()
                return
            if address == 0x12F78C and target_primitive_boundary and target_boolean_result is None:
                assert uc.reg_read(UC_ARM64_REG_X2) == 0x372200
                assert uc.reg_read(UC_ARM64_REG_X3) == 0
                assert uc.reg_read(UC_ARM64_REG_X1) == opaque_object_value
                terminal.append({'boundary': 'before_unexecuted_GetBooleanField',
                                 'source_rva': hex(address), 'called': False,
                                 'native_call_site': '0x129aa8', 'helper_entry': '0x12f784',
                                 'jni_table_offset': '0x300',
                                 'incoming_opaque_NOT_real_object': hex(opaque_object_value),
                                 'opaque_field_id_token': hex(uc.reg_read(UC_ARM64_REG_X2)),
                                 'boolean_value_returned_or_modeled': False,
                                 'actual_android_jni_executed': False})
                uc.emu_stop()
                return
            if address == 0x129AD4 and target_boolean_result is not None and not follow_boolean_control:
                stored = u64(bytes(uc.mem_read(regs, 8)))
                assert stored == target_boolean_result
                assert bytes(uc.mem_read(flags, 1)) == b'\0'
                terminal.append({'boundary': 'before_next_stream_fetch_after_synthetic_boolean_store',
                                 'native_store_rva': '0x129acc', 'native_clear_flag_rva': '0x129ad0',
                                 'current_branch_not_executed': hex(address),
                                 'chosen_model_input_value': target_boolean_result,
                                 'value_stored_by_original_native_code': stored,
                                 'stored_destination_register': 0,
                                 'destination_reference_flag': 0,
                                 'code_pointer_before_fetch': hex(uc.reg_read(UC_ARM64_REG_X27)),
                                 'next_payload_not_executed': hex(cu16(uc.reg_read(UC_ARM64_REG_X27) + 4)),
                                 'actual_android_jni_executed': False})
                uc.emu_stop()
                return
            if follow_boolean_control and address == 0x1290E0:
                assert cu16(uc.reg_read(UC_ARM64_REG_X27)) == 0x006C
                assert u64(bytes(uc.mem_read(regs, 8))) == target_boolean_result
                assert u64(bytes(uc.mem_read(regs + 8, 8))) == 2
                assert bytes(uc.mem_read(flags, 2)) == b'\0\0'
            if follow_boolean_control and address in (0x1290EC, 0x128FC8) and not follow_branch_offset:
                assert u64(bytes(uc.mem_read(regs, 8))) == target_boolean_result
                assert u64(bytes(uc.mem_read(regs + 8, 8))) == 2
                assert bytes(uc.mem_read(flags, 2)) == b'\0\0'
                if target_boolean_result == 0:
                    assert address == 0x128FC8
                else:
                    assert address == 0x1290EC
                terminal.append({'boundary': 'native_control_split_from_explicit_boolean_model',
                                 'chosen_hypo_model_input': target_boolean_result,
                                 'literal_value_stored_in_original_native_r1': 2,
                                 'r0_after_original_boolean_model_store': target_boolean_result,
                                 'conditional_handler_rva': '0x1290e0',
                                 'conditional_cbz_rva': '0x1290e8',
                                 'native_zero_branch_target_if_zero': '0x128fc8',
                                 'actual_stop_before_rva': hex(address),
                                 'code_pointer': hex(uc.reg_read(UC_ARM64_REG_X27)),
                                 'original_unit_value': hex(cu16(uc.reg_read(UC_ARM64_REG_X27))),
                                 'subsequent_code_or_payload_not_executed': True,
                                 'actual_android_jni_executed': False})
                uc.emu_stop()
                return
            if follow_branch_offset and not follow_next_handler and (
                    (target_boolean_result == 0 and address == 0x128FDC) or
                    (target_boolean_result == 1 and address == 0x1290F8)):
                prior_pointer = 0xAD0F4
                assert u64(bytes(uc.mem_read(regs, 8))) == target_boolean_result
                assert u64(bytes(uc.mem_read(regs + 8, 8))) == 2
                assert bytes(uc.mem_read(flags, 2)) == b'\0\0'
                if target_boolean_result == 0:
                    operand = struct.unpack('<h', struct.pack('<H', cu16(prior_pointer + 2)))[0]
                    expected_pointer = prior_pointer + operand * 2
                    route = 'native_zero_relative_branch'
                else:
                    operand = None
                    expected_pointer = prior_pointer + 4
                    route = 'native_nonzero_sequential_advance'
                assert uc.reg_read(UC_ARM64_REG_X27) == expected_pointer
                terminal.append({'boundary': 'native_conditional_destination_resolved',
                                 'chosen_model_input': target_boolean_result,
                                 'native_control_route': route,
                                 'relative_operand_as_seen_at_plus2': hex(cu16(prior_pointer + 2)),
                                 'operand_used_for_signed_relative_jump': operand,
                                 'sequential_advance_units_if_nonzero': 2 if target_boolean_result else None,
                                 'pointer_before': hex(prior_pointer),
                                 'computed_stream_pointer_from_original_instructions': hex(expected_pointer),
                                 'payload_loaded_from_new_position': hex(uc.reg_read(UC_ARM64_REG_X23)),
                                 'next_native_dispatch_not_executed': hex(address),
                                 'next_handler_target_in_x8': hex(uc.reg_read(UC_ARM64_REG_X8)),
                                 'actual_android_jni_executed': False})
                uc.emu_stop()
                return
            if follow_next_handler and (
                    (target_boolean_result == 0 and address == 0x128FDC) or
                    (target_boolean_result == 1 and address == 0x1290F8)):
                # Record the incoming dispatch and let the actual pending handler execute.
                assert next_dispatch is None
                prior_pointer = 0xAD0F4
                assert u64(bytes(uc.mem_read(regs, 8))) == target_boolean_result
                assert u64(bytes(uc.mem_read(regs + 8, 8))) == 2
                assert bytes(uc.mem_read(flags, 2)) == b'\0\0'
                if target_boolean_result == 0:
                    expected_pointer = prior_pointer + 0x12 * 2
                    expected_payload = 0x1007
                    expected_handler = 0x1286D4
                    route = 'native_zero_relative_branch'
                else:
                    expected_pointer = prior_pointer + 4
                    expected_payload = 0x00B1
                    expected_handler = 0x1286FC
                    route = 'native_nonzero_sequential_advance'
                assert uc.reg_read(UC_ARM64_REG_X27) == expected_pointer
                assert uc.reg_read(UC_ARM64_REG_X23) == expected_payload
                assert uc.reg_read(UC_ARM64_REG_X8) == expected_handler
                next_dispatch = {'route': route,
                                 'stream_pointer': hex(expected_pointer),
                                 'payload': hex(expected_payload),
                                 'handler': hex(expected_handler)}
            if follow_next_handler and next_dispatch is not None and (
                    (target_boolean_result == 0 and address == 0x128478) or
                    (target_boolean_result == 1 and address == 0x128728)):
                # The pending handler has stored its operand and cleared the ref flag;
                # stop before the pre-indexed fetch of the following stream unit.
                assert next_dispatch is not None
                assert bytes(uc.mem_read(flags, 1)) == b'\0'
                assert bytes(uc.mem_read(flags, 2)) == b'\0\0'
                assert u64(bytes(uc.mem_read(regs, 8))) == (1 if target_boolean_result == 0 else 0x2F)
                assert u64(bytes(uc.mem_read(regs + 8, 8))) == 2
                if target_boolean_result == 0:
                    assert address == 0x128478 and uc.reg_read(UC_ARM64_REG_X27) == 0xAD118
                    assert uc.reg_read(UC_ARM64_REG_X23) == 0x1007
                    fetch_offset = 2
                    stored_value = 1
                else:
                    assert address == 0x128728 and uc.reg_read(UC_ARM64_REG_X27) == 0xAD0F8
                    assert uc.reg_read(UC_ARM64_REG_X23) == 0x00B1
                    fetch_offset = 4
                    stored_value = 0x2F
                pointer = uc.reg_read(UC_ARM64_REG_X27)
                next_payload = cu16(pointer + fetch_offset)
                terminal.append({'boundary': 'after_pending_native_handler_before_next_fetch',
                                 'chosen_model_input': target_boolean_result,
                                 'native_control_route': next_dispatch['route'],
                                 'resolved_dispatch_pointer': next_dispatch['stream_pointer'],
                                 'dispatched_payload': next_dispatch['payload'],
                                 'native_handler_executed': next_dispatch['handler'],
                                 'stored_destination_register': 0,
                                 'stored_value_by_original_native_code': hex(stored_value),
                                 'destination_reference_flag_after_native_store': 0,
                                 'stream_pointer_before_next_fetch': hex(pointer),
                                 'next_fetch_not_executed': hex(address),
                                 'next_fetch_preindex_bytes': fetch_offset,
                                 'next_payload_at_preindexed_target_not_fetched': hex(next_payload),
                                 'original_native_handler_consumed_units': 4 if target_boolean_result == 1 else 2,
                                 'actual_android_jni_executed': False})
                uc.emu_stop()
                return
            mapped = file_at(address, 4)
            actual = bytes(uc.mem_read(address, 4))
            assert actual == raw[mapped:mapped+4], hex(address)
            ins = next(decoder.disasm(actual, address))
            trace.append({"rva": hex(address), "bytes_hex": actual.hex(),
                          "assembly": f"{ins.mnemonic} {ins.op_str}".strip()})
            if len(trace) > 1800:
                raise AssertionError("hard execution limit reached")
            if ins.mnemonic in ("blr", "br"):
                operand = ins.op_str
                if operand in ("x8", "x9", "x16", "x17", "x0", "x1", "x2", "x3"):
                    registers = {"x0": UC_ARM64_REG_X0, "x1": UC_ARM64_REG_X1,
                                 "x2": UC_ARM64_REG_X2, "x3": UC_ARM64_REG_X3, "x8": UC_ARM64_REG_X8,
                                 "x9": UC_ARM64_REG_X9, "x16": UC_ARM64_REG_X16,
                                 "x17": UC_ARM64_REG_X17}
                    target_value = uc.reg_read(registers[operand])
                else:
                    target_value = -1
                if address == 0x127D28 and not target_getter_boundary:
                    assert target_id_boundary
                    selected_static = bool(uc.reg_read(UC_ARM64_REG_X21) & 1)
                    lookup = "GetStaticFieldID" if selected_static else "GetFieldID"
                    offset = 0x480 if selected_static else 0x2f0
                    terminal.append({"boundary": "before_unexecuted_field_lookup",
                                     "lookup": lookup, "jni_table_offset": hex(offset),
                                     "source_rva": hex(address), "called": False,
                                     "owner_class_sentinel": hex(uc.reg_read(UC_ARM64_REG_X1)),
                                     "field_name_from_native_argument": read_ascii(uc.reg_read(UC_ARM64_REG_X2)),
                                     "field_signature_from_native_argument": read_ascii(uc.reg_read(UC_ARM64_REG_X3)),
                                     "actual_field_id_returned": False,
                                     "actual_android_jni_executed": False})
                    uc.emu_stop()
                    return
                if address == 0x128010:
                    method_name = read_ascii(uc.reg_read(UC_ARM64_REG_X2))
                    signature = read_ascii(uc.reg_read(UC_ARM64_REG_X3))
                    selected_static = bool(uc.reg_read(UC_ARM64_REG_X22) & 1)
                    kind = "GetStaticMethodID" if selected_static else "GetMethodID"
                    offset = 0x388 if selected_static else 0x108
                    terminal.append({"boundary": "before_unexecuted_method_lookup",
                                     "lookup": kind, "jni_table_offset": hex(offset),
                                     "source_rva": hex(address), "called": False,
                                     "owner_class_sentinel": hex(uc.reg_read(UC_ARM64_REG_X1)),
                                     "method_name_from_native_argument": method_name,
                                     "signature_from_native_argument": signature,
                                     "actual_method_id_returned": False,
                                     "actual_android_jni_executed": False})
                    uc.emu_stop()
                    return
                if address in (0x127C84, 0x127F70) and not class_lookup_model:
                    name_pointer = uc.reg_read(UC_ARM64_REG_X1)
                    metadata = b""
                    for offset in range(256):
                        byte = bytes(uc.mem_read(name_pointer + offset, 1))
                        if byte == b"\0":
                            break
                        assert 32 <= byte[0] < 127
                        metadata += byte
                    encoded = metadata.decode("ascii")
                    assert encoded and not any(c.isspace() for c in encoded)
                    terminal.append({"boundary": "before_unexecuted_FindClass",
                                     "called": False, "source_rva": hex(address),
                                     "class_lookup_name_from_native_argument": encoded,
                                     "name_pointer": hex(name_pointer),
                                     "JNI_table_offset": "0x30"})
                    uc.emu_stop()
                    return
                if address == 0x127D28 and target_getter_boundary:
                    assert target_value == synthetic_field_id_stub
                    assert not (uc.reg_read(UC_ARM64_REG_X21) & 1)
                if address == 0x127D40:
                    assert target_value == synthetic_delete_ref
                    assert target_getter_boundary
                if address in (0x127C84, 0x127F70):
                    assert target_value == synthetic_class_stub
                if address == 0x12FBB8:
                    assert trace[-3:][0]["assembly"] == "ldr x8, [x0]"
                    assert trace[-2:][0]["assembly"] == "ldr x2, [x8, #0xc8]"
                    assert operand == "x2"
                    if local_ref_model:
                        assert target_value == synthetic_local
                    callback = {"name": "NewLocalRef", "jni_table_offset": "0xc8",
                                "env_stand_in": hex(env),
                                "incoming_jni_argument_at_call": hex(uc.reg_read(UC_ARM64_REG_X1)),
                                "jni_object_identity_or_lifetime": "UNKNOWN",
                                "called": False}
                else:
                    callback = {"name": "UNKNOWN", "called": False}
                if target_value <= 0:
                    if target_primitive_boundary and address == 0x12F888:
                        env_at_helper = uc.reg_read(UC_ARM64_REG_X0)
                        callback['diagnostic_field_helper'] = {'x0': hex(env_at_helper),
                            'vtable_at_x0': hex(u64(bytes(uc.mem_read(env_at_helper,8)))),
                            'requested_opaque_GetObjectField_stub': hex(get_object_stub),
                            'configured_vtable': hex(vtable),
                            'actual_vtable_GetObjectField_slot': hex(u64(bytes(uc.mem_read(vtable + 0x2F8,8))))}
                    terminal.append({"callback_before_execution": callback,"boundary": "unmapped_indirect_target_before_execution",
                                     "source_rva": hex(address), "operand": operand,
                                     "target": hex(max(0, target_value)),
                                     "raw_operand_stream_at_pc": cu16(uc.reg_read(UC_ARM64_REG_X27)),
                                     "jnicallback_or_other_runtime_semantics": "UNKNOWN",
                                     "jni_class_or_method_return_invented": False})
                    uc.emu_stop()
                    return
            if ins.mnemonic == "b" and ins.op_str.startswith("#"):
                dest = int(ins.op_str[1:], 0)
                if target_getter_boundary and dest == 0x127D84:
                    assert address == 0x127D4C
                    events.append({"kind": "native_field_cache_store_path_observed",
                                   "source_rva": hex(address), "target_rva": hex(dest),
                                   "opaque_cached_field_id_token": hex(uc.reg_read(UC_ARM64_REG_X21)),
                                   "original_cache_slot_rva": hex(uc.reg_read(UC_ARM64_REG_X24)),
                                   "actual_android_jni_executed": False})
                elif not (interpreter[0].entry.st_value <= dest < interpreter[0].entry.st_value + interpreter[0].entry.st_size):
                    events.append({"kind": "interpreter_internal_branch_outside_symbol_bounds", "address": hex(address), "target": hex(dest)})
        except UcError as exc:
            events.append({"kind": "unicorn_failure", "address": hex(address), "message": str(exc)})
            uc.emu_stop()
        except AssertionError as exc:
            events.append({"kind": "assertion_failure", "address": hex(address), "message": repr(exc)})
            uc.emu_stop()

    uc.hook_add(UC_HOOK_CODE, Hook)
    if target_primitive_boundary:
        assert u64(bytes(uc.mem_read(vtable + 0x2F8, 8))) == get_object_stub
    try:
        uc.emu_start(interpreter[0].entry.st_value, 0, count=1801)
        error = None
    except UcError as exc:
        error = str(exc)
    state = {"pc": hex(uc.reg_read(UC_ARM64_REG_PC)),
             "payload": uc.reg_read(UC_ARM64_REG_X23),
             "code_pointer": hex(uc.reg_read(UC_ARM64_REG_X27)),
             "regs": hex(uc.reg_read(UC_ARM64_REG_X28)),
             "flags": hex(uc.reg_read(UC_ARM64_REG_X20)),
             "register_values": [hex(u64(bytes(uc.mem_read(regs + i*8,8)))) for i in range(register_count)],
             "reference_flags": list(bytes(uc.mem_read(flags, register_count)))}
    assert not [event for event in events if event["kind"] not in ("model_only_NewLocalRef", "model_only_FindClass", "model_only_GetFieldID", "model_only_DeleteLocalRef", "native_field_cache_store_path_observed", "model_only_GetObjectField", "model_only_GetBooleanField")], (events, state, trace[-5:])
    assert terminal, (state, trace[-8:])
    assert not error, (error, terminal, trace[-5:])
    if follow_next_handler:
        assert terminal[0].get('boundary') == 'after_pending_native_handler_before_next_fetch', (terminal, trace[-14:])
    elif follow_branch_offset:
        assert terminal[0].get('boundary') == 'native_conditional_destination_resolved', (terminal, trace[-14:])
    elif follow_boolean_control:
        assert terminal[0].get('boundary') == 'native_control_split_from_explicit_boolean_model', (terminal, trace[-14:])
    elif target_primitive_boundary:
        expected_boundary = ('before_unexecuted_GetBooleanField' if target_boolean_result is None
                             else 'before_next_stream_fetch_after_synthetic_boolean_store')
        assert terminal[0].get('boundary') == expected_boundary, (terminal, trace[-14:])
    result = {"status": "PREFIX_ONLY", "vmInterpret_entry": "0x1282e8",
              "original_apk_sha256": APK_SHA, "original_vm_library_sha256": VM_SHA,
              "original_instruction_records": len(trace), "original_target_trace": trace,
              "bound_original_definition_plus_model_only_inputs": manifest,
              "model_only_events": events,
              "terminal_before_unexecuted_callback_or_return": terminal, "final_state": state,
              "android_object_lifecycles_verified": False,
              "complete_method_or_native_java_body_recovered": False,
              "original_Dalvik_bodies_recovered": "0/1412"}
    if target_boolean_result is not None:
        if follow_next_handler:
            output = f"target-handler-{target_boolean_result}.json"
        elif follow_branch_offset:
            output = f"target-branch-{target_boolean_result}.json"
        elif follow_boolean_control:
            output = f"target-follow-boolean-{target_boolean_result}.json"
        else:
            output = f"target-boolean-{target_boolean_result}.json"
    elif target_primitive_boundary:
        output = "target-primitive-boundary.json"
    elif target_getter_boundary:
        output = "target-get-boundary.json"
    elif target_id_boundary:
        output = "target-field-metadata.json"
    elif target_findclass_boundary:
        output = "target-findclass.json"
    elif target_frame:
        output = "target-local-prefix.json" if local_ref_model else "target-native-prefix.json"
    elif class_lookup_model:
        output = "nested-lookup.json"
    else:
        output = "nested-localrefs.json" if local_ref_model else "nested-prefix.json"
    (HERE / output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("NESTED_REAL_VMINTERPRET_PREFIX", len(trace), "instructions")
    print("TERMINAL", terminal)
    print("FINAL", state)
    print("NO_ANDROID_CALL_IMPLIED; callbacks and complete Java/native method recovery remain unproven")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target-frame", action="store_true",
                        help="Use explicitly modeled 26-register frame for the verified stream at 0xad0e6")
    parser.add_argument("--model-local-refs", action="store_true",
                        help="Opt-in alias returns for NewLocalRef on known opaque arguments only")
    parser.add_argument("--model-class-lookup", action="store_true",
                        help="Explicit non-Android FindClass sentinel; continue to stop before method lookup")
    parser.add_argument("--target-findclass-boundary", action="store_true",
                        help="Continue the conditional local-ref prefix exactly to the next FindClass boundary; no class return")
    parser.add_argument("--target-id-boundary", action="store_true",
                        help="Stop at field lookup after explicit opaque class return; never create a field ID")
    parser.add_argument("--target-getter-boundary", action="store_true",
                        help="Stop before GetObjectField using only an exact-metadata opaque GetFieldID model and no-op class-sentinel DeleteLocalRef")
    parser.add_argument("--target-primitive-boundary", action="store_true",
                        help="Stop before GetBooleanField using explicit opaque prior object value and separately checked metadata; no boolean result model")
    parser.add_argument("--target-boolean-result", type=int, choices=[0,1], default=None,
                        help="Explicitly hypothetical Boolean get return; stop after original native result store, before next stream fetch")
    parser.add_argument("--follow-boolean-control", action="store_true",
                        help="With --target-boolean-result, execute literal v1,#2 and stop at that input's native zero/nonzero control split")
    parser.add_argument("--follow-branch-offset", action="store_true",
                        help="With --follow-boolean-control, stop before the conditional destination dispatch after genuine relative/fallthrough pointer calculation")
    parser.add_argument("--follow-next-handler", action="store_true",
                        help="With --follow-branch-offset, execute the resolved pending native handler and stop before its next stream fetch")
    arguments = parser.parse_args()
    main(arguments.model_local_refs, arguments.model_class_lookup, arguments.target_frame,
         arguments.target_findclass_boundary, arguments.target_id_boundary, arguments.target_getter_boundary,
         arguments.target_primitive_boundary, arguments.target_boolean_result, arguments.follow_boolean_control,
         arguments.follow_branch_offset, arguments.follow_next_handler)
