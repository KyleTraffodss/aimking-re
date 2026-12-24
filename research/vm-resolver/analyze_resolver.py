"""Static, byte-pinned proof of resolver 0x127eec's bounded cold-miss path.

Only the accepted resolver input w1=0x6c5, w2=1 is analyzed. The live BSS
cache remains UNKNOWN; the zero value is solely a gate for the separately
labelled emulation model. This tool reads the official APK and accepted prefix
artifacts without modifying them, and writes only in research/vm-resolver.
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
LIBRARY = "lib/arm64-v8a/libcrashlytics-tranpoline.so"
APK_SHA256 = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
ELF_SHA256 = "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
ACCEPTED_COMMIT = "34b92ece0d157b726ed750d6004f66762865957e"
PREFIX = ROOT.parent / "vm-prefix"
PREFIX_HASHES = {
    "REPORT.md": "ae59918b704d9dcf9b8f9ac211a1e0d77f92d3e72e0db1e6d304293bb1307ce8",
    "prefix-static.json": "5afb5128c5066642be303e392d5b749732198da2c6c6041a1bf5b45e08c883ab",
    "prefix-emulation.json": "0abf5901e5b45a4562f81088596095c47c78b91c48c03daf4d63295d6b9c0ccb",
    "analyze_prefix.py": "b1ad44a1af6c3903b25e7fa0b9600412d438763a9907ced67ef95505fe11feb6",
    "emulate_prefix.py": "513ca1b482c7600a678c8119af49992439aec3236ed895da4c853b343fd3b94b",
}
STREAM = 0x91D1A
OPERAND_INDEX = 0x6C5
RESOLVER_MODE = 1
RESOLVER = 0x127EEC
METADATA = 0x8EBB4
CACHE_ENTRY = 0x17B520
CACHE_FIELD = 0x17B530


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hx(value: int) -> str:
    return hex(value)


def main() -> int:
    assert ROOT.name == "vm-resolver" and ROOT.parent.name == "research"
    apk_bytes = APK.read_bytes()
    assert sha(apk_bytes) == APK_SHA256
    with zipfile.ZipFile(APK) as archive:
        info = archive.getinfo(LIBRARY)
        raw = archive.read(LIBRARY)
    assert len(raw) == 1_403_544 and sha(raw) == ELF_SHA256
    elf = ELFFile(BytesIO(raw))
    assert elf.elfclass == 64 and elf.little_endian and elf.header.e_machine == "EM_AARCH64"
    segments = [s for s in elf.iter_segments() if s.header.p_type == "PT_LOAD"]
    assert len(segments) == 3

    prefix_hashes = {}
    for name, expected in PREFIX_HASHES.items():
        data = (PREFIX / name).read_bytes()
        prefix_hashes[name] = sha(data)
        assert prefix_hashes[name] == expected, name
    prefix_static = json.loads((PREFIX / "prefix-static.json").read_text(encoding="utf-8"))
    prefix_emulation = json.loads((PREFIX / "prefix-emulation.json").read_text(encoding="utf-8"))
    assert prefix_static["input"]["apk_sha256"] == APK_SHA256
    assert prefix_static["input"]["elf_sha256"] == ELF_SHA256
    accepted_case = next(c for c in prefix_emulation["cases"] if c["mode"] == "synthetic_success")
    accepted_entry = next(e for e in accepted_case["events"] if e["kind"] == "resolver3_entry")
    assert accepted_entry["w1"] == hx(OPERAND_INDEX) and accepted_entry["w2"] == hx(RESOLVER_MODE)
    assert accepted_case["final_state"]["pc_rva"] == "0x127f1c"
    accepted_boundary = prefix_static["unit4_to_boundary"]["first_missing_runtime_state"]
    assert accepted_boundary["cache_field_rva"] == hx(CACHE_FIELD)
    assert accepted_boundary["mapping"]["runtime_bytes"] == "UNKNOWN"
    assert accepted_boundary["neither_branch_selected_as_runtime_fact"] is True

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

    def u32(rva: int) -> int:
        return struct.unpack("<I", at(rva, 4))[0]

    def c_string(rva: int, limit: int = 256) -> bytes:
        result = bytearray()
        for index in range(limit):
            byte = at(rva + index, 1)
            if byte == b"\0":
                assert all(byte < 0x80 for byte in result)
                return bytes(result)
            result.extend(byte)
        raise AssertionError(f"unterminated string at {hx(rva)}")

    def mapping(rva: int, size: int) -> dict:
        matches = [s for s in segments
                   if s.header.p_vaddr <= rva and rva + size <= s.header.p_vaddr + s.header.p_memsz]
        assert len(matches) == 1
        header = matches[0].header
        backed = rva >= header.p_vaddr and rva + size <= header.p_vaddr + header.p_filesz
        return {
            "rva": hx(rva), "size": hx(size),
            "segment_rva": hx(header.p_vaddr), "segment_file_offset": hx(header.p_offset),
            "segment_filesz": hx(header.p_filesz), "segment_memsz": hx(header.p_memsz),
            "file_backed": backed, "file_offset": hx(file_offset(rva)) if backed else None,
            "runtime_bytes": at(rva, size).hex() if backed else "UNKNOWN",
        }

    relative = {
        entry.entry.r_offset: entry
        for entry in elf.get_section_by_name(".rela.dyn").iter_relocations()
        if entry.entry.r_info_type == 1027
    }
    resolver_slot = 0x152EE0
    assert resolver_slot in relative
    assert relative[resolver_slot].entry.r_addend == RESOLVER
    assert at(resolver_slot, 8) == bytes(8)

    # Exact target instructions relevant to the selected cold-miss route and
    # the unselected +0x108 alternative. Capstone names are never used as proof
    # of an Android call or return; every instruction is also byte-checked.
    expected_text = {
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
        0x127F38: "adrp x8, #0x83000",
        0x127F3C: "add x8, x8, #0xf9c",
        0x127F40: "ldr x9, [x0]",
        0x127F44: "ldr w8, [x8, x26, lsl #2]",
        0x127F48: "adrp x10, #0x81000",
        0x127F4C: "add x10, x10, #0x88",
        0x127F50: "ldr x9, [x9, #0x30]",
        0x127F54: "ldr w8, [x10, x8, lsl #2]",
        0x127F58: "adrp x10, #0x6c000",
        0x127F5C: "add x10, x10, #0x6f4",
        0x127F60: "mov w22, w2",
        0x127F64: "add x23, x10, x8",
        0x127F68: "mov x1, x23",
        0x127F6C: "mov x19, x0",
        0x127F70: "blr x9",
        0x127F74: "cbz x0, #0x127fd8",
        0x127F78: "ldp w8, w9, [x27, #4]",
        0x127F7C: "ldr w10, [x27, #0xc]",
        0x127F80: "adrp x14, #0x81000",
        0x127F84: "add x14, x14, #0x88",
        0x127F88: "adrp x12, #0x8f000",
        0x127F8C: "ldr w9, [x14, x9, lsl #2]",
        0x127F90: "add x12, x12, #0xb44",
        0x127F94: "ldr w13, [x14, x8, lsl #2]",
        0x127F98: "ldr w8, [x12, x10, lsl #2]",
        0x127F9C: "adrp x10, #0x6c000",
        0x127FA0: "mov w11, #0x18",
        0x127FA4: "add x10, x10, #0x6f4",
        0x127FA8: "madd x11, x28, x11, x25",
        0x127FAC: "add x9, x10, x9",
        0x127FB0: "str x9, [x11, #8]",
        0x127FB4: "strh w26, [x20]",
        0x127FB8: "ldr w9, [x14, x8, lsl #2]",
        0x127FBC: "ldr x8, [x19]",
        0x127FC0: "mov x21, x0",
        0x127FC4: "add x23, x10, x13",
        0x127FC8: "add x3, x10, x9",
        0x127FCC: "tbz w22, #0, #0x128000",
        0x127FD0: "ldr x8, [x8, #0x388]",
        0x127FD4: "b #0x128004",
        0x128000: "ldr x8, [x8, #0x108]",
        0x128004: "mov x0, x19",
        0x128008: "mov x1, x21",
        0x12800C: "mov x2, x23",
        0x128010: "blr x8",
    }
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)

    def decode(rva: int, size: int) -> list[dict]:
        instructions = []
        for instruction in md.disasm(at(rva, size), rva):
            assert instruction.size == 4
            text = f"{instruction.mnemonic} {instruction.op_str}".rstrip()
            instructions.append({
                "rva": hx(instruction.address), "file_offset": hx(file_offset(instruction.address)),
                "bytes_hex": instruction.bytes.hex(), "text": text,
            })
        assert len(instructions) == size // 4
        return instructions

    decoded_ranges = []
    text_lines = []
    for name, rva, size in (
        ("resolver_entry_through_findclass_and_nonnull_preparation", RESOLVER, 0xEC),
        ("method_lookup_slot_join_and_boundary", 0x128000, 0x14),
    ):
        instructions = decode(rva, size)
        decoded_ranges.append({"name": name, "rva": hx(rva), "size": hx(size), "instructions": instructions})
        text_lines.append(f"[{name}] RVA {hx(rva)}..{hx(rva + size)}")
        text_lines.extend(
            f"{i['rva']} (file {i['file_offset']}): {i['bytes_hex']}  {i['text']}"
            for i in instructions
        )
        text_lines.append("")
    decoded_by_rva = {
        int(i["rva"], 16): i for block in decoded_ranges for i in block["instructions"]
    }
    for rva, expected in expected_text.items():
        assert decoded_by_rva[rva]["text"] == expected, (hx(rva), decoded_by_rva[rva]["text"])

    stream = at(STREAM, 56)
    assert sha(stream) == "7a61a023876d6ee6ad2bf0ba9601c37b8bc911e9476f2121fe25ed03984c074c"
    units = struct.unpack("<28H", stream)
    assert units[4:7] == (0x109C, OPERAND_INDEX, 0x0003)

    metadata_bytes = at(METADATA, 16)
    assert metadata_bytes.hex() == "1a0200003a0600006600000085000000"
    assert METADATA == 0x87F64 + OPERAND_INDEX * 0x10
    assert CACHE_ENTRY == 0x1712A8 + OPERAND_INDEX * 0x18
    assert CACHE_FIELD == CACHE_ENTRY + 0x10
    assert mapping(CACHE_FIELD, 8)["file_backed"] is False

    string_base = 0x6C6F4
    direct_offsets = 0x81088
    class_offsets = 0x83F9C
    type_offsets = 0x8FB44

    def table_u32(base: int, index: int, label: str) -> dict:
        address = base + index * 4
        value = u32(address)
        return {"label": label, "index": hx(index), "entry_rva": hx(address),
                "entry_file_offset": hx(file_offset(address)), "raw_u32": hx(value)}

    def direct_string(index: int, label: str) -> tuple[str, int, dict]:
        table = table_u32(direct_offsets, index, label + " direct string offset")
        pointer = string_base + int(table["raw_u32"], 16)
        raw_string = c_string(pointer)
        record = {"lookup": table, "string_rva": hx(pointer),
                  "string_file_offset": hx(file_offset(pointer)),
                  "nul_terminated_ascii": raw_string.decode("ascii")}
        return raw_string.decode("ascii"), pointer, record

    class_index = u16(METADATA)
    unused_u16 = u16(METADATA + 2)
    name_index = u32(METADATA + 4)
    auxiliary_index = u32(METADATA + 8)
    type_index = u32(METADATA + 12)
    assert (class_index, unused_u16, name_index, auxiliary_index, type_index) == (0x21A, 0, 0x63A, 0x66, 0x85)

    class_first = table_u32(class_offsets, class_index, "class index redirection")
    class_second_index = int(class_first["raw_u32"], 16)
    owner, owner_pointer, class_second = direct_string(class_second_index, "owner internal name")
    name, name_pointer, name_lookup = direct_string(name_index, "method name")
    auxiliary, auxiliary_pointer, auxiliary_lookup = direct_string(auxiliary_index, "auxiliary cache token")
    type_first = table_u32(type_offsets, type_index, "method type redirection")
    type_second_index = int(type_first["raw_u32"], 16)
    method_type, type_pointer, type_second = direct_string(type_second_index, "method type")
    assert owner == "java/lang/Integer"
    assert name == "valueOf"
    assert method_type == "(I)Ljava/lang/Integer;"
    assert auxiliary == "LI"
    assert type_second_index == 0x960

    metadata = {
        "address_formula": "0x87f64 + w1 * 0x10",
        "rva": hx(METADATA), "file_offset": hx(file_offset(METADATA)),
        "raw_bytes_hex": metadata_bytes.hex(),
        "fields": {
            "plus_0_u16_class_index": hx(class_index),
            "plus_2_u16_unused_on_bounded_path": hx(unused_u16),
            "plus_4_u32_method_name_index": hx(name_index),
            "plus_8_u32_auxiliary_cache_token_index": hx(auxiliary_index),
            "plus_c_u32_method_type_index": hx(type_index),
        },
        "owner_internal_name": {
            "target_dataflow": "u16(metadata+0) -> u32[0x83f9c + index*4] -> u32[0x81088 + value*4] -> 0x6c6f4 + offset",
            "first_lookup": class_first, "second_lookup": class_second,
            "value": owner, "pointer_rva": hx(owner_pointer),
        },
        "method_name": {
            "target_dataflow": "u32(metadata+4) -> u32[0x81088 + index*4] -> 0x6c6f4 + offset",
            "lookup": name_lookup, "value": name, "pointer_rva": hx(name_pointer),
        },
        "method_type": {
            "target_dataflow": "u32(metadata+0xc) -> u32[0x8fb44 + index*4] -> u32[0x81088 + value*4] -> 0x6c6f4 + offset",
            "first_lookup": type_first, "second_lookup": type_second,
            "value": method_type, "pointer_rva": hx(type_pointer),
        },
        "auxiliary_cache_token": {
            "target_dataflow": "u32(metadata+8) -> u32[0x81088 + index*4] -> 0x6c6f4 + offset; pointer stored at cache entry +8",
            "lookup": auxiliary_lookup, "value": auxiliary, "pointer_rva": hx(auxiliary_pointer),
            "interpretation": "UNKNOWN beyond its exact target use as a string pointer; no bytecode type inferred",
        },
        "classification": "File-observed Native/JNI method-resolution metadata; no vendor, SDK, Miniclip network, or observed-call attribution is established",
    }

    result = {
        "schema_version": 1,
        "scope": "resolver 0x127eec cold-miss metadata and boundaries only for w1=0x6c5,w2=1; no later stream units",
        "accepted_prefix": {
            "commit": ACCEPTED_COMMIT,
            "artifact_directory": str(PREFIX),
            "artifact_sha256": prefix_hashes,
            "resolver_entry_event": {
                "w1": accepted_entry["w1"], "w2": accepted_entry["w2"],
                "resolver_return_to_rva": accepted_entry["resolver_return_to_rva"],
            },
            "live_cache_branch_selected_by_prefix": False,
        },
        "target_identity": {
            "status": "supplied current target; no new DEX registration mapping performed",
            "owner_dex_descriptor": "Lcom/aimline/pro/client/core/mc/OOOOOo00;",
            "name": "I11Ll1Ll1IlI", "prototype": "(ILjava/lang/String;)Ljava/lang/String;",
            "wrapper_rva": "0x10d47c", "stream_rva": hx(STREAM), "stream_code_units": 28,
        },
        "input": {
            "apk_path": str(APK), "apk_sha256": sha(apk_bytes), "zip_member": LIBRARY,
            "elf_sha256": sha(raw), "elf_length": len(raw), "zip_member_crc32": hx(info.CRC),
            "stream_sha256": sha(stream), "stream_bytes_hex": stream.hex(),
            "analysis_tool": Path(__file__).name,
            "analysis_tool_sha256": sha(Path(__file__).read_bytes()),
            "python": platform.python_version(), "capstone": capstone.__version__,
            "pyelftools": elftools.__version__,
        },
        "address_convention": {
            "rva": "ELF link-time virtual address; emulation load base is modeled as zero",
            "file_offset": "offset in uncompressed ZIP member, mapped independently through PT_LOAD",
            "runtime_virtual_address": "UNKNOWN and not observed",
            "jni_names": "standard vtable ABI identification only; no observed Android implementation",
        },
        "pt_load_segments": [{
            "file_offset": hx(s.header.p_offset), "rva": hx(s.header.p_vaddr),
            "filesz": hx(s.header.p_filesz), "memsz": hx(s.header.p_memsz),
            "flags": s.header.p_flags,
        } for s in segments],
        "resolver_relocation": {
            "slot_rva": hx(resolver_slot), "slot_file_offset": hx(file_offset(resolver_slot)),
            "raw_file_qword_hex": at(resolver_slot, 8).hex(),
            "relocation_type": "R_AARCH64_RELATIVE", "addend_rva": hx(relative[resolver_slot].entry.r_addend),
            "target_file_offset": hx(file_offset(RESOLVER)),
        },
        "resolver_entry_inputs": {
            "rva": hx(RESOLVER), "w1": hx(OPERAND_INDEX), "w2": hx(RESOLVER_MODE),
            "cache_address_formula": "0x1712a8 + w1 * 0x18",
            "cache_entry_rva": hx(CACHE_ENTRY), "cache_field_rva_after_preindex": hx(CACHE_FIELD),
            "cache_field_mapping": mapping(CACHE_FIELD, 8),
        },
        "fresh_resolver_zero_model_gate": {
            "model": "synthetic 24 zero bytes at the selected cache entry before resolver execution",
            "required_for_cold_miss_emulation": True,
            "runtime_fact": False,
            "live_cache_and_hit_or_miss": "UNKNOWN",
            "fresh_file_zero_fill_does_not_prove_runtime_zero": True,
        },
        "metadata": metadata,
        "cold_miss_cfg": {
            "entry_rva": hx(RESOLVER),
            "cache_read_rva": "0x127f1c", "cache_nonzero_target": "0x12806c",
            "cache_zero_next_rva": "0x127f24",
            "first_external_boundary": {
                "call_instruction_rva": "0x127f70", "call_bytes_hex": at(0x127F70, 4).hex(),
                "return_to_rva": "0x127f74", "jni_vtable_offset": "0x30",
                "abi_identification": "FindClass", "argument_x1_internal_name": owner,
                "actual_runtime_call_or_return_observed": False,
            },
            "after_explicit_synthetic_nonnull_findclass_only": {
                "method_lookup_branch_rva": "0x127fcc", "tested_bit": "w22 bit 0",
                "w22": hx(RESOLVER_MODE), "selected_next_rva": "0x127fd0",
                "selected_jni_vtable_offset": "0x388",
                "selected_abi_identification": "GetStaticMethodID",
                "selected_lookup_call_instruction_rva": "0x128010",
                "selected_lookup_call_bytes_hex": at(0x128010, 4).hex(),
                "selected_arguments": {
                    "x1": "synthetic non-null FindClass result only",
                    "x2_method_name": name, "x3_method_type": method_type,
                },
                "unselected_alternative": {
                    "condition": "w22 bit 0 == 0, contradicted by accepted w2=1",
                    "instruction_rva": "0x128000", "jni_vtable_offset": "0x108",
                    "abi_identification": "GetMethodID", "executed_or_observed": False,
                },
                "stop_before_method_lookup_call": True,
                "method_id_fabricated": False,
                "next_data_dependency": "actual x0 return from the +0x388 method-lookup call at 0x128010, after the separately unknown real cache gate and FindClass result",
            },
            "null_findclass_path": {
                "target_rva": "0x127fd8", "selected_or_executed": False,
                "semantics": "outside this bounded successful-class model; not interpreted",
            },
        },
        "runtime_unknown": [
            "live bytes at cache entry 0x17b520 and whether execution takes cache hit or miss",
            "real JNIEnv behavior and FindClass result",
            "real method lookup result at the selected +0x388 slot and any exception/error behavior",
            "final cache method-ID field, resolver return, wrapper post-return behavior, and later stream units",
            "original Java/Dalvik body and generic bytecode semantics",
        ],
        "synthetic_only_in_companion_emulation": [
            "zero-filled selected cache entry to demarcate cold miss",
            "JNIEnv/vtable pointers and external-call sentinels",
            "non-null FindClass class sentinel in only the continued case",
        ],
        "file_observed": [
            "all decoded target instruction bytes and PT_LOAD file offsets",
            "metadata bytes, table entries, exact strings, and pointer formulas",
            "w2=1 selects +0x388 while +0x108 remains an unselected static alternative",
        ],
        "limits": {
            "android_jni_executed": False, "adb_or_game_used": False,
            "runtime_cache_asserted_zero": False, "findclass_return_observed": False,
            "method_id_modeled_or_observed": False, "resolver_return_executed": False,
            "post_method_lookup_cleanup_or_exception_path_analyzed": False,
            "original_dalvik_body_recovered": False, "generic_bytecode_type_assigned": False,
            "all_later_stream_units_decoded": False,
        },
        "decoded_ranges": decoded_ranges,
    }
    (ROOT / "resolver-aarch64.txt").write_text("\n".join(text_lines), encoding="utf-8")
    (ROOT / "resolver-static.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "accepted_prefix": ACCEPTED_COMMIT,
        "metadata": {"owner": owner, "name": name, "type": method_type, "auxiliary": auxiliary},
        "actual_lookup_vtable_offset": "0x388",
        "unselected_lookup_vtable_offset": "0x108",
        "static_instructions": sum(len(block["instructions"]) for block in decoded_ranges),
    }, indent=2))
    print("RESOLVER_STATIC_ASSERTIONS_PASSED", True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
