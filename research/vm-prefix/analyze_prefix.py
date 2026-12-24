"""Bounded static proof for NMM units 3 and 4 of one 56-byte stream.

The accepted entry cases remain external-result models, not runtime evidence.
This analyzer reads the official APK and writes only beside this script. RVAs
are ELF link-time virtual addresses; file offsets are independently mapped via
PT_LOAD. It stops before resolver 3 reads a file-unbacked runtime cache field.
"""
from __future__ import annotations

import hashlib
from io import BytesIO
import json
from pathlib import Path
import platform
import struct
import zipfile

import capstone
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
import elftools
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parent.parent
APK = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")
APK_SHA256 = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
LIBRARY = "lib/arm64-v8a/libcrashlytics-tranpoline.so"
ELF_SHA256 = "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
STREAM_SHA256 = "7a61a023876d6ee6ad2bf0ba9601c37b8bc911e9476f2121fe25ed03984c074c"
STREAM = 0x91D1A
DISPATCH = 0x152EF8
RESOLVER = 0x152EC8
ENTRY_STATIC = ROOT.parent / "vm-entry-path" / "entry-static.json"
ENTRY_EMULATION = ROOT.parent / "vm-entry-path" / "entry-emulation.json"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hx(value: int) -> str:
    return hex(value)


