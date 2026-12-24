#!/usr/bin/env python3
"""Validate scoped third-handler receiver/JNI boundaries against APK bytes."""
from hashlib import sha256
import csv
from io import BytesIO
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
sys.path.insert(0, str(BASE / "research" / "ordinary-jni"))
from validate import DexBytes  # noqa: E402

APK = Path("C:/Users/acera/Downloads/king-mc-3.6.8.apk")
APK_SHA = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
VM_SHA = "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
CLASS = "Lcom/core/loadering/guest/IliL1;"
NAME = "OoOOoOooo"
SIG = "(Ljava/lang/String;Ljava/lang/String;Ljava/util/List;)V"


def main() -> None:
    assert sha256(APK.read_bytes()).hexdigest() == APK_SHA
    commands = []
    for args in [
        [sys.executable, "-m", "py_compile", str(HERE / "emulate.py"), str(HERE / "verify.py")],
        [sys.executable, "-X", "utf8", str(HERE / "verify.py")],
        [sys.executable, "-X", "utf8", str(HERE / "emulate.py"), "--third-boundary", "--zero-receiver"],
        [sys.executable, "-X", "utf8", str(HERE / "emulate.py"), "--third-boundary"],
        [sys.executable, "-X", "utf8", str(BASE / "research/vm-frame/analyze_frame.py")],
    ]:
        proc = subprocess.run(args, capture_output=True, text=True, check=False)
        commands.append({"command": " ".join(str(x) for x in args), "exit": proc.returncode})
        if proc.returncode:
            print(proc.stdout + "\n" + proc.stderr, flush=True)
            raise AssertionError(commands[-1])
    assert commands[0]["exit"] == commands[1]["exit"] == 0
    original_validation = json.loads((HERE / "validation.json").read_text())
    assert original_validation["status"] == "PASS"
    assert original_validation["byte_checked_original_instruction_total"] == 184
    with zipfile.ZipFile(APK) as archive:
        raw = archive.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
        dex_raw = archive.read("classes.dex")
    assert sha256(raw).hexdigest() == VM_SHA and len(raw) == 1_403_544
    elf = ELFFile(BytesIO(raw))
    dynsym = elf.get_section_by_name(".dynsym")
    gvm_relocations = []
    for reloc in elf.get_section_by_name(".rela.dyn").iter_relocations():
        if reloc.entry.r_offset == 0x156E78:
            symbol = dynsym.get_symbol(reloc.entry.r_info_sym)
            assert symbol.name == "gVm" and reloc.entry.r_info_type == 1025
            assert symbol.entry.st_value == 0x17CE98 and symbol.entry.st_size >= 0x28
            gvm_relocations.append({"symbol": symbol.name, "defined_rva": hex(symbol.entry.st_value),
                                    "size": symbol.entry.st_size, "reloc_type": reloc.entry.r_info_type})
    assert len(gvm_relocations) == 1
    dex = DexBytes(dex_raw)
    rows = dex.class_items({CLASS})[CLASS]
    matching = []
    for row in rows:
        _, name, signature = dex.method_ref(row["method_id"])
        if name == NAME and signature == SIG:
            assert row["access"] == 0x102 and row["code_off"] == 0
            matching.append(row)
        if name == "II":
            assert signature == "()V" and row["access"] == 0x101 and row["code_off"] == 0
    assert len(matching) == 1 and matching[0]["method_id"] == 31193
    nmm_map = BASE / "research/nmm-recovery/nmm_method_map_verified.csv"
    with nmm_map.open(encoding="utf-8-sig") as stream:
        target_rows = [row for row in csv.DictReader(stream)
                       if row["class"] == CLASS and row["name"] == NAME and row["signature"] == SIG]
    assert len(target_rows) == 1
    nmm = target_rows[0]
    record = int(nmm["method_record_rva"])
    wrapper = int(nmm["native_wrapper_rva"])
    matches = []
    for reloc in elf.get_section_by_name(".rela.dyn").iter_relocations():
        if reloc.entry.r_offset == record + 8:
            assert reloc.entry.r_info_type == 1027
            assert reloc.entry.r_addend == wrapper
            matches.append(reloc)
    assert len(matches) == 1
    loads = [seg.header for seg in elf.iter_segments() if seg["p_type"] == "PT_LOAD" and seg.header.p_filesz]
    mapping = {head.p_vaddr: raw[head.p_offset:head.p_offset + head.p_filesz] for head in loads}

    def filebytes(address, size=4):
        for base, contents in mapping.items():
            if base <= address and address + size <= base + len(contents):
                return contents[address - base:address - base + size]
        raise AssertionError((hex(address), size))

    result = {
        "status": "PASS", "commands": commands,
        "original_two_operation_validation_status": original_validation["status"],
        "stages": [],
        "native_declaration": {"class": CLASS, "method": NAME, "signature": SIG, "method_id": 31193,
                              "access": "0x102 (private native, non-static)", "dex_code_off": 0},
        "protected_record_binding": {"record_rva": hex(record), "wrapper_rva": hex(wrapper),
                                     "binding_offset": "+0x8", "native_wrapper_first_16_bytes": filebytes(wrapper, 16).hex()},
        "gvm_provenance_for_null_probe": gvm_relocations,
        "synthetic_objects_or_class_handles_are_not_android_observations": True,
        "android_or_game_observed": False,
        "third_operation_complete": False,
        "original_full_Java_or_Dalvik_bodies_recovered": "0/1412",
    }
    for name, file, boundary, count_cold, count_warm in [
        ("zero_receiver", "third-null.json", "ThrowNew", 125, 91),
        ("synthetic_non_null_receiver", "third-nonnull.json", "GetMethodID", 182, 148),
    ]:
        model = json.loads((HERE / file).read_text())
        assert model["third_probe_mode"] is True
        expected_trace = [count_cold, count_warm]
        for case, expected_count in zip(model["cases"], expected_trace):
            assert case["third_pending_jni_boundary"] == boundary
            assert case["third_operation_completed"] is False
            assert case["emulation_error"] is None and case["unexpected_terminal"] is None
            assert case["final_registers_0_1"] == ["0x306000", "0x0"] and case["flags_0_1"] == [1, 0]
            assert case["original_target_instruction_count"] == expected_count
            for instruction in case["original_target_instruction_trace"]:
                address = int(instruction["rva"], 16)
                assert filebytes(address).hex() == instruction["bytes_hex"]
            events = case["events"]
            assert any(e.get("kind") == "third_receiver_state" and e["receiver_index"] == 2 for e in events)
            assert any(e.get("kind") == "third_operand_read" and e["native_operand_word"] == "0x1102" for e in events)
            if name == "zero_receiver":
                receiver = next(e for e in events if e.get("kind") == "third_receiver_state")
                assert receiver["receiver_value"] == "0x0"
                pending = next(e for e in events if e.get("kind") == "stop_before_unmodeled_jni")
                assert pending["jni_function"] == "ThrowNew" and pending["jni_vtable_offset"] == "0x70"
                assert pending["jni_class_argument"] == "0x306020" and pending["message_argument"] == "0x0"
                assert pending["synthetic_exception_class_provided_by_this_model"] is True
                overrode = next(e for e in events if e.get("kind") == "explicit_zero_receiver_override")
                assert overrode["not_observed_in_game"] is True
                # The actual native null branch reaches ThrowNew, before calling it.
                assemblies = {int(row["rva"], 16): row["assembly"] for row in case["original_target_instruction_trace"]}
                assert assemblies[0x12C774] == "cbz x24, #0x12c7d4"
                assert assemblies[0x12C7D8] == "mov x1, xzr"
                assert assemblies[0x12E254] == "ldr x3, [x9, #0x70]"
                assert assemblies[0x12E258] == "ldr x8, [x8, #0x20]"
            else:
                receiver = next(e for e in events if e.get("kind") == "third_receiver_state")
                assert receiver["receiver_value"] == "0x305000"
                injected = next(e for e in events if e.get("kind") == "incoming_wrapper_receiver")
                assert injected["from_actual_ii_wrapper"] == "stp xzr,x1,[fp-0x18]"
                assert injected["opaque_arg_not_observed_java_object"] is True and injected["index"] == 2
                found = next(e for e in events if e.get("kind") == "synthetic_find_class_return")
                assert found["owner_utf8"] == "com/core/loadering/guest/IliL1"
                assert found["model_class_handle"] == "0x306060"
                assert found["real_class_or_android_lookup_observed"] is False
                pending = next(e for e in events if e.get("kind") == "stop_before_unmodeled_jni")
                assert pending["jni_function"] == "GetMethodID" and pending["jni_vtable_offset"] == "0x108"
                assert pending["method_name"] == NAME and pending["method_signature"] == SIG
                assert pending["class_argument"] == "0x306060"
                assert pending["jni_function_not_executed"] is True
                assemblies = {int(row["rva"], 16): row["assembly"] for row in case["original_target_instruction_trace"]}
                assert assemblies[0x12C784] == "mov w2, wzr"  # non-static resolver flag
                assert assemblies[0x12C788] == "ldr x8, [x8, #0x18]"
                assert assemblies[0x12C78C] == "blr x8"
            result["stages"].append({"mode": case["mode"], "receiver": name, "jni_boundary": boundary,
                                     "checked_original_instructions": expected_count,
                                     "result": "stopped before unmodeled callback; not a complete VM operation"})
    result["checked_instruction_records_including_common_prefix"] = sum(s["checked_original_instructions"] for s in result["stages"])
    assert result["checked_instruction_records_including_common_prefix"] == 546
    result["frame_index_provenance"] = json.loads((BASE / "research/vm-frame/frame-evidence.json").read_text())["caller_frame_index_proof"]
    result["nested_native_stream"] = json.loads((BASE / "research/vm-frame/frame-evidence.json").read_text())["nested_stream"]
    (HERE / "third-validation.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("THIRD_BRANCH_VALIDATION_PASS: null->ThrowNew; nonnull->IliL1.OoOOoOooo(String,String,List)GetMethodID")
    print("TOTAL_NEW_ORIGINAL_BYTECHECKS", result["checked_instruction_records_including_common_prefix"])
    print("JNI_METHOD_LOOKUP_AND_THROWNEW_NOT_EXECUTED; original full Java bodies remain 0/1412")


if __name__ == "__main__":
    main()
