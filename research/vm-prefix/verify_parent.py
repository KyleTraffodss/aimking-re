"""Independent byte-and-model audit for the bounded vm-prefix research result.

This validates exact APK bytes and explicit synthetic states, not Android/JNI,
the Miniclip game, an original Dalvik body, or a real method invocation.
"""
from __future__ import annotations
import hashlib
from io import BytesIO
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parent
RECORD = ROOT / "parent-validation.json"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    result: dict = {"android_jni_or_game_observed": False,
                    "original_java_dalvik_body_recovered": False,
                    "whole_method_executed": False}
    static_bytes = None
    emu_bytes = None
    try:
        apk = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")
        apk_bytes = apk.read_bytes()
        expected_apk = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
        assert sha(apk_bytes) == expected_apk
        with zipfile.ZipFile(apk) as archive:
            raw = archive.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
        assert len(raw) == 1_403_544
        assert sha(raw) == "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
        elf = ELFFile(BytesIO(raw))
        segments = [s for s in elf.iter_segments() if s.header.p_type == "PT_LOAD"]
        relocations = {
            r.entry.r_offset: r
            for r in elf.get_section_by_name(".rela.dyn").iter_relocations()
            if r.entry.r_info_type == 1027
        }

        def file_offset(rva: int) -> int:
            segments_here = [s for s in segments
                             if s.header.p_vaddr <= rva < s.header.p_vaddr + s.header.p_filesz]
            assert len(segments_here) == 1, hex(rva)
            segment = segments_here[0]
            return rva - segment.header.p_vaddr + segment.header.p_offset

        def at(rva: int, size: int) -> bytes:
            assert size > 0
            off = file_offset(rva)
            assert file_offset(rva + size - 1) == off + size - 1
            return raw[off:off + size]

        env = dict(__import__("os").environ, PYTHONDONTWRITEBYTECODE="1")
        checks = {}
        for name in ("analyze_prefix", "emulate_prefix"):
            path = ROOT / (name + ".py")
            artifact = "prefix-static.json" if name == "analyze_prefix" else "prefix-emulation.json"
            record = json.loads((ROOT / artifact).read_text(encoding="utf-8"))
            expected_hash = (record["input"]["analysis_tool_sha256"]
                             if name == "analyze_prefix" else record["analysis_tool_sha256"])
            assert sha(path.read_bytes()) == expected_hash, name
            log = ROOT / ("parent-" + name + ".log")
            with log.open("w", encoding="utf-8", newline="\n") as stream:
                completed = subprocess.run([sys.executable, "-u", str(path)],
                                           cwd=ROOT.parent.parent, env=env,
                                           stdout=stream, stderr=subprocess.STDOUT,
                                           text=True, timeout=120)
                completed.stdout = log.read_text(encoding="utf-8")
                if "PASSED" not in completed.stdout:
                    result["failure"] = log.read_text(encoding="utf-8")
                    return 1
                checks[name] = completed.returncode
        result["commands"] = {
            "python research/vm-prefix/analyze_prefix.py": checks["analyze_prefix"],
            "python research/vm-prefix/emulate_prefix.py": checks["emulate_prefix"],
        }
        assert checks == {"analyze_prefix": 0, "emulate_prefix": 0}
        static_bytes = (ROOT / "prefix-static.json").read_bytes()
        emu_bytes = (ROOT / "prefix-emulation.json").read_bytes()
        static = json.loads(static_bytes)
        emu = json.loads(emu_bytes)

        # Actual SHA-256 values of inputs, analysis code, and accepted evidence.
        source_hashes = {}
        for candidate in [apk, ROOT / "analyze_prefix.py", ROOT / "emulate_prefix.py",
                          ROOT / "verify_parent.py"]:
            source_hashes[candidate.name] = sha(candidate.read_bytes())
        accepted_static = ROOT.parent / "vm-entry-path" / "entry-static.json"
        accepted_emu = ROOT.parent / "vm-entry-path" / "entry-emulation.json"
        assert static["input"]["accepted_entry_static_sha256"] == sha(accepted_static.read_bytes())
        assert emu["input"]["accepted_static_sha256"] == static["input"]["accepted_entry_static_sha256"]
        assert emu["input"]["accepted_emulation_sha256"] == static["input"]["accepted_entry_emulation_sha256"]
        assert static["input"]["analysis_tool_sha256"] == source_hashes["analyze_prefix.py"]
        assert emu["analysis_tool_sha256"] == source_hashes["emulate_prefix.py"]
        assert static["input"]["apk_sha256"] == expected_apk
        assert static["input"]["elf_sha256"] == sha(raw)
        assert static["input"]["stream_bytes_hex"] == at(0x91D1A, 56).hex()
        assert static["input"]["stream_sha256"] == "7a61a023876d6ee6ad2bf0ba9601c37b8bc911e9476f2121fe25ed03984c074c"
        units = struct.unpack("<28H", at(0x91D1A, 56))

        # Re-derive byte identity and PT_LOAD offset for every static instruction.
        static_instructions = list(static["decoded_ranges"])
        for entry in static_instructions:
            for instruction in entry["instructions"]:
                rva = int(instruction["rva"], 16)
                assert at(rva, 4).hex() == instruction["bytes_hex"], (entry["name"], instruction)
                assert file_offset(rva) == int(instruction["file_offset"], 16)
        static_instruction_count = sum(len(entry["instructions"]) for entry in static_instructions)
        assert static_instruction_count == 164

        # Independently resolve each RELA dispatch/addend to its file-backed target.
        for record in static["relocation_checks"]:
            offset = int(record["slot_rva"], 16)
            target = relocations[offset].entry.r_addend
            assert record["raw_file_qword_hex"] == at(offset, 8).hex()
            assert int(record["slot_file_offset"], 16) == file_offset(offset)
            assert file_offset(target) == int(record["resolved_target_file_offset"], 16)
            assert target == int(record["resolved_target_rva"], 16)

        # Mapping of the unresolved cache is not a fabricated runtime initialization.
        boundary = static["unit4_to_boundary"]["first_missing_runtime_state"]
        cache_rva = int(boundary["cache_field_rva"], 16)
        assert cache_rva == 0x17B530
        assert not any(s.header.p_vaddr <= cache_rva
                       and cache_rva + 8 <= s.header.p_vaddr + s.header.p_filesz
                       for s in segments)
        assert sum(s.header.p_vaddr <= cache_rva
                   and cache_rva + 8 <= s.header.p_vaddr + s.header.p_memsz
                   for s in segments) == 1
        assert boundary["neither_branch_selected_as_runtime_fact"]
        assert not static["limits"]["original_dalvik_body_recovered"]
        assert not static["limits"]["resolver3_return_or_cache_value_modeled"]
        assert not static["limits"]["unit4_completed"]
        assert not static["limits"]["terminal_reached"]
        assert not emu["android_jni_executed"] and not emu["game_or_adb_used"]
        assert not emu["whole_method_executed"]

        cases = {case["mode"]: case for case in emu["cases"]}
        assert len(cases) == 4
        total_emulated = 0
        for case in cases.values():
            assert not case["runtime_observation"]
            assert case["emulator_error"] is None
            for instruction in case["control_flow_trace"]:
                target = int(instruction["rva"], 16)
                assert at(target, 4).hex() == instruction["bytes_hex"], (case["mode"], instruction)
            total_emulated += len(case["control_flow_trace"])

        fail = cases["stop_at_class_resolution"]
        success = cases["synthetic_success"]
        null_class = cases["synthetic_null_class"]
        null_alloc = cases["synthetic_null_allocation"]
        assert fail["final_state"]["pc_rva"] == "0x127da4"
        assert not fail["unit3_completed"]
        assert success["unit3_completed"] and success["cache_boundary_seen"]
        final = success["final_state"]
        assert final["pc_rva"] == "0x127f1c"
        assert final["vm_instruction_pointer_rva"] == "0x91d22"
        assert final["encoded_unit_w23"] == "0x109c"
        assert final["regs"][0] == "0x317000" and final["regs"][1] == "0x0"
        assert final["regs"][2:] == ["0x2222222222222222", "0xffffffff80000001", "0x4444444444444444"]
        assert final["register_flags"] == [1, 0, 1, 0, 1]
        assert success["class_boundary_seen"]
        assert success["resolver3_seen"] and not success["resolver3_result_modeled"]
        for mode, case in (("null class", null_class), ("null allocation", null_alloc)):
            assert not case["unit3_completed"] and case["common_boundary_seen"]
            assert case["final_state"]["pc_rva"] == "0x12acec"
        for case in cases.values():
            for event in case["events"]:
                if "runtime_observation" in event:
                    assert event["runtime_observation"] is False
        (ROOT / "parent-evidence-sha256.json").write_text(json.dumps({
            "prefix-static.json": sha(static_bytes),
            "prefix-emulation.json": sha(emu_bytes),
        }, indent=2) + "\n", encoding="utf-8")
        reads = [int(r["address"], 16) for r in success["memory_reads"]]
        assert cache_rva not in reads
        assert success["control_flow_trace"][-1]["rva"] == "0x127f18"
        assert not any(0x127F20 <= int(i["rva"], 16) <= 0x128088
                       for i in success["control_flow_trace"])
        assert success["cache_read_executed"] is False
        assert success["resolver3_result_modeled"] is False
        for record in static["subsequent_raw_units_unresolved"]:
            index = record["stream_unit_index"]
            assert record["encoded"] == hex(units[index])
            assert record["raw_little_endian_hex"] == at(0x91D1A + index * 2, 2).hex()
            assert record["semantics"] == "UNKNOWN"
            assert index not in (2, 3, 4, 5, 6)
        result.update({
            "original_apk_sha256": expected_apk,
            "original_elf_sha256": sha(raw),
            "source_hashes": source_hashes,
            "validated_static_instruction_instances": static_instruction_count,
            "validated_emulated_target_instruction_instances": total_emulated,
            "case_names": list(cases),
            "first_unmodeled_runtime_cache_rva": hex(cache_rva),
            "generic_dalvik_opcode_names_assigned": static["limits"]["generic_dalvik_opcode_names_assigned"],
            "readme_claim": "Actual child REPORT is reviewed separately; no claimed body recovery is accepted.",
            "all_assertions_passed": True,
        })
        return 0
    except Exception:
        result["failure"] = __import__("traceback").format_exc()
        result["all_assertions_passed"] = False
        return 1
    finally:
        RECORD.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({key: value for key, value in result.items()
                          if key != "source_hashes"}, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
