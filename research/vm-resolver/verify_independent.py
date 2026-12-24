"""Independent stdlib-only audit of the bounded resolver evidence.

This is not derived from parent validators. It parses ELF64 program/section
headers and RELA records directly, checks critical original instruction words,
re-derives every metadata lookup from APK bytes, and compares every recorded
static/emulated target instruction with its independently mapped file offset.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import traceback
import zipfile

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "independent-validation.json"
EXPECTED_APK = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
EXPECTED_ELF = "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
PREFIX_HASHES = {
    "REPORT.md": "ae59918b704d9dcf9b8f9ac211a1e0d77f92d3e72e0db1e6d304293bb1307ce8",
    "prefix-static.json": "5afb5128c5066642be303e392d5b749732198da2c6c6041a1bf5b45e08c883ab",
    "prefix-emulation.json": "0abf5901e5b45a4562f81088596095c47c78b91c48c03daf4d63295d6b9c0ccb",
    "analyze_prefix.py": "b1ad44a1af6c3903b25e7fa0b9600412d438763a9907ced67ef95505fe11feb6",
    "emulate_prefix.py": "513ca1b482c7600a678c8119af49992439aec3236ed895da4c853b343fd3b94b",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    result = {
        "validator": "verify_independent.py",
        "method": "independent stdlib ELF64 PT_LOAD/RELA parser and original-byte assertions",
        "android_jni_or_game_observed": False,
        "method_id_or_resolver_return_fabricated": False,
        "all_assertions_passed": False,
    }
    try:
        assert ROOT.name == "vm-resolver"
        static_path = ROOT / "resolver-static.json"
        emulation_path = ROOT / "resolver-emulation.json"
        static_bytes = static_path.read_bytes()
        emulation_bytes = emulation_path.read_bytes()
        static = json.loads(static_bytes)
        emulation = json.loads(emulation_bytes)
        assert digest((ROOT / "analyze_resolver.py").read_bytes()) == static["input"]["analysis_tool_sha256"]
        assert digest((ROOT / "emulate_resolver.py").read_bytes()) == emulation["analysis_tool_sha256"]
        assert digest(static_bytes) == emulation["input"]["resolver_static_sha256"]

        apk_path = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")
        apk_bytes = apk_path.read_bytes()
        assert digest(apk_bytes) == EXPECTED_APK
        with zipfile.ZipFile(apk_path) as archive:
            raw = archive.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
        assert len(raw) == 1_403_544 and digest(raw) == EXPECTED_ELF

        # Parse the original ELF directly; do not reuse analyzer mappings.
        assert raw[:7] == b"\x7fELF\x02\x01\x01"
        header = struct.unpack_from("<HHIQQQIHHHHHH", raw, 16)
        (e_type, e_machine, e_version, e_entry, e_phoff, e_shoff, e_flags,
         e_ehsize, e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx) = header
        assert e_machine == 183 and e_version == 1 and e_ehsize == 64
        assert e_phentsize == 56 and e_shentsize == 64
        loads = []
        for index in range(e_phnum):
            values = struct.unpack_from("<IIQQQQQQ", raw, e_phoff + index * e_phentsize)
            p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = values
            if p_type == 1:
                assert p_offset + p_filesz <= len(raw) and p_filesz <= p_memsz
                loads.append({"flags": p_flags, "offset": p_offset, "rva": p_vaddr,
                              "filesz": p_filesz, "memsz": p_memsz})
        assert len(loads) == 3

        def file_offset(rva: int, size: int = 4) -> int:
            matches = [segment for segment in loads
                       if segment["rva"] <= rva
                       and rva + size <= segment["rva"] + segment["filesz"]]
            assert len(matches) == 1, (hex(rva), size, len(matches))
            segment = matches[0]
            return segment["offset"] + rva - segment["rva"]

        def at(rva: int, size: int) -> bytes:
            offset = file_offset(rva, size)
            return raw[offset:offset + size]

        def u16(rva: int) -> int:
            return struct.unpack("<H", at(rva, 2))[0]

        def u32(rva: int) -> int:
            return struct.unpack("<I", at(rva, 4))[0]

        def string_at(rva: int) -> bytes:
            start = file_offset(rva, 1)
            end = raw.index(0, start, min(start + 256, len(raw)))
            value = raw[start:end]
            value.decode("ascii")
            return value

        cache_entry = 0x1712A8 + 0x6C5 * 0x18
        cache_field = cache_entry + 0x10
        assert cache_entry == 0x17B520 and cache_field == 0x17B530
        assert sum(segment["rva"] <= cache_field
                   and cache_field + 8 <= segment["rva"] + segment["memsz"] for segment in loads) == 1
        assert not any(segment["rva"] <= cache_field
                       and cache_field + 8 <= segment["rva"] + segment["filesz"] for segment in loads)

        # Manually parse section names and SHT_RELA to prove resolver selection.
        sections = [struct.unpack_from("<IIQQQQIIQQ", raw, e_shoff + index * e_shentsize)
                    for index in range(e_shnum)]
        shstr = sections[e_shstrndx]
        shstr_data = raw[shstr[4]:shstr[4] + shstr[5]]

        def section_name(offset: int) -> str:
            end = shstr_data.index(0, offset)
            return shstr_data[offset:end].decode("ascii")

        rela_dyn = next(section for section in sections if section_name(section[0]) == ".rela.dyn")
        assert rela_dyn[1] == 4 and rela_dyn[9] == 24  # SHT_RELA and entry size
        relative = {}
        for position in range(rela_dyn[4], rela_dyn[4] + rela_dyn[5], rela_dyn[9]):
            r_offset, r_info, r_addend = struct.unpack_from("<QQq", raw, position)
            if (r_info & 0xFFFFFFFF) == 1027:
                relative[r_offset] = r_addend
        assert relative[0x152EE0] == 0x127EEC
        assert at(0x152EE0, 8) == bytes(8)
        assert file_offset(0x152EE0, 8) == 0x151EE0

        stream = at(0x91D1A, 56)
        assert digest(stream) == "7a61a023876d6ee6ad2bf0ba9601c37b8bc911e9476f2121fe25ed03984c074c"
        assert struct.unpack_from("<3H", stream, 8) == (0x109C, 0x6C5, 0x0003)

        # Direct original opcode checks for every instruction that determines
        # addresses, metadata arguments, branches, cache writes, or boundaries.
        critical_bytes = {
            0x127EEC: "fd7bbaa9", 0x127F08: "590200d0", 0x127F0C: "39a30a91",
            0x127F10: "08038052", 0x127F14: "3464a89b", 0x127F18: "f80314aa",
            0x127F1C: "080f41f8", 0x127F20: "680a00b5", 0x127F2C: "08913d91",
            0x127F30: "1b111c8b", 0x127F34: "7a034079", 0x127F40: "090040f9",
            0x127F44: "08797ab8", 0x127F50: "291940f9", 0x127F54: "487968b8",
            0x127F60: "f603022a", 0x127F64: "5701088b", 0x127F70: "20013fd6",
            0x127F74: "200300b4", 0x127F78: "68a74029", 0x127F7C: "6a0f40b9",
            0x127F8C: "c97969b8", 0x127F94: "cd7968b8", 0x127F98: "88796ab8",
            0x127FA8: "8b670b9b", 0x127FB0: "690500f9", 0x127FB4: "9a020079",
            0x127FB8: "c97968b8", 0x127FC4: "57010d8b", 0x127FC8: "4301098b",
            0x127FCC: "b6010036", 0x127FD0: "08c541f9", 0x127FD4: "0c000014",
            0x128000: "088540f9", 0x128004: "e00313aa", 0x128008: "e10315aa",
            0x12800C: "e20317aa", 0x128010: "00013fd6",
        }
        for rva, expected in critical_bytes.items():
            assert at(rva, 4).hex() == expected, hex(rva)
            assert file_offset(rva) == rva  # all are in the identity-mapped first PT_LOAD

        prefix_hashes = {}
        for name, expected in PREFIX_HASHES.items():
            actual = digest((ROOT.parent / "vm-prefix" / name).read_bytes())
            assert actual == expected
            prefix_hashes[name] = actual
        assert static["accepted_prefix"]["artifact_sha256"] == prefix_hashes
        assert static["accepted_prefix"]["commit"] == "34b92ece0d157b726ed750d6004f66762865957e"
        assert static["accepted_prefix"]["resolver_entry_event"] == {
            "w1": "0x6c5", "w2": "0x1", "resolver_return_to_rva": "0x12c8a0"
        }

        # Independently re-derive every byte/table/string edge used by target code.
        metadata_rva = 0x87F64 + 0x6C5 * 0x10
        assert metadata_rva == 0x8EBB4
        assert at(metadata_rva, 16).hex() == "1a0200003a0600006600000085000000"
        class_index = u16(metadata_rva)
        name_index = u32(metadata_rva + 4)
        auxiliary_index = u32(metadata_rva + 8)
        type_index = u32(metadata_rva + 12)
        assert (class_index, u16(metadata_rva + 2), name_index, auxiliary_index, type_index) == (
            0x21A, 0, 0x63A, 0x66, 0x85)
        class_redirect = u32(0x83F9C + class_index * 4)
        owner_offset = u32(0x81088 + class_redirect * 4)
        owner_pointer = 0x6C6F4 + owner_offset
        name_offset = u32(0x81088 + name_index * 4)
        name_pointer = 0x6C6F4 + name_offset
        auxiliary_offset = u32(0x81088 + auxiliary_index * 4)
        auxiliary_pointer = 0x6C6F4 + auxiliary_offset
        type_redirect = u32(0x8FB44 + type_index * 4)
        type_offset = u32(0x81088 + type_redirect * 4)
        type_pointer = 0x6C6F4 + type_offset
        assert (class_redirect, owner_offset, owner_pointer) == (0x85C, 0xCAC5, 0x791B9)
        assert (name_offset, name_pointer) == (0x783E, 0x73F32)
        assert (auxiliary_offset, auxiliary_pointer) == (0x2FC, 0x6C9F0)
        assert (type_redirect, type_offset, type_pointer) == (0x960, 0xEF23, 0x7B617)
        assert string_at(owner_pointer) == b"java/lang/Integer"
        assert string_at(name_pointer) == b"valueOf"
        assert string_at(auxiliary_pointer) == b"LI"
        assert string_at(type_pointer) == b"(I)Ljava/lang/Integer;"
        metadata = static["metadata"]
        assert metadata["owner_internal_name"]["value"] == "java/lang/Integer"
        assert metadata["method_name"]["value"] == "valueOf"
        assert metadata["method_type"]["value"] == "(I)Ljava/lang/Integer;"
        assert metadata["auxiliary_cache_token"]["value"] == "LI"
        assert int(metadata["auxiliary_cache_token"]["pointer_rva"], 16) == auxiliary_pointer
        cfg = static["cold_miss_cfg"]["after_explicit_synthetic_nonnull_findclass_only"]
        assert cfg["selected_jni_vtable_offset"] == "0x388"
        assert cfg["unselected_alternative"]["jni_vtable_offset"] == "0x108"
        assert cfg["selected_arguments"]["x2_method_name"] == "valueOf"
        assert cfg["selected_arguments"]["x3_method_type"] == "(I)Ljava/lang/Integer;"

        # Every static target instruction is matched to independently mapped APK bytes.
        static_count = 0
        static_addresses = set()
        for block in static["decoded_ranges"]:
            for instruction in block["instructions"]:
                rva = int(instruction["rva"], 16)
                expected_offset = file_offset(rva)
                assert int(instruction["file_offset"], 16) == expected_offset
                assert instruction["bytes_hex"] == raw[expected_offset:expected_offset + 4].hex()
                static_addresses.add(rva)
                static_count += 1
        assert static_count == 64 and len(static_addresses) == 64

        cases = {case["mode"]: case for case in emulation["cases"]}
        assert set(cases) == {
            "cold_miss_stop_before_findclass",
            "cold_miss_synthetic_nonnull_class_stop_before_static_lookup",
        }
        emulated_count = 0
        for case in cases.values():
            assert case["runtime_observation"] is False and case["emulator_error"] is None
            assert case["method_id_fabricated"] is False and case["resolver_return_executed"] is False
            assert case["selected_lookup_call_executed"] is False
            assert case["common_null_path_0x12acec_executed_or_interpreted"] is False
            executed = []
            for instruction in case["control_flow_trace"]:
                rva = int(instruction["rva"], 16)
                offset = file_offset(rva)
                assert int(instruction["file_offset"], 16) == offset
                assert instruction["bytes_hex"] == raw[offset:offset + 4].hex()
                executed.append(rva)
                emulated_count += 1
            case["independent_executed"] = executed
            for event in case["events"]:
                if "runtime_observation" in event:
                    assert event["runtime_observation"] is False

        first = cases["cold_miss_stop_before_findclass"]
        assert first["independent_executed"] == list(range(0x127EEC, 0x127F70, 4))
        assert first["instruction_count_before_boundary"] == 33
        assert first["final_state"]["pc_rva"] == "0x127f70"
        assert first["findclass_return_simulated"] is False
        first_event = next(e for e in first["events"] if e["kind"] == "before_findclass_external_boundary")
        assert first_event["x1_owner_internal_name"] == "java/lang/Integer"
        assert int(first_event["x1_owner_pointer_rva"], 16) == owner_pointer
        assert first_event["instruction"]["bytes_hex"] == at(0x127F70, 4).hex()
        assert first["final_state"]["cache"]["bytes_hex"] == bytes(24).hex()

        second = cases["cold_miss_synthetic_nonnull_class_stop_before_static_lookup"]
        expected_flow = (list(range(0x127EEC, 0x127F74, 4))
                         + list(range(0x127F74, 0x127FD8, 4))
                         + list(range(0x128004, 0x128010, 4)))
        assert second["independent_executed"] == expected_flow
        assert second["instruction_count_before_boundary"] == 62
        assert 0x128000 not in expected_flow and 0x128010 not in expected_flow
        assert 0x127FD0 in expected_flow and 0x127F70 in expected_flow
        assert second["final_state"]["pc_rva"] == "0x128010"
        assert second["findclass_return_simulated"] is True
        synthetic_return = next(e for e in second["events"] if e["kind"] == "synthetic_findclass_nonnull_return")
        assert synthetic_return["real_class_reference"] == "UNKNOWN"
        assert synthetic_return["runtime_observation"] is False
        lookup = next(e for e in second["events"]
                      if e["kind"] == "before_selected_static_method_lookup_external_boundary")
        assert lookup["jni_vtable_offset"] == "0x388" and lookup["call_executed"] is False
        assert lookup["method_id"] == "UNKNOWN_call_not_executed"
        assert lookup["x2_method_name"] == "valueOf" and lookup["x3_method_type"] == "(I)Ljava/lang/Integer;"
        assert int(lookup["x2_name_pointer_rva"], 16) == name_pointer
        assert int(lookup["x3_type_pointer_rva"], 16) == type_pointer
        assert lookup["instruction"]["bytes_hex"] == at(0x128010, 4).hex()
        expected_cache = (struct.pack("<H", class_index) + bytes(6)
                          + struct.pack("<Q", auxiliary_pointer) + bytes(8))
        assert expected_cache.hex() == "1a02000000000000f0c90600000000000000000000000000"
        assert lookup["cache_at_boundary"]["bytes_hex"] == expected_cache.hex()
        assert second["final_state"]["cache"]["bytes_hex"] == expected_cache.hex()

        def overlaps(records: list[dict], address: int, size: int) -> bool:
            return any(int(record["address"], 16) < address + size
                       and address < int(record["address"], 16) + record["size"] for record in records)

        assert lookup["x8_vtable_target"] == "0x335000"
        synthetic_vtable = 0x331000
        assert overlaps(second["memory_reads"], synthetic_vtable + 0x388, 8)
        assert not overlaps(second["memory_reads"], synthetic_vtable + 0x108, 8)
        assert not overlaps(second["memory_writes"], cache_field, 8)
        assert overlaps(second["memory_writes"], cache_entry, 2)
        assert overlaps(second["memory_writes"], cache_entry + 8, 8)
        assert emulated_count == 95
        assert emulation["android_jni_executed"] is False and emulation["game_or_adb_used"] is False
        assert static["limits"]["method_id_modeled_or_observed"] is False
        assert static["fresh_resolver_zero_model_gate"]["live_cache_and_hit_or_miss"] == "UNKNOWN"
        assert static["resolver_entry_inputs"]["cache_field_mapping"]["runtime_bytes"] == "UNKNOWN"

        result.update({
            "original_apk_sha256": EXPECTED_APK,
            "original_elf_sha256": EXPECTED_ELF,
            "accepted_prefix_artifact_sha256": prefix_hashes,
            "direct_original_instruction_bytes_checked": len(critical_bytes),
            "static_target_instruction_instances_checked": static_count,
            "emulated_target_instruction_instances_checked": emulated_count,
            "decoded_metadata": {
                "owner_internal_name": "java/lang/Integer", "method_name": "valueOf",
                "method_type": "(I)Ljava/lang/Integer;", "auxiliary_cache_token": "LI",
                "owner_pointer_rva": hex(owner_pointer), "name_pointer_rva": hex(name_pointer),
                "type_pointer_rva": hex(type_pointer),
                "auxiliary_token_pointer_rva": hex(auxiliary_pointer),
            },
            "boundaries": [
                {"pc": "0x127f70", "slot": "+0x30", "abi_name": "FindClass", "real_return_observed": False},
                {"pc": "0x128010", "slot": "+0x388", "abi_name": "GetStaticMethodID",
                 "real_return_observed": False, "call_executed_in_model": False},
            ],
            "unselected_slot": "+0x108 GetMethodID, because actual accepted w2 is 1",
            "fresh_cache_zero_is_synthetic": True,
            "live_cache_runtime_bytes": "UNKNOWN",
            "cache_at_second_boundary_under_model_hex": expected_cache.hex(),
            "validation_tool_sha256": digest(Path(__file__).read_bytes()),
            "all_assertions_passed": True,
        })
        return 0
    except Exception:
        result["failure"] = traceback.format_exc()
        return 1
    finally:
        OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
        if result["all_assertions_passed"]:
            print("RESOLVER_INDEPENDENT_ASSERTIONS_PASSED", True)


if __name__ == "__main__":
    raise SystemExit(main())