def main() -> int:
    assert ROOT.name == "vm-prefix" and ROOT.parent.name == "research"
    apk_bytes = APK.read_bytes()
    assert sha(apk_bytes) == APK_SHA256
    with zipfile.ZipFile(APK) as archive:
        info = archive.getinfo(LIBRARY)
        raw = archive.read(LIBRARY)
    assert len(raw) == 1_403_544 and sha(raw) == ELF_SHA256
    elf = ELFFile(BytesIO(raw))
    assert elf.elfclass == 64 and elf.little_endian and elf.header.e_machine == "EM_AARCH64"
    segments = [segment for segment in elf.iter_segments() if segment.header.p_type == "PT_LOAD"]
    assert len(segments) == 3

    def file_offset(rva: int) -> int:
        matches = [s for s in segments
                   if s.header.p_vaddr <= rva < s.header.p_vaddr + s.header.p_filesz]
        assert len(matches) == 1, (hx(rva), len(matches))
        segment = matches[0]
        return rva - segment.header.p_vaddr + segment.header.p_offset

    def at(rva: int, size: int) -> bytes:
        assert size > 0
        offset = file_offset(rva)
        assert file_offset(rva + size - 1) == offset + size - 1
        return raw[offset:offset + size]

    def u16(rva: int) -> int:
        return struct.unpack("<H", at(rva, 2))[0]

    relative = {
        entry.entry.r_offset: entry
        for entry in elf.get_section_by_name(".rela.dyn").iter_relocations()
        if entry.entry.r_info_type == 1027  # R_AARCH64_RELATIVE
    }

    def relocated(rva: int) -> int:
        assert rva in relative, hx(rva)
        return relative[rva].entry.r_addend

    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)

    def decode(rva: int, size: int) -> list[dict]:
        result = []
        for instruction in md.disasm(at(rva, size), rva):
            assert instruction.size == 4
            result.append({
                "rva": hx(instruction.address),
                "file_offset": hx(file_offset(instruction.address)),
                "bytes_hex": instruction.bytes.hex(),
                "text": f"{instruction.mnemonic} {instruction.op_str}".rstrip(),
            })
        assert len(result) == size // 4
        return result

    def exact(rva: int, expected: str) -> None:
        actual = decode(rva, 4)[0]["text"]
        assert actual == expected, (hx(rva), actual, expected)

    def memory_mapping(rva: int, size: int) -> dict:
        matches = [s for s in segments
                   if s.header.p_vaddr <= rva
                   and rva + size <= s.header.p_vaddr + s.header.p_memsz]
        assert len(matches) == 1, (hx(rva), len(matches))
        segment = matches[0]
        header = segment.header
        file_backed = rva >= header.p_vaddr and rva + size <= header.p_vaddr + header.p_filesz
        return {
            "rva": hx(rva), "size": hx(size),
            "segment_vaddr": hx(header.p_vaddr),
            "segment_file_offset": hx(header.p_offset),
            "segment_filesz": hx(header.p_filesz),
            "segment_memsz": hx(header.p_memsz),
            "filesz_end_rva": hx(header.p_vaddr + header.p_filesz),
            "memsz_end_rva": hx(header.p_vaddr + header.p_memsz),
            "file_backed": file_backed,
            "file_offset": hx(file_offset(rva)) if file_backed else None,
            "zero_fill_only_in_fresh_elf_image": not file_backed,
            "runtime_bytes": "UNKNOWN" if not file_backed else at(rva, size).hex(),
        }

    stream = at(STREAM, 56)
    assert sha(stream) == STREAM_SHA256
    units = list(struct.unpack("<28H", stream))
    assert units[:7] == [0x2007, 0x0072, 0x0285, 0x0107, 0x109C, 0x06C5, 0x0003]
    assert units[-1] == 0x03B3

    # Pin the accepted predecessor evidence and independently match its stream
    # and unit-3 prediction to this APK extraction.
    accepted_static_bytes = ENTRY_STATIC.read_bytes()
    accepted_emulation_bytes = ENTRY_EMULATION.read_bytes()
    accepted_static = json.loads(accepted_static_bytes)
    accepted_emulation = json.loads(accepted_emulation_bytes)
    assert accepted_static["input"]["apk_sha256"] == APK_SHA256
    assert accepted_static["input"]["elf_sha256"] == ELF_SHA256
    assert accepted_static["input"]["stream_bytes_hex"] == stream.hex()
    assert accepted_static["input"]["stream_sha256"] == STREAM_SHA256
    accepted_success = accepted_static["next_unit"]["bounded_success_edge_only"]
    assert accepted_success["next_unit_index"] == 3
    assert accepted_success["next_pc_rva"] == hx(STREAM + 3 * 2)
    assert accepted_success["next_encoded"] == hx(units[3])
    accepted_cases = {case["mode"]: case for case in accepted_emulation["cases"]}
    assert len(accepted_cases) == 4
    accepted_success_case = accepted_cases["synthetic_success"]
    assert accepted_success_case["final_state"]["pc_rva"] == hx(relocated(DISPATCH + 7 * 8))
    assert accepted_success_case["final_state"]["vm_instruction_pointer_rva"] == hx(STREAM + 6)
    assert accepted_success_case["final_state"]["encoded_unit_w23"] == hx(units[3])

    # Wrapper/interpreter facts needed to distinguish real initial register 1
    # state from synthetic array allocation state.
    for rva, expected in {
        0x10D4B8: "str wzr, [sp, #0x28]",
        0x10D4BC: "strb w10, [sp, #0x2a]",
        0x10D4C0: "strb w10, [sp, #0x2c]",
        0x10D4D4: "stp xzr, xzr, [sp, #0x30]",
        0x10D4E4: "str xzr, [sp, #0x20]",
        0x128324: "ldp x28, x20, [x1, #0x10]",
        0x128328: "ldr x27, [x1]",
        0x12833C: "stp x8, x21, [sp, #0x40]",
        0x12835C: "ldrh w23, [x27]",
        0x128360: "and x8, x23, #0xff",
        0x128364: "ldr x8, [x24, x8, lsl #3]",
        0x128368: "br x8",
    }.items():
        exact(rva, expected)

    unit3 = units[3]
    slot3 = DISPATCH + (unit3 & 0xFF) * 8
    handler3 = relocated(slot3)
    assert handler3 == 0x1286D4
    expected_immediate_handler = {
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
    for rva, expected in expected_immediate_handler.items():
        exact(rva, expected)
    destination3 = (unit3 >> 8) & 0xF
    signed4 = (unit3 >> 12) & 0xF
    if signed4 & 8:
        signed4 -= 16
    value64 = signed4 & 0xFFFFFFFF  # sbfx w8 followed by mov w8,w8
    assert destination3 == 1 and signed4 == 0 and value64 == 0
    unit4 = units[4]
    slot4 = DISPATCH + (unit4 & 0xFF) * 8
    handler4 = relocated(slot4)
    assert handler4 == 0x12C880

    expected_unit4_entry = {
        0x12C880: "str wzr, [sp, #0x3c]",
        0x12C884: "ldr x8, [sp, #0x48]",
        0x12C888: "ldrh w1, [x27, #2]",
        0x12C88C: "ldrh w22, [x27, #4]",
        0x12C890: "mov w2, #1",
        0x12C894: "ldr x8, [x8, #0x18]",
        0x12C898: "mov x0, x19",
        0x12C89C: "blr x8",
        0x12C8A0: "cbz x0, #0x12acec",
        0x12C8A4: "ldr x26, [x0, #8]",
        0x12C8A8: "mov x24, x0",
        0x12C8AC: "ubfx x23, x23, #8, #0x18",
        0x12C8B0: "ldrb w21, [x26], #1",
    }
    for rva, expected in expected_unit4_entry.items():
        exact(rva, expected)
    operand5 = u16(STREAM + 5 * 2)
    operand6 = u16(STREAM + 6 * 2)
    assert operand5 == 0x06C5 and operand6 == 0x0003
    resolver3_slot = RESOLVER + 0x18
    resolver3 = relocated(resolver3_slot)
    assert resolver3 == 0x127EEC

    expected_resolver3 = {
        0x127EEC: "stp x29, x30, [sp, #-0x60]!",
        0x127F04: "mov x29, sp",
        0x127F08: "adrp x25, #0x171000",
        0x127F0C: "add x25, x25, #0x2a8",
        0x127F10: "mov w8, #0x18",
        0x127F14: "umaddl x20, w1, w8, x25",
        0x127F18: "mov x24, x20",
        0x127F1C: "ldr x8, [x24, #0x10]!",
        0x127F20: "cbnz x8, #0x12806c",
        0x127F24: "adrp x8, #0x87000",
        0x127F28: "mov w28, w1",
        0x127F2C: "add x8, x8, #0xf64",
        0x127F30: "add x27, x8, x28, lsl #4",
        0x127F34: "ldrh w26, [x27]",
        0x127F50: "ldr x9, [x9, #0x30]",
        0x127F68: "mov x1, x23",
        0x127F70: "blr x9",
        0x127F74: "cbz x0, #0x127fd8",
        0x127FCC: "tbz w22, #0, #0x128000",
        0x127FD0: "ldr x8, [x8, #0x388]",
        0x128000: "ldr x8, [x8, #0x108]",
        0x128010: "blr x8",
        0x12802C: "cbz x22, #0x128038",
        0x128030: "str x22, [x24]",
        0x12806C: "mov x0, x20",
        0x128088: "ret",
    }
    for rva, expected in expected_resolver3.items():
        exact(rva, expected)

    cache_base_rva = 0x1712A8 + operand5 * 0x18
    cache_field_rva = cache_base_rva + 0x10
    assert cache_base_rva == 0x17B520 and cache_field_rva == 0x17B530
    cache_mapping = memory_mapping(cache_field_rva, 8)
    assert cache_mapping["file_backed"] is False
    assert cache_mapping["file_offset"] is None
    miss_metadata_rva = 0x87F64 + operand5 * 0x10
    miss_metadata_mapping = memory_mapping(miss_metadata_rva, 0x10)
    assert miss_metadata_rva == 0x8EBB4 and miss_metadata_mapping["file_backed"] is True
    assert miss_metadata_mapping["runtime_bytes"] == "1a0200003a0600006600000085000000"

    def slot_record(name: str, slot: int) -> dict:
        entry = relative[slot]
        return {
            "name": name, "slot_rva": hx(slot),
            "slot_file_offset": hx(file_offset(slot)),
            "raw_file_qword_hex": at(slot, 8).hex(),
            "relocation_type": "R_AARCH64_RELATIVE",
            "relocation_addend": hx(entry.entry.r_addend),
            "resolved_target_rva": hx(entry.entry.r_addend),
            "resolved_target_file_offset": hx(file_offset(entry.entry.r_addend)),
        }

    relocation_checks = [
        slot_record("unit3_dispatch_low_byte_0x07", slot3),
        slot_record("unit4_dispatch_low_byte_0x9c", slot4),
        slot_record("unit4_resolver_table_plus_0x18", resolver3_slot),
    ]
    raw_suffix = []
    for index in range(7, 28):
        rva = STREAM + index * 2
        raw_suffix.append({
            "stream_unit_index": index, "rva": hx(rva), "file_offset": hx(file_offset(rva)),
            "raw_little_endian_hex": at(rva, 2).hex(), "encoded": hx(units[index]),
            "dispatched_or_otherwise_consumed_on_this_proof": False,
            "semantics": "UNKNOWN",
        })

    ranges = [
        ("wrapper_initial_context", 0x10D4B4, 0x34),
        ("interpreter_entry_and_dispatch", 0x128324, 0x48),
        ("unit3_immediate_handler", handler3, 0x28),
        ("unit3_shared_store_and_advance", 0x128470, 0x18),
        ("unit4_entry_through_resolver_call", handler4, 0x20),
        ("unit4_unreached_result_consumer", 0x12C8A0, 0x14),
        ("resolver3_with_unreached_runtime_branches", resolver3, 0x1A0),
    ]
    decoded_ranges = []
    text_lines = []
    for name, rva, size in ranges:
        instructions = decode(rva, size)
        decoded_ranges.append({"name": name, "rva": hx(rva), "size": hx(size),
                               "instructions": instructions})
        text_lines.append(f"[{name}] RVA {hx(rva)}..{hx(rva + size)}")
        text_lines.extend(
            f"{i['rva']} (file {i['file_offset']}): {i['bytes_hex']}  {i['text']}"
            for i in instructions
        )
        text_lines.append("")
    (ROOT / "prefix-handlers-aarch64.txt").write_text("\n".join(text_lines), encoding="utf-8")

    result = {
        "scope": "accepted entry through unit 3 and unit 4 resolver-3 runtime-cache boundary",
        "parent_checkpoint": "d4626e55ee1cee393e6cdc2a65321105a0f74457",
        "input": {
            "apk_path": str(APK), "apk_sha256": sha(apk_bytes),
            "zip_member": LIBRARY, "elf_sha256": sha(raw), "elf_length": len(raw),
            "zip_member_crc32": hx(info.CRC),
            "stream_rva": hx(STREAM), "stream_file_offset": hx(file_offset(STREAM)),
            "stream_length": len(stream), "stream_sha256": sha(stream),
            "stream_bytes_hex": stream.hex(),
            "accepted_entry_static_path": str(ENTRY_STATIC),
            "accepted_entry_static_sha256": sha(accepted_static_bytes),
            "accepted_entry_emulation_path": str(ENTRY_EMULATION),
            "accepted_entry_emulation_sha256": sha(accepted_emulation_bytes),
            "analysis_tool": Path(__file__).name,
            "analysis_tool_sha256": sha(Path(__file__).read_bytes()),
            "python": platform.python_version(), "capstone": capstone.__version__,
            "pyelftools": elftools.__version__,
        },
        "address_convention": {
            "rva": "ELF link-time virtual address; Unicorn load base is modeled as zero",
            "file_offset": "offset in uncompressed ZIP member, independently mapped through PT_LOAD",
            "runtime_virtual_address": "not observed",
            "relocation": "RELA addend proof only; Android loader execution was not observed",
        },
        "pt_load_segments": [{
            "file_offset": hx(s.header.p_offset), "rva": hx(s.header.p_vaddr),
            "filesz": hx(s.header.p_filesz), "memsz": hx(s.header.p_memsz),
            "flags": s.header.p_flags,
        } for s in segments],
        "relocation_checks": relocation_checks,
        "unit3": {
            "stream_unit_index": 3, "pc_rva": hx(STREAM + 6),
            "pc_file_offset": hx(file_offset(STREAM + 6)), "encoded": hx(unit3),
            "dispatch_index": hx(unit3 & 0xFF), "handler_rva": hx(handler3),
            "handler_file_offset": hx(file_offset(handler3)),
            "destination_register": destination3, "signed_high_nibble": signed4,
            "initial_reg1_bits": "0x0", "initial_reg_flag1": 0,
            "old_reg1_release_branch_taken": False,
            "written_reg1_bits64": hx(value64), "written_reg_flag1": 0,
            "pc_advance_bytes": 2, "pc_after_rva": hx(STREAM + 8),
            "next_unit_index": 4, "next_encoded": hx(unit4),
            "other_registers_unchanged": True,
        },
        "unit4_to_boundary": {
            "stream_unit_index": 4, "pc_rva": hx(STREAM + 8),
            "pc_file_offset": hx(file_offset(STREAM + 8)), "encoded": hx(unit4),
            "dispatch_index": hx(unit4 & 0xFF), "handler_rva": hx(handler4),
            "handler_file_offset": hx(file_offset(handler4)),
            "operand_units": [
                {"stream_unit_index": 5, "rva": hx(STREAM + 10), "file_offset": hx(file_offset(STREAM + 10)),
                 "encoded": hx(operand5), "purpose": "w1 resolver input", "dispatched_as_instruction": False},
                {"stream_unit_index": 6, "rva": hx(STREAM + 12), "file_offset": hx(file_offset(STREAM + 12)),
                 "encoded": hx(operand6), "purpose": "w22 staging register; later use not reached",
                 "dispatched_as_instruction": False},
            ],
            "resolver_slot_rva": hx(resolver3_slot),
            "resolver_slot_file_offset": hx(file_offset(resolver3_slot)),
            "resolver_rva": hx(resolver3), "resolver_file_offset": hx(file_offset(resolver3)),
            "resolver_call_rva": "0x12c89c", "resolver_return_to_rva": "0x12c8a0",
            "resolver_arguments_at_entry": {
                "x0": "native JNIEnv stand-in pointer from x19; target content not observed",
                "w1": hx(operand5), "w2": "0x1", "w22_before_resolver_prologue": hx(operand6),
                "x3": "not set by unit 4 before this call; not claimed as an argument",
            },
            "vm_pc_at_resolver_entry_rva": hx(STREAM + 8),
            "unit4_pc_advance": "UNKNOWN: resolver and post-return consumer did not complete",
            "first_missing_runtime_state": {
                "reason": "24-byte cache entry +0x10 has no PT_LOAD file bytes; actual initialized/mutated process state unavailable",
                "resolver_pc_before_read_rva": "0x127f1c",
                "cache_entry_base_rva": hx(cache_base_rva),
                "cache_field_rva": hx(cache_field_rva),
                "cache_entry_stride": "0x18", "cache_base_formula": "0x1712a8 + 0x06c5 * 0x18",
                "mapping": cache_mapping,
                "cache_hit_target_if_nonzero": "0x12806c",
                "cache_miss_next_rva_if_zero": "0x127f24",
                "neither_branch_selected_as_runtime_fact": True,
            },
            "cache_miss_static_metadata_only": {
                "reachable_only_if_cache_field_is_zero": True,
                "metadata_rva": hx(miss_metadata_rva),
                "mapping": miss_metadata_mapping,
                "first_external_call_rva": "0x127f70",
                "jni_vtable_offset": "0x30",
                "standard_jni_abi_name": "FindClass (ABI identification only)",
                "runtime_return": "UNKNOWN; no cache-miss path was selected or emulated",
            },
            "unreached_resolver_result_consumers": {
                "null_test_rva": "0x12c8a0", "nonnull_signature_pointer_load_rva": "0x12c8a4",
                "post_return_bodies_and_pc_advance": "UNKNOWN at this checkpoint",
            },
        },
        "subsequent_raw_units_unresolved": raw_suffix,
        "limits": {
            "original_dalvik_body_recovered": False,
            "generic_dalvik_opcode_names_assigned": False,
            "unit3_verified_only_with_explicit_synthetic_nonnull_class_and_allocation_predecessor": True,
            "actual_android_class_or_allocation_return_observed": False,
            "resolver3_return_or_cache_value_modeled": False,
            "resolver3_post_boundary_branches_executed": False,
            "unit4_completed": False,
            "terminal_reached": False,
            "android_jni_or_game_observed": False,
            "adb_or_game_used": False,
            "all_28_units_semantically_decoded": False,
        },
        "decoded_ranges": decoded_ranges,
    }
    (ROOT / "prefix-static.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "unit3": result["unit3"],
        "unit4_resolver": result["unit4_to_boundary"]["resolver_rva"],
        "stop": result["unit4_to_boundary"]["first_missing_runtime_state"],
        "unresolved_suffix_units": [7, 27],
        "decoded_static_instructions": sum(len(r["instructions"]) for r in decoded_ranges),
    }, indent=2))
    print("PREFIX_STATIC_ASSERTIONS_PASSED", True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
