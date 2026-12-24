"""Rerun and independently validate the bounded vm-prefix evidence."""
from __future__ import annotations

import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parent.parent
APK = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def invoke(script: str) -> dict:
    relative = f"research/vm-prefix/{script}"
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    completed = subprocess.run([sys.executable, relative], cwd=WORKSPACE, env=env,
                               capture_output=True, text=True, timeout=120, check=False)
    return {
        "command": f"python {relative}", "resolved_python": sys.executable,
        "cwd": str(WORKSPACE), "exit_code": completed.returncode,
        "stdout": completed.stdout, "stderr": completed.stderr,
    }


def main() -> int:
    commands = [invoke("analyze_prefix.py"), invoke("emulate_prefix.py")]
    log = []
    for command in commands:
        log.extend(["$ " + command["command"], command["stdout"], command["stderr"],
                    f"EXIT_CODE={command['exit_code']}"])
    if any(command["exit_code"] != 0 for command in commands):
        (ROOT / "validation.log").write_text("\n".join(log), encoding="utf-8")
        (ROOT / "validation-record.json").write_text(
            json.dumps({"commands": commands}, indent=2) + "\n", encoding="utf-8")
        print("PREFIX_EVIDENCE_VALIDATION_PASSED", False)
        return 1

    static = json.loads((ROOT / "prefix-static.json").read_text(encoding="utf-8"))
    emulation = json.loads((ROOT / "prefix-emulation.json").read_text(encoding="utf-8"))
    assert sha((ROOT / "analyze_prefix.py").read_bytes()) == static["input"]["analysis_tool_sha256"]
    assert sha((ROOT / "emulate_prefix.py").read_bytes()) == emulation["analysis_tool_sha256"]
    assert static["parent_checkpoint"] == "d4626e55ee1cee393e6cdc2a65321105a0f74457"
    for key, expected in (
        ("accepted_entry_static_path", WORKSPACE / "research" / "vm-entry-path" / "entry-static.json"),
        ("accepted_entry_emulation_path", WORKSPACE / "research" / "vm-entry-path" / "entry-emulation.json"),
    ):
        accepted = Path(static["input"][key])
        assert accepted.resolve() == expected.resolve()
        hash_key = key.replace("_path", "_sha256")
        assert sha(accepted.read_bytes()) == static["input"][hash_key]

    unit3 = static["unit3"]
    assert unit3["encoded"] == "0x107" and unit3["handler_rva"] == "0x1286d4"
    assert unit3["destination_register"] == 1 and unit3["signed_high_nibble"] == 0
    assert unit3["written_reg1_bits64"] == "0x0" and unit3["written_reg_flag1"] == 0
    assert unit3["old_reg1_release_branch_taken"] is False
    assert unit3["pc_advance_bytes"] == 2 and unit3["pc_after_rva"] == "0x91d22"
    unit4 = static["unit4_to_boundary"]
    assert unit4["encoded"] == "0x109c" and unit4["handler_rva"] == "0x12c880"
    assert unit4["resolver_slot_rva"] == "0x152ee0"
    assert unit4["resolver_slot_file_offset"] == "0x151ee0"
    assert unit4["resolver_rva"] == "0x127eec"
    assert unit4["resolver_call_rva"] == "0x12c89c"
    assert unit4["resolver_return_to_rva"] == "0x12c8a0"
    assert unit4["vm_pc_at_resolver_entry_rva"] == "0x91d22"
    operands = unit4["operand_units"]
    assert [(entry["stream_unit_index"], entry["encoded"], entry["rva"], entry["file_offset"])
            for entry in operands] == [
                (5, "0x6c5", "0x91d24", "0x91d24"),
                (6, "0x3", "0x91d26", "0x91d26")]
    assert all(entry["dispatched_as_instruction"] is False for entry in operands)
    boundary = unit4["first_missing_runtime_state"]
    assert boundary["resolver_pc_before_read_rva"] == "0x127f1c"
    assert boundary["cache_entry_base_rva"] == "0x17b520"
    assert boundary["cache_field_rva"] == "0x17b530"
    assert boundary["mapping"]["file_backed"] is False
    assert boundary["mapping"]["file_offset"] is None
    assert boundary["mapping"]["runtime_bytes"] == "UNKNOWN"
    assert boundary["cache_hit_target_if_nonzero"] == "0x12806c"
    assert boundary["cache_miss_next_rva_if_zero"] == "0x127f24"
    assert boundary["neither_branch_selected_as_runtime_fact"] is True
    assert unit4["cache_miss_static_metadata_only"]["reachable_only_if_cache_field_is_zero"] is True
    assert unit4["cache_miss_static_metadata_only"]["runtime_return"].startswith("UNKNOWN")
    assert static["limits"]["resolver3_return_or_cache_value_modeled"] is False
    assert static["limits"]["unit4_completed"] is False
    assert static["limits"]["terminal_reached"] is False
    assert static["limits"]["original_dalvik_body_recovered"] is False

    assert emulation["android_linker_executed"] is False
    assert emulation["android_jni_executed"] is False
    assert emulation["game_or_adb_used"] is False
    assert emulation["whole_method_executed"] is False
    assert emulation["input"]["apk_sha256"] == static["input"]["apk_sha256"]
    assert emulation["input"]["elf_sha256"] == static["input"]["elf_sha256"]
    assert emulation["input"]["accepted_static_sha256"] == static["input"]["accepted_entry_static_sha256"]
    assert emulation["input"]["accepted_emulation_sha256"] == static["input"]["accepted_entry_emulation_sha256"]
    cases = {case["mode"]: case for case in emulation["cases"]}
    assert set(cases) == {"stop_at_class_resolution", "synthetic_success",
                          "synthetic_null_class", "synthetic_null_allocation"}
    for case in cases.values():
        assert case["runtime_observation"] is False and case["emulator_error"] is None
        assert case["unit2_handler_executed"] is False
        assert case["resolver3_result_modeled"] is False
        assert case["cache_read_executed"] is False
    fail = cases["stop_at_class_resolution"]
    assert fail["class_boundary_seen"] and not fail["common_boundary_seen"]
    assert not fail["unit3_boundary_seen"] and not fail["resolver3_seen"]
    assert fail["final_state"]["pc_rva"] == "0x127da4"
    assert fail["final_state"]["vm_instruction_pointer_rva"] == "0x91d1c"
    success = cases["synthetic_success"]
    assert success["unit3_completed"] and success["unit4_seen"] and success["resolver3_seen"]
    assert success["cache_boundary_seen"] and success["resolver3_cache_boundary"]
    assert not success["common_boundary_seen"]
    assert success["resolver3_return_executed"] is False
    assert success["resolver3_memory_cache_modeled"] is False
    assert success["final_state"]["pc_rva"] == "0x127f1c"
    assert success["final_state"]["vm_instruction_pointer_rva"] == "0x91d22"
    assert success["final_state"]["encoded_unit_w23"] == "0x109c"
    assert success["final_state"]["regs"][1] == "0x0"
    assert success["final_state"]["register_flags"] == [1, 0, 1, 0, 1]
    cache_event = next(event for event in success["events"]
                       if event["kind"] == "stop_before_resolver3_runtime_cache_read")
    assert cache_event["cache_entry_base_x20"] == "0x17b520"
    assert cache_event["cache_entry_base_x24"] == "0x17b520"
    assert cache_event["cache_table_base_x25"] == "0x1712a8"
    assert cache_event["cache_value"] == "UNKNOWN"
    assert cache_event["cache_read_executed"] is False
    resolver_event = next(event for event in success["events"] if event["kind"] == "resolver3_entry")
    assert resolver_event["w1"] == "0x6c5" and resolver_event["w2"] == "0x1"
    assert resolver_event["w22"] == "0x3" and resolver_event["resolver_return_to_rva"] == "0x12c8a0"
    allocation = next(event for event in success["events"]
                      if event["kind"] == "synthetic_jni_slot_0x560_return")
    class_return = next(event for event in success["events"]
                        if event["kind"] == "synthetic_class_resolver_return")
    assert allocation["runtime_observation"] is False and class_return["runtime_observation"] is False
    assert allocation["w1"] == "0x2" and allocation["x2"] == class_return["result"]
    assert allocation["x3"] == "0x0" and allocation["result"] == success["final_state"]["regs"][0]
    for mode in ("synthetic_null_class", "synthetic_null_allocation"):
        case = cases[mode]
        assert case["common_boundary_seen"] and not case["unit3_boundary_seen"]
        assert not case["resolver3_seen"] and not case["cache_boundary_seen"]
        assert case["final_state"]["pc_rva"] == "0x12acec"
        assert case["final_state"]["vm_instruction_pointer_rva"] == "0x91d1c"

    apk_bytes = APK.read_bytes()
    assert sha(apk_bytes) == static["input"]["apk_sha256"]
    with zipfile.ZipFile(APK) as archive:
        raw = archive.read(static["input"]["zip_member"])
    assert len(raw) == static["input"]["elf_length"]
    assert sha(raw) == static["input"]["elf_sha256"]
    elf = ELFFile(BytesIO(raw))
    segments = [s for s in elf.iter_segments() if s.header.p_type == "PT_LOAD"]

    def file_offset(rva: int) -> int:
        matches = [s for s in segments
                   if s.header.p_vaddr <= rva < s.header.p_vaddr + s.header.p_filesz]
        assert len(matches) == 1, (hex(rva), len(matches))
        segment = matches[0]
        return rva - segment.header.p_vaddr + segment.header.p_offset

    stream_rva = int(static["input"]["stream_rva"], 16)
    stream = raw[file_offset(stream_rva):file_offset(stream_rva + 55) + 1]
    assert len(stream) == 56 and sha(stream) == static["input"]["stream_sha256"]
    assert stream.hex() == static["input"]["stream_bytes_hex"]
    units = struct.unpack("<28H", stream)
    assert len(static["subsequent_raw_units_unresolved"]) == 21
    for expected_index, record in enumerate(static["subsequent_raw_units_unresolved"], start=7):
        rva = stream_rva + expected_index * 2
        assert record["stream_unit_index"] == expected_index
        assert record["rva"] == hex(rva)
        assert record["file_offset"] == hex(file_offset(rva))
        assert record["encoded"] == hex(units[expected_index])
        assert record["raw_little_endian_hex"] == raw[file_offset(rva):file_offset(rva) + 2].hex()
        assert record["dispatched_or_otherwise_consumed_on_this_proof"] is False
        assert record["semantics"] == "UNKNOWN"

    actual_segments = [{
        "file_offset": hex(s.header.p_offset), "rva": hex(s.header.p_vaddr),
        "filesz": hex(s.header.p_filesz), "memsz": hex(s.header.p_memsz),
        "flags": s.header.p_flags,
    } for s in segments]
    assert static["pt_load_segments"] == actual_segments
    cache_field = int(boundary["cache_field_rva"], 16)
    memory_matches = [s for s in segments
                      if s.header.p_vaddr <= cache_field
                      and cache_field + 8 <= s.header.p_vaddr + s.header.p_memsz]
    assert len(memory_matches) == 1
    assert not any(s.header.p_vaddr <= cache_field
                   and cache_field + 8 <= s.header.p_vaddr + s.header.p_filesz
                   for s in segments)

    relative = {
        entry.entry.r_offset: entry
        for entry in elf.get_section_by_name(".rela.dyn").iter_relocations()
        if entry.entry.r_info_type == 1027
    }
    checked_relocations = 0
    for record in static["relocation_checks"]:
        slot = int(record["slot_rva"], 16)
        assert file_offset(slot) == int(record["slot_file_offset"], 16)
        assert raw[file_offset(slot):file_offset(slot) + 8].hex() == record["raw_file_qword_hex"]
        assert record["raw_file_qword_hex"] == "0000000000000000"
        assert slot in relative and record["relocation_type"] == "R_AARCH64_RELATIVE"
        target = relative[slot].entry.r_addend
        assert target == int(record["relocation_addend"], 16)
        assert target == int(record["resolved_target_rva"], 16)
        assert file_offset(target) == int(record["resolved_target_file_offset"], 16)
        checked_relocations += 1
    assert checked_relocations == 3

    checked_static = 0
    disassembly_text = (ROOT / "prefix-handlers-aarch64.txt").read_text(encoding="utf-8")
    for decoded_range in static["decoded_ranges"]:
        for instruction in decoded_range["instructions"]:
            rva = int(instruction["rva"], 16)
            offset = file_offset(rva)
            assert offset == int(instruction["file_offset"], 16)
            assert raw[offset:offset + 4].hex() == instruction["bytes_hex"]
            line = (f"{instruction['rva']} (file {instruction['file_offset']}): "
                    f"{instruction['bytes_hex']}  {instruction['text']}")
            assert line in disassembly_text
            checked_static += 1
    assert checked_static == 164
    checked_trace = 0
    for case in cases.values():
        for instruction in case["control_flow_trace"]:
            rva = int(instruction["rva"], 16)
            offset = file_offset(rva)
            assert offset == int(instruction["file_offset"], 16)
            assert raw[offset:offset + 4].hex() == instruction["bytes_hex"]
            checked_trace += 1
    assert checked_trace == 371
    success_rvas = {int(item["rva"], 16) for item in success["control_flow_trace"]}
    assert 0x1286D4 in success_rvas and 0x12C880 in success_rvas and 0x127EEC in success_rvas
    assert 0x127F1C not in success_rvas and 0x127F20 not in success_rvas
    assert 0x12C8A0 not in success_rvas and 0x12C8A4 not in success_rvas
    assert not any(int(item["address"], 16) <= cache_field < int(item["address"], 16) + item["size"]
                   for item in success["memory_reads"])

    checks = {
        "prefix_evidence_validation_passed": True,
        "static_decoded_instructions_rechecked_against_apk_elf": checked_static,
        "emulated_target_instructions_rechecked_against_apk_elf": checked_trace,
        "relative_relocation_slots_rechecked": checked_relocations,
        "pt_load_file_mappings_rechecked": True,
        "runtime_cache_proven_file_unbacked": True,
        "runtime_cache_load_not_executed": True,
        "unresolved_raw_suffix_positions_rechecked": 21,
        "cases_validated": list(cases),
        "class_allocation_cleanup_results_explicitly_synthetic_or_fail_closed": True,
        "resolver3_result_or_cache_synthesized": False,
        "android_jni_or_game_observation": False,
    }
    artifacts = [
        "analyze_prefix.py", "emulate_prefix.py", "validate_evidence.py",
        "prefix-static.json", "prefix-emulation.json", "prefix-handlers-aarch64.txt",
    ]
    hashes = {name: sha((ROOT / name).read_bytes()) for name in artifacts}
    tools = {"python": sys.version.split()[0], "capstone": static["input"]["capstone"],
             "pyelftools": static["input"]["pyelftools"],
             "unicorn": emulation["emulator"].split()[-1]}
    record = {"scope": static["scope"], "commands": commands,
              "json_evidence_paths": {
                  "static": "research/vm-prefix/prefix-static.json",
                  "emulation": "research/vm-prefix/prefix-emulation.json",
                  "validation_record": "research/vm-prefix/validation-record.json",
              },
              "checks": checks, "tool_versions": tools, "artifact_sha256": hashes}
    (ROOT / "validation-record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    summary = "PREFIX_EVIDENCE_VALIDATION_PASSED True\n" + json.dumps(checks, indent=2)
    log.append(summary)
    (ROOT / "validation.log").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(summary)
    print("VALIDATION_COMMAND", "python research/vm-prefix/validate_evidence.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
