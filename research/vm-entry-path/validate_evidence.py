"""Run and independently validate the bounded vm-entry-path evidence."""
from __future__ import annotations

import hashlib
import json
from io import BytesIO
import os
from pathlib import Path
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
    relative = f"research/vm-entry-path/{script}"
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    completed = subprocess.run([sys.executable, relative], cwd=WORKSPACE, env=env,
                               capture_output=True, text=True, timeout=120, check=False)
    return {
        "command": f"python {relative}", "resolved_python": sys.executable,
        "cwd": str(WORKSPACE), "exit_code": completed.returncode,
        "stdout": completed.stdout, "stderr": completed.stderr,
    }


def main() -> int:
    commands = [invoke("analyze_entry.py"), invoke("emulate_entry.py")]
    log = []
    for command in commands:
        log.extend(["$ " + command["command"], command["stdout"], command["stderr"],
                    f"EXIT_CODE={command['exit_code']}"])
    if any(command["exit_code"] != 0 for command in commands):
        (ROOT / "validation.log").write_text("\n".join(log), encoding="utf-8")
        (ROOT / "validation-record.json").write_text(json.dumps({"commands": commands}, indent=2) + "\n",
                                                       encoding="utf-8")
        print("FINAL_EVIDENCE_VALIDATION_PASSED", False)
        return 1

    static = json.loads((ROOT / "entry-static.json").read_text(encoding="utf-8"))
    emulation = json.loads((ROOT / "entry-emulation.json").read_text(encoding="utf-8"))
    assert sha((ROOT / "analyze_entry.py").read_bytes()) == static["input"]["analysis_tool_sha256"]
    assert static["next_unit"]["dispatch_slot_file_offset"] == "0x152288"
    assert sha((ROOT / "emulate_entry.py").read_bytes()) == emulation["analysis_tool_sha256"]
    assert static["first_unit"]["encoded"] == "0x2007"
    assert static["first_unit"]["handler_rva"] == "0x1286d4"
    assert static["first_unit"]["destination_register"] == 0
    assert static["first_unit"]["written_reg0_bits64"] == "0x2"
    assert static["first_unit"]["written_reg_flag0"] == 0
    assert static["first_unit"]["pc_after_rva"] == "0x91d1c"
    assert static["next_unit"]["encoded"] == "0x72"
    assert static["next_unit"]["operand_encoded"] == "0x285"
    assert static["next_unit"]["operand_is_dispatched_as_an_instruction"] is False
    assert static["next_unit"]["resolver0_lookup"]["nul_terminated_ascii"] == "[Ljava/lang/Object;"
    assert static["next_unit"]["descriptor_dispatch"]["discriminator_ascii"] == "L"
    assert static["next_unit"]["descriptor_dispatch"]["jump_target_rva"] == "0x128c40"
    assert static["next_unit"]["class_resolution"]["input_ascii"] == "Ljava/lang/Object;"
    assert static["next_unit"]["class_resolution"]["L_fallback_derived_ascii"] == "java/lang/Object"
    assert static["next_unit"]["allocation_edge_after_nonnull_class"]["arguments"] == {
        "x0": "native JNIEnv pointer", "w1": "2", "x2": "class resolver result", "x3": "0"
    }
    assert static["next_unit"]["bounded_success_edge_only"]["next_pc_rva"] == "0x91d20"
    assert static["next_unit"]["bounded_success_edge_only"]["next_encoded"] == "0x107"

    assert emulation["android_linker_executed"] is False
    assert emulation["android_jni_executed"] is False
    assert emulation["game_or_adb_used"] is False
    assert emulation["whole_method_executed"] is False
    assert len(emulation["cases"]) == 4
    cases = {case["mode"]: case for case in emulation["cases"]}
    assert set(cases) == {"stop_at_class_resolution", "synthetic_success",
                          "synthetic_null_class", "synthetic_null_allocation"}
    for case in cases.values():
        assert case["runtime_observation"] is False and case["emulator_error"] is None
        assert case["unit2_handler_executed"] is False
    fail = cases["stop_at_class_resolution"]
    assert fail["class_boundary_seen"] and not fail["common_boundary_seen"] and not fail["next_unit_boundary_seen"]
    assert fail["final_state"]["pc_rva"] == "0x127da4"
    assert fail["final_state"]["vm_instruction_pointer_rva"] == "0x91d1c"
    assert fail["final_state"]["regs"][0] == "0x2"
    assert fail["final_state"]["register_flags"] == [0, 0, 1, 0, 1]
    boundary = next(event for event in fail["events"] if event["kind"] == "class_resolution_boundary")
    assert boundary["argument_ascii"] == "Ljava/lang/Object;"
    success = cases["synthetic_success"]
    assert success["class_boundary_seen"] and success["next_unit_boundary_seen"] and not success["common_boundary_seen"]
    assert success["final_state"]["pc_rva"] == "0x1286d4"
    assert success["final_state"]["vm_instruction_pointer_rva"] == "0x91d20"
    assert success["final_state"]["encoded_unit_w23"] == "0x107"
    assert success["final_state"]["register_flags"] == [1, 0, 1, 0, 1]
    allocation = next(event for event in success["events"] if event["kind"] == "synthetic_jni_slot_0x560_return")
    assert allocation["runtime_observation"] is False
    assert allocation["w1"] == "0x2" and allocation["x3"] == "0x0"
    class_return = next(event for event in success["events"] if event["kind"] == "synthetic_class_resolver_return")
    assert allocation["x2"] == class_return["result"]
    assert allocation["result"] == success["final_state"]["regs"][0]
    for mode in ("synthetic_null_class", "synthetic_null_allocation"):
        case = cases[mode]
        assert case["common_boundary_seen"] and not case["next_unit_boundary_seen"]
        assert case["final_state"]["pc_rva"] == "0x12acec"
        assert case["final_state"]["vm_instruction_pointer_rva"] == "0x91d1c"

    apk_bytes = APK.read_bytes()
    assert sha(apk_bytes) == static["input"]["apk_sha256"]
    with zipfile.ZipFile(APK) as archive:
        raw = archive.read(static["input"]["zip_member"])
    assert sha(raw) == static["input"]["elf_sha256"]
    elf = ELFFile(BytesIO(raw))
    segments = [s for s in elf.iter_segments() if s.header.p_type == "PT_LOAD"]

    def file_offset(rva: int) -> int:
        matches = [s for s in segments if s.header.p_vaddr <= rva < s.header.p_vaddr + s.header.p_filesz]
        assert len(matches) == 1
        segment = matches[0]
        return rva - segment.header.p_vaddr + segment.header.p_offset

    relocation_offsets = {
        entry.entry.r_offset
        for entry in elf.get_section_by_name(".rela.dyn").iter_relocations()
        if entry.entry.r_info_type == 1027
    }
    checked_dispatch_slots = 0
    for unit in (static["first_unit"], static["next_unit"]):
        slot_rva = int(unit["dispatch_slot_rva"], 16)
        offset = file_offset(slot_rva)
        assert offset == int(unit["dispatch_slot_file_offset"], 16)
        assert slot_rva in relocation_offsets
        assert unit["dispatch_slot_raw_file_hex"] == "0000000000000000"
        checked_dispatch_slots += 1
    checked_instructions = 0
    text = (ROOT / "entry-handlers-aarch64.txt").read_text(encoding="utf-8")
    for decoded_range in static["decoded_ranges"]:
        for instruction in decoded_range["instructions"]:
            rva = int(instruction["rva"], 16)
            offset = file_offset(rva)
            assert offset == int(instruction["file_offset"], 16)
            assert raw[offset:offset + 4].hex() == instruction["bytes_hex"]
            line = f"{instruction['rva']} (file {instruction['file_offset']}): {instruction['bytes_hex']}  {instruction['text']}"
            assert line in text
            checked_instructions += 1
    checked_trace_instructions = 0
    for case in cases.values():
        for instruction in case["control_flow_trace"]:
            rva = int(instruction["rva"], 16)
            offset = file_offset(rva)
            assert raw[offset:offset + 4].hex() == instruction["bytes_hex"]
            checked_trace_instructions += 1

    checks = {
        "final_evidence_validation_passed": True,
        "static_decoded_instructions_rechecked_against_apk_elf": checked_instructions,
        "emulated_target_instructions_rechecked_against_apk_elf": checked_trace_instructions,
        "dispatch_slot_file_offsets_and_relocations_rechecked": checked_dispatch_slots,
        "cases_validated": list(cases),
        "all_external_results_explicitly_synthetic_or_fail_closed": True,
        "android_jni_or_game_observation": False,
    }
    artifacts = [
        "analyze_entry.py", "emulate_entry.py", "validate_evidence.py",
        "entry-static.json", "entry-emulation.json", "entry-handlers-aarch64.txt",
    ]
    hashes = {name: sha((ROOT / name).read_bytes()) for name in artifacts}
    tools = {"python": sys.version.split()[0], "capstone": static["input"]["capstone"],
             "pyelftools": static["input"]["pyelftools"], "unicorn": emulation["emulator"].split()[-1]}
    record = {"scope": static["scope"], "commands": commands, "checks": checks,
              "tool_versions": tools, "artifact_sha256": hashes}
    (ROOT / "validation-record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    summary = "FINAL_EVIDENCE_VALIDATION_PASSED True\n" + json.dumps(checks, indent=2)
    log.append(summary)
    (ROOT / "validation.log").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(summary)
    print("VALIDATION_COMMAND", "python research/vm-entry-path/validate_evidence.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
