"""Target-only static proof for the first two reachable NMM stream units.

Reads the verified official APK and writes only in research/vm-entry-path.
No Android process, game, ADB, or Android linker is used. Runtime addresses are
not observed; RVAs are link-time virtual addresses in the uncompressed ELF.
"""
from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path
import platform
import struct
import zipfile

import capstone
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
import elftools
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parent
APK = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")
APK_SHA256 = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
LIBRARY = "lib/arm64-v8a/libcrashlytics-tranpoline.so"
ELF_SHA256 = "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
STREAM_SHA256 = "7a61a023876d6ee6ad2bf0ba9601c37b8bc911e9476f2121fe25ed03984c074c"
STREAM = 0x91D1A
STREAM_UNITS = 28
DISPATCH = 0x152EF8
RESOLVER = 0x152EC8
VM_ENTRY_AFTER_PROLOGUE = 0x128324


def hx(value: int) -> str:
    return hex(value)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    assert ROOT.name == "vm-entry-path" and ROOT.parent.name == "research"
    apk_bytes = APK.read_bytes()
    assert sha(apk_bytes) == APK_SHA256
    with zipfile.ZipFile(APK) as archive:
        info = archive.getinfo(LIBRARY)
        raw = archive.read(LIBRARY)
    assert len(raw) == 1_403_544 and sha(raw) == ELF_SHA256
    elf = ELFFile(BytesIO(raw))
    assert elf.elfclass == 64 and elf.little_endian and elf.header.e_machine == "EM_AARCH64"
    segments = [s for s in elf.iter_segments() if s.header.p_type == "PT_LOAD"]

    def file_offset(rva: int) -> int:
        matches = [s for s in segments if s.header.p_vaddr <= rva < s.header.p_vaddr + s.header.p_filesz]
        assert len(matches) == 1, (hx(rva), len(matches))
        s = matches[0]
        return rva - s.header.p_vaddr + s.header.p_offset

    def at(rva: int, size: int) -> bytes:
        assert size > 0
        offset = file_offset(rva)
        assert file_offset(rva + size - 1) == offset + size - 1
        assert 0 <= offset and offset + size <= len(raw)
        return raw[offset:offset + size]

    def u16(rva: int) -> int:
        return struct.unpack("<H", at(rva, 2))[0]

    def u32(rva: int) -> int:
        return struct.unpack("<I", at(rva, 4))[0]

    relative = {
        r.entry.r_offset: r for r in elf.get_section_by_name(".rela.dyn").iter_relocations()
        if r.entry.r_info_type == 1027  # R_AARCH64_RELATIVE
    }
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)

    def decode(rva: int, size: int) -> list[dict]:
        result = []
        for insn in md.disasm(at(rva, size), rva):
            assert insn.size == 4
            result.append({
                "rva": hx(insn.address),
                "file_offset": hx(file_offset(insn.address)),
                "bytes_hex": insn.bytes.hex(),
                "text": f"{insn.mnemonic} {insn.op_str}".rstrip(),
            })
        assert len(result) == size // 4
        return result

    def exact(rva: int, expected: str) -> None:
        one = decode(rva, 4)
        assert one[0]["text"] == expected, (hx(rva), one[0]["text"], expected)

    def relocated(rva: int) -> int:
        assert rva in relative, hx(rva)
        return relative[rva].entry.r_addend

    stream = at(STREAM, STREAM_UNITS * 2)
    assert sha(stream) == STREAM_SHA256
    prior_stream = ROOT.parent / "vm-semantics" / "target-method-stream.bin"
    assert prior_stream.is_file() and prior_stream.read_bytes() == stream
    units = list(struct.unpack("<28H", stream))
    assert units[:4] == [0x2007, 0x0072, 0x0285, 0x0107]

    # Directly re-establish the actual initial regs[0]/reg_flags[0] values in
    # the already validated wrapper instead of relying on obfuscated names.
    expected_wrapper = {
        0x10D4B8: "str wzr, [sp, #0x28]",
        0x10D4BC: "strb w10, [sp, #0x2a]",
        0x10D4C0: "strb w10, [sp, #0x2c]",
        0x10D4D4: "stp xzr, xzr, [sp, #0x30]",
        0x10D4D8: "str x8, [sp]",
        0x10D4DC: "str w9, [sp, #8]",
        0x10D4E0: "stp x11, x10, [sp, #0x10]",
        0x10D4E4: "str xzr, [sp, #0x20]",
        0x128324: "ldp x28, x20, [x1, #0x10]",
        0x128328: "ldr x27, [x1]",
        0x12835C: "ldrh w23, [x27]",
        0x128360: "and x8, x23, #0xff",
        0x128364: "ldr x8, [x24, x8, lsl #3]",
        0x128368: "br x8",
    }
    for rva, text in expected_wrapper.items():
        exact(rva, text)

    unit0 = units[0]
    index0 = unit0 & 0xFF
    assert index0 == 0x07
    slot0 = DISPATCH + index0 * 8
    handler0 = relocated(slot0)
    assert handler0 == 0x1286D4
    expected_first = {
        0x1286D4: "ubfx x21, x23, #8, #4",
        0x1286D8: "ldrb w8, [x20, x21]",
        0x1286DC: "cbz w8, #0x1286f0",
        0x1286E0: "ldr x8, [x26]",
        0x1286E4: "ldr x1, [x28, x21, lsl #3]",
        0x1286E8: "mov x0, x19",
        0x1286EC: "blr x8",
        0x1286F0: "sbfx w8, w23, #0xc, #4",
        0x1286F4: "mov w8, w8",
        0x1286F8: "b #0x128470",
        0x128470: "str x8, [x28, x21, lsl #3]",
        0x128474: "strb wzr, [x20, x21]",
        0x128478: "ldrh w23, [x27, #2]!",
        0x12847C: "and x8, x23, #0xff",
        0x128480: "ldr x8, [x24, x8, lsl #3]",
        0x128484: "br x8",
    }
    for rva, text in expected_first.items():
        exact(rva, text)
    destination0 = (unit0 >> 8) & 0xF
    immediate4 = (unit0 >> 12) & 0xF
    signed4 = immediate4 - 16 if immediate4 & 8 else immediate4
    # The target's sbfx w8 is 32-bit. mov w8,w8 then zeroes x8[63:32].
    value32 = signed4 & 0xFFFFFFFF
    value64 = value32  # exact for this unit; also records the target width rule
    assert destination0 == 0 and signed4 == 2 and value64 == 2

    unit1 = units[1]
    index1 = unit1 & 0xFF
    assert index1 == 0x72
    slot1 = DISPATCH + index1 * 8
    handler1 = relocated(slot1)
    assert handler1 == 0x128BF0
    expected_second = {
        0x128BF0: "ubfx x8, x23, #0xc, #0x14",
        0x128BF4: "ldr x24, [x28, w8, uxtw #3]",
        0x128BF8: "tbnz w24, #0x1f, #0x128c90",
        0x128BFC: "ldr x8, [sp, #0x48]",
        0x128C00: "ldrh w1, [x27, #2]",
        0x128C04: "mov x0, x19",
        0x128C08: "ldr x8, [x8]",
        0x128C0C: "blr x8",
        0x128C10: "cbz x0, #0x12acec",
        0x128C18: "ldrb w8, [x1, #1]!",
        0x128C1C: "sub w8, w8, #0x42",
        0x128C20: "cmp w8, #0x19",
        0x128C24: "b.hi #0x128cc4",
        0x128C28: "adrp x9, #0xdb000",
        0x128C2C: "add x9, x9, #0xe06",
        0x128C30: "adr x10, #0x128c40",
        0x128C34: "ldrb w11, [x9, x8]",
        0x128C38: "add x10, x10, x11, lsl #2",
        0x128C3C: "br x10",
        0x128C40: "ldr x8, [sp, #0x48]",
        0x128C44: "mov x0, x19",
        0x128C48: "ldr x8, [x8, #0x10]",
        0x128C4C: "blr x8",
        0x128C50: "cbz x0, #0x12acec",
        0x128C54: "ldr x8, [sp, #0x58]",
        0x128C58: "mov x25, x0",
        0x128C5C: "ldr x8, [x8, #0xe0]",
        0x128C60: "mov x0, x19",
        0x128C64: "mov w1, w24",
        0x128C68: "mov x2, x25",
        0x128C6C: "mov x3, xzr",
        0x128C70: "blr x8",
        0x128C74: "ldr x8, [x19]",
        0x128C78: "mov x24, x0",
        0x128C7C: "ldr x8, [x8, #0xb8]",
        0x128C80: "mov x0, x19",
        0x128C84: "mov x1, x25",
        0x128C88: "blr x8",
        0x128C8C: "b #0x128d18",
        0x128D18: "cbz x24, #0x12acec",
        0x128D1C: "ubfx x21, x23, #8, #4",
        0x128D20: "ldrb w8, [x20, x21]",
        0x128D24: "cbnz w8, #0x12855c",
        0x128D28: "b #0x12856c",
        0x12856C: "mov w8, #1",
        0x128570: "str x24, [x28, x21, lsl #3]",
        0x128574: "strb w8, [x20, x21]",
        0x128578: "b #0x129328",
        0x129330: "ldrh w23, [x27, #4]!",
        0x129334: "and x8, x23, #0xff",
        0x129338: "ldr x8, [x24, x8, lsl #3]",
        0x12933C: "br x8",
    }
    for rva, text in expected_second.items():
        exact(rva, text)
    source_register = (unit1 >> 12) & 0xF
    destination1 = (unit1 >> 8) & 0xF
    assert source_register == 0 and destination1 == 0
    operand1 = u16(STREAM + 2 * 2)
    assert operand1 == 0x0285

    # resolver[0] consists solely of two static u32 table lookups and an add.
    expected_resolver0 = {
        0x127BD8: "adrp x8, #0x84000",
        0x127BDC: "add x8, x8, #0xa04",
        0x127BE0: "ldr w8, [x8, w1, uxtw #2]",
        0x127BE4: "adrp x9, #0x81000",
        0x127BE8: "add x9, x9, #0x88",
        0x127BEC: "ldr w8, [x9, x8, lsl #2]",
        0x127BF0: "adrp x9, #0x6c000",
        0x127BF4: "add x9, x9, #0x6f4",
        0x127BF8: "add x0, x9, x8",
        0x127BFC: "ret",
    }
    for rva, text in expected_resolver0.items():
        exact(rva, text)
    assert relocated(RESOLVER) == 0x127BD8
    lookup1_rva = 0x84A04 + operand1 * 4
    lookup1 = u32(lookup1_rva)
    lookup2_rva = 0x81088 + lookup1 * 4
    lookup2 = u32(lookup2_rva)
    descriptor_rva = 0x6C6F4 + lookup2
    descriptor_with_nul = at(descriptor_rva, 256).split(b"\0", 1)[0] + b"\0"
    descriptor = descriptor_with_nul[:-1]
    assert descriptor == b"[Ljava/lang/Object;"
    assert lookup1 == 0x3BC and lookup2 == 0x57F5 and descriptor_rva == 0x71EE9
    discriminator = descriptor[1]
    jump_index = discriminator - 0x42
    assert 0 <= jump_index <= 0x19
    jump_table_rva = 0xDBE06
    jump_table = at(jump_table_rva, 26)
    jump_target = 0x128C40 + jump_table[jump_index] * 4
    assert discriminator == ord("L") and jump_index == 10 and jump_target == 0x128C40
    assert relocated(RESOLVER + 0x10) == 0x127DA4

    # The target class resolver first consults getCacheClass. Its L-prefixed
    # fallback derives this bounded string and selects JNI vtable slot +0x30.
    expected_class_resolver = {
        0x127DC0: "mov x20, x1",
        0x127DC4: "mov x19, x0",
        0x127DCC: "bl #0x14c200",
        0x127DD0: "cbz x0, #0x127dfc",
        0x127DE0: "ldr x8, [x8, #0xc8]",
        0x127DE4: "blr x8",
        0x127DFC: "ldrb w8, [x20]",
        0x127E00: "cmp w8, #0x4c",
        0x127E04: "b.ne #0x127e74",
        0x127E10: "sub x21, x0, #2",
        0x127E14: "add x1, x20, #1",
        0x127E2C: "strb wzr, [x20, x21]",
        0x127E3C: "ldr x8, [x8, #0x30]",
        0x127E40: "blr x8",
        0x127ED0: "mov x0, x21",
        0x127EE4: "ret",
    }
    for rva, text in expected_class_resolver.items():
        exact(rva, text)
    class_descriptor = descriptor[1:]
    assert class_descriptor == b"Ljava/lang/Object;"
    fallback_class_name = class_descriptor[1:-1]
    assert fallback_class_name == b"java/lang/Object"

    # getJNIWrapper itself returns this target global; all dynamic relocations
    # are still only ELF proofs, not observations of Android loader writes.
    for rva, text in {
        0x12F754: "adrp x0, #0x153000",
        0x12F758: "add x0, x0, #0x6f8",
        0x12F75C: "ret",
        0x12F8B0: "ldr x8, [x0]",
        0x12F8B4: "ldr x4, [x8, #0x560]",
        0x12F8B8: "br x4",
        0x12F8D4: "ldr x8, [x0]",
        0x12F8D8: "ldr x2, [x8, #0xb8]",
        0x12F8DC: "br x2",
    }.items():
        exact(rva, text)
    wrapper_global = 0x1536F8
    assert relocated(wrapper_global + 0xE0) == 0x12F8B0
    assert relocated(wrapper_global + 0xF8) == 0x12F8D4
    next_handler = relocated(DISPATCH + (units[3] & 0xFF) * 8)
    assert next_handler == handler0

    ranges = [
        ("wrapper_initial_context", 0x10D4B4, 0x34),
        ("interpreter_entry_and_dispatch", VM_ENTRY_AFTER_PROLOGUE, 0x48),
        ("first_unit_handler", handler0, 0x28),
        ("first_unit_shared_store_and_advance", 0x128470, 0x18),
        ("next_unit_handler", handler1, 0x148),
        ("next_unit_success_store", 0x12856C, 0x10),
        ("next_unit_advance", 0x129328, 0x18),
        ("static_descriptor_resolver", 0x127BD8, 0x28),
        ("class_resolver_with_jni_dependencies", 0x127DA4, 0x148),
        ("global_array_allocation_thunk", 0x12F8B0, 0x0C),
        ("global_local_reference_cleanup_thunk", 0x12F8D4, 0x0C),
        ("get_jni_wrapper_target", 0x12F754, 0x0C),
    ]
    decoded_ranges = []
    text_lines = []
    for name, rva, size in ranges:
        instructions = decode(rva, size)
        decoded_ranges.append({"name": name, "rva": hx(rva), "size": hx(size), "instructions": instructions})
        text_lines.append(f"[{name}] RVA {hx(rva)}..{hx(rva + size)}")
        text_lines.extend(
            f"{i['rva']} (file {i['file_offset']}): {i['bytes_hex']}  {i['text']}" for i in instructions
        )
        text_lines.append("")
    (ROOT / "entry-handlers-aarch64.txt").write_text("\n".join(text_lines), encoding="utf-8")

    result = {
        "scope": "actual stream entry unit and one bounded reachable next-unit edge",
        "input": {
            "apk_path": str(APK), "apk_sha256": sha(apk_bytes),
            "zip_member": LIBRARY, "elf_sha256": sha(raw), "elf_length": len(raw),
            "zip_member_crc32": hx(info.CRC),
            "stream_rva": hx(STREAM), "stream_file_offset": hx(file_offset(STREAM)),
            "stream_sha256": sha(stream), "stream_bytes_hex": stream.hex(),
            "analysis_tool": Path(__file__).name,
            "analysis_tool_sha256": sha(Path(__file__).read_bytes()),
            "python": platform.python_version(), "capstone": capstone.__version__,
            "pyelftools": elftools.__version__,
        },
        "address_convention": {
            "rva": "ELF link-time virtual address",
            "file_offset": "offset in the uncompressed ZIP member, mapped independently through PT_LOAD",
            "runtime_virtual_address": "not observed",
            "relocations": "RELA addends proven statically; Android loader writes not observed",
        },
        "first_unit": {
            "stream_unit_index": 0, "pc_rva": hx(STREAM), "encoded": hx(unit0),
            "dispatch_index": hx(index0), "dispatch_slot_rva": hx(slot0),
            "dispatch_slot_file_offset": hx(file_offset(slot0)),
            "dispatch_slot_raw_file_hex": at(slot0, 8).hex(),
            "handler_rva": hx(handler0), "handler_file_offset": hx(file_offset(handler0)),
            "destination_register": destination0, "signed_high_nibble": signed4,
            "initial_reg0_bits": "0", "initial_reg_flag0": 0,
            "old_reg0_release_branch_taken_on_actual_initial_entry": False,
            "conditional_old_reg0_path": "if a destination flag is nonzero, call x26[0] with old 64-bit register value; not taken here",
            "written_reg0_bits64": hx(value64),
            "written_reg_flag0": 0,
            "width_rule": "sbfx w8,w23,#12,#4 then mov w8,w8; for 0x2007 the stored full x8 is exactly 2",
            "input_registers_read_before_write": [],
            "pc_advance_bytes": 2, "pc_after_rva": hx(STREAM + 2),
            "next_unit_index": 1, "next_encoded": hx(units[1]),
        },
        "next_unit": {
            "stream_unit_index": 1, "pc_rva": hx(STREAM + 2), "encoded": hx(unit1),
            "dispatch_index": hx(index1), "dispatch_slot_rva": hx(slot1),
            "dispatch_slot_file_offset": hx(file_offset(slot1)),
            "dispatch_slot_raw_file_hex": at(slot1, 8).hex(), "handler_rva": hx(handler1),
            "source_register": source_register, "source_low32_after_first_unit": 2,
            "source_bit31_test": False, "destination_register": destination1,
            "operand_unit_index": 2, "operand_pc_rva": hx(STREAM + 4),
            "operand_encoded": hx(operand1), "operand_is_dispatched_as_an_instruction": False,
            "resolver_table_rva": hx(RESOLVER), "resolver0_slot_rva": hx(RESOLVER),
            "resolver0_slot_file_offset": hx(file_offset(RESOLVER)),
            "resolver0_slot_raw_file_hex": at(RESOLVER, 8).hex(),
            "resolver0_rva": hx(relocated(RESOLVER)),
            "resolver0_input": {"x0": "native JNIEnv pointer, ignored by resolver0's target instructions", "w1": hx(operand1)},
            "resolver0_lookup": {
                "table1_rva": hx(lookup1_rva), "table1_file_offset": hx(file_offset(lookup1_rva)),
                "table1_value": hx(lookup1), "table2_rva": hx(lookup2_rva),
                "table2_file_offset": hx(file_offset(lookup2_rva)), "table2_offset": hx(lookup2),
                "returned_rva": hx(descriptor_rva), "returned_file_offset": hx(file_offset(descriptor_rva)),
                "returned_bytes_32_hex": at(descriptor_rva, 32).hex(),
                "nul_terminated_ascii": descriptor.decode("ascii"),
            },
            "descriptor_dispatch": {
                "discriminator_ascii": chr(discriminator), "jump_index": jump_index,
                "jump_table_rva": hx(jump_table_rva), "jump_table_file_offset": hx(file_offset(jump_table_rva)),
                "jump_table_26_bytes_hex": jump_table.hex(), "jump_target_rva": hx(jump_target),
            },
            "class_resolution": {
                "resolver_slot_rva": hx(RESOLVER + 0x10), "resolver_rva": hx(0x127DA4),
                "input_pointer_rva": hx(descriptor_rva + 1), "input_ascii": class_descriptor.decode("ascii"),
                "getCacheClass_called_first": True,
                "cached_nonzero_path_jni_vtable_offset": hx(0xC8),
                "L_fallback_derived_ascii": fallback_class_name.decode("ascii"),
                "L_fallback_jni_vtable_offset": hx(0x30),
                "runtime_return": "UNKNOWN: cache/JNIEnv state was not available or modeled as real",
                "null_branch_rva": hx(0x12ACEC),
            },
            "allocation_edge_after_nonnull_class": {
                "getJNIWrapper_rva": hx(0x12F754), "returned_global_rva": hx(wrapper_global),
                "global_slot_rva": hx(wrapper_global + 0xE0), "thunk_rva": hx(0x12F8B0),
                "jni_vtable_offset": hx(0x560), "jni_vtable_index": 172,
                "standard_jni_abi_name": "NewObjectArray (ABI identification only, not observed behavior)",
                "arguments": {"x0": "native JNIEnv pointer", "w1": "2", "x2": "class resolver result", "x3": "0"},
                "runtime_return": "UNKNOWN until supplied by JNI",
                "class_cleanup_jni_vtable_offset": hx(0xB8),
                "standard_jni_cleanup_abi_name": "DeleteLocalRef (ABI identification only)",
                "null_allocation_branch_rva": hx(0x12ACEC),
            },
            "bounded_success_edge_only": {
                "preconditions": ["nonnull class resolver result", "nonnull allocation result", "modeled cleanup returns"],
                "written_reg0": "full 64-bit allocation result", "written_reg_flag0": 1,
                "pc_advance_bytes_from_unit1": 4, "next_unit_index": 3,
                "next_pc_rva": hx(STREAM + 6), "next_encoded": hx(units[3]),
                "next_handler_rva": hx(next_handler),
                "unit2_handler_rva_not_entered_on_this_prefix": hx(relocated(DISPATCH + (units[2] & 0xFF) * 8)),
            },
            "unresolved_failure_edges": {
                "negative_or_bit31_length_case_not_selected": "actual first unit produced 2",
                "null_class": "branches to 0x12acec; subsequent external/runtime behavior not reconstructed",
                "null_allocation": "branches to 0x12acec; subsequent external/runtime behavior not reconstructed",
                "common_block_behavior": "not claimed",
            },
        },
        "limits": {
            "original_dalvik_body_recovered": False,
            "generic_opcode_name_assigned": False,
            "all_28_units_decoded": False,
            "android_jni_or_game_behavior_observed": False,
            "adb_or_game_used": False,
            "whole_stream_reachability_proved": False,
        },
        "decoded_ranges": decoded_ranges,
    }
    (ROOT / "entry-static.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "first_unit": result["first_unit"],
        "next_unit_summary": {
            "encoded": hx(unit1), "handler_rva": hx(handler1), "operand": hx(operand1),
            "resolved_descriptor": descriptor.decode("ascii"), "jump_target_rva": hx(jump_target),
            "next_success_unit_index": 3, "next_success_encoded": hx(units[3]),
        },
        "android_jni_or_game_behavior_observed": False,
    }, indent=2))
    print("ENTRY_STATIC_ASSERTIONS_PASSED", True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
