#!/usr/bin/env python3
"""Independent byte, metadata and state validation for string-vm emulation."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
APK = Path("C:/Users/acera/Downloads/king-mc-3.6.8.apk")
APK_HASH = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
VM_HASH = "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"


def main() -> None:
    compiled = subprocess.run([sys.executable, "-m", "py_compile", str(HERE / "emulate.py")],
                              capture_output=True, text=True, check=False)
    assert compiled.returncode == 0, compiled.stderr
    generated = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "emulate.py")],
                               capture_output=True, text=True, check=False)
    print(generated.stdout, end="")
    print(generated.stderr, file=sys.stderr, end="")
    assert generated.returncode == 0, generated.returncode
    report = json.loads((HERE / "emulated.json").read_text(encoding="utf-8"))
    assert sha256(APK.read_bytes()).hexdigest() == APK_HASH
    with zipfile.ZipFile(APK) as archive:
        raw = archive.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
    assert len(raw) == 1403544 and sha256(raw).hexdigest() == VM_HASH
    elf = ELFFile(BytesIO(raw))
    segments = [segment.header for segment in elf.iter_segments()
                if segment.header.p_type == "PT_LOAD" and segment.header.p_filesz]
    maps = {segment.p_vaddr: raw[segment.p_offset:segment.p_offset + segment.p_filesz]
            for segment in segments}

    def original(address: int, size: int) -> bytes:
        choices = [(base, mmap) for base, mmap in maps.items()
                   if base <= address and address + size <= base + len(mmap)]
        assert len(choices) == 1, (hex(address), size)
        base, mmap = choices[0]
        return mmap[address - base:address - base + size]

    assert original(0xAD494, 14).hex() == "3b00000007019a40900302115200"
    operand0 = struct.unpack("<H", original(0xAD494, 2))[0]
    operand1 = struct.unpack("<H", original(0xAD496, 2))[0]
    operand2 = struct.unpack("<H", original(0xAD498, 2))[0]
    assert (operand0, operand1, operand2) == (0x003B, 0, 0x0107)
    # The const/4's signed nibble matches the performed UBFX/SBFX calculation.
    destination = (operand2 >> 8) & 0xF
    literal = (operand2 >> 12) & 0xF
    literal = literal - 16 if literal >= 8 else literal
    assert (destination, literal) == (1, 0)
    # Metadata for string index zero, not the separate type-lookup table that
    # had previously produced B. This is what calls NewStringUTF in this case.
    assert struct.unpack("<I", original(0x90778, 4))[0] == 0
    assert struct.unpack("<I", original(0x81088, 4))[0] == 0
    string_pointer = 0x6C6F4
    assert original(string_pointer, 1) == b"\0"  # actual empty string, not guessed B
    assert original(0x6C75E, 2) == b"B\0"

    output = {
        "status": "PASS",
        "compile_exit": compiled.returncode,
        "generator_exit": generated.returncode,
        "validator_exit": 0,
        "source_library_sha256": VM_HASH,
        "validated_modes": [],
        "byte_checked_original_instruction_total": 0,
        "original_dalvik_bodies_recovered": "0/1412",
        "android_or_game_observed": False,
    }
    for case in report["cases"]:
        assert case["emulation_error"] is None
        assert case["unexpected_terminal"] is None
        assert case["second_unit_reached_and_completed"] is True
        assert case["completed_vm_instruction_count_under_model"] == 2
        assert case["actual_android_jni_or_game_observed"] is False
        assert case["returned_string_object_is_synthetic"] is True
        assert case["final_registers_0_1"] == ["0x306000", "0x0"]
        assert case["flags_0_1"] == [1, 0]
        assert len(case["original_target_instruction_trace"]) == case["original_target_instruction_count"]
        for row in case["original_target_instruction_trace"]:
            address = int(row["rva"], 16)
            raw = original(address, 4)
            assert raw.hex() == row["bytes_hex"]
        assert all(row["rva"] != "0x12c764" for row in case["original_target_instruction_trace"])
        events = case["events"]
        jni = [event for event in events if "jni_function" in event]
        mutex = [event for event in events if "model_call" in event]
        if case["mode"] == "cold":
            assert [event["jni_function"] for event in jni] == ["NewStringUTF", "NewGlobalRef"]
            assert [event["model_call"] for event in mutex] == ["pthread_mutex_lock", "pthread_mutex_unlock"]
            assert jni[0]["argument_pointer"] == hex(string_pointer)
            assert jni[0]["argument_ascii_hex"] == ""
            assert jni[0]["argument_payload_from_original_metadata"] is True
            assert jni[0]["model_return"] == "0x306000"
            assert jni[0]["jni_vtable_offset"] == "0x538"
            assert jni[1]["jni_function"] == "NewGlobalRef" and jni[1]["jni_vtable_offset"] == "0xa8"
            assert jni[1]["argument"] == "0x306000" and jni[1]["model_return"] == "0x306008"
            assert case["initial_cached_reference"] == "0"
            assert case["cache_final"] == "0x306008"
        else:
            assert case["mode"] == "warm"
            assert [event["jni_function"] for event in jni] == ["NewLocalRef"]
            assert not mutex
            assert jni[0]["argument"] == "0x306008"
            assert jni[0]["model_return"] == "0x306000"
            assert jni[0]["jni_vtable_offset"] == "0xc8"
            assert case["initial_cached_reference"] == "0x306008"
            assert case["cache_final"] == "0x306008"
        assembly = {int(row["rva"], 16): row["assembly"] for row in case["original_target_instruction_trace"]}
        expected = {
            0x12835C: "ldrh w23, [x27]",
            0x128844: "ldr x8, [sp, #0x48]",
            0x128848: "ldrh w1, [x27, #2]",
            0x128854: "blr x8",
            0x12885C: "lsr x21, x23, #8",
            0x128858: "cbz x0, #0x12acec",
            0x128880: "str x24, [x28, x21, lsl #3]",
            0x128884: "strb w8, [x20, x21]",
            0x128BE0: "ldrh w23, [x27, #4]!",
            0x1286D4: "ubfx x21, x23, #8, #4",
            0x1286F0: "sbfx w8, w23, #0xc, #4",
            0x128470: "str x8, [x28, x21, lsl #3]",
            0x128474: "strb wzr, [x20, x21]",
            0x128478: "ldrh w23, [x27, #2]!",
            0x128484: "br x8",
        }
        for address, text in expected.items():
            assert assembly[address] == text, (hex(address), assembly.get(address))
        if case["mode"] == "cold":
            assert assembly[0x128118] == "ldr x8, [x8, #0x538]"  # NewStringUTF
            assert assembly[0x128144] == "ldr x8, [x8, #0xa8]"  # NewGlobalRef
            assert assembly[0x12814C] == "str x0, [x21, #0x28]"  # global cache write
        else:
            assert assembly[0x1280C4] == "ldr x2, [x9, #0xc8]"  # NewLocalRef
        stops = [event for event in events if event.get("kind") == "stop_before_third_handler"]
        assert len(stops) == 1
        stop = stops[0]
        assert stop["native_rva"] == "0x12c764"
        assert stop["native_instruction_not_executed"] is True
        assert stop["encoded_selector_word"] == "0x409a"
        assert stop["stream_pointer"] == "0xad49a"
        assert any(event.get("kind") == "second_unit_entry" and event["unit"] == "0x0107" for event in events)
        assert any(event.get("kind") == "const4_v1_zero_store" and event["value_x8"] == "0x0" for event in events)
        assert any(event.get("kind") == "string_reference_store" and event["model_return"] == "0x306000" for event in events)
        row = {
            "mode": case["mode"],
            "original_native_instruction_count": case["original_target_instruction_count"],
            "completed_vm_operations": [
                "0x003b / 0x0000: const-string v0, raw metadata literal '' (model jobject), object flag=1",
                "0x0107: const/4 v1, #0, primitive flag=0",
            ],
            "first_string_handler_and_second_const4_completed": True,
            "third_handler_executed": False,
            "cache_and_jni": "Only NewStringUTF/NewGlobalRef/NewLocalRef/mutex returns are modeled; no Android object instances observed",
            "metadata": "gStringConstantIds[0]=0, gStringIds[0]=0, baseStrPtr=''. Separate type lookup 0 remains B.",
        }
        output["validated_modes"].append(row)
        output["byte_checked_original_instruction_total"] += len(case["original_target_instruction_trace"])
    assert sha256(APK.read_bytes()).hexdigest() == APK_HASH
    assert [row["original_native_instruction_count"] for row in output["validated_modes"]] == [109, 75]
    assert output["byte_checked_original_instruction_total"] == 184
    (HERE / "validation.json").write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
    print("STRING_VM_INDEPENDENT_VALIDATION=PASS; two VM operations; 109 cold + 75 warm original instructions; no Android")
    print("VALIDATOR_EXIT=0")


if __name__ == "__main__":
    main()
