"""Freshly rerun all bounded proofs and hash their observable outputs.

The subprocesses read the sealed APK and write only within this directory.
This script never calls a device, linker, game, external service, or Git.
"""
from __future__ import annotations

import hashlib
import importlib
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parents[1]
assert ROOT.name == "vm-semantics" and ROOT.parent.name == "research"
assert WORKSPACE.name == "aim-aim"
APK = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    report_before = (ROOT / "REPORT.md").read_bytes()
    checks = []
    for name, timeout in [("verify_method_stream.py", 300),
                          ("rerun_androguard_validation.py", 600),
                          ("emulate_terminal.py", 180)]:
        command = [sys.executable, str(ROOT / name)]
        process = subprocess.run(command, cwd=WORKSPACE, capture_output=True,
                                 encoding="utf-8", errors="replace", timeout=timeout)
        checks.append({
            "script": f"research/vm-semantics/{name}",
            "shown_command": f"python research/vm-semantics/{name}",
            "argv": command,
            "cwd": str(WORKSPACE),
            "exit_code": process.returncode,
            "stdout": process.stdout,
            "stderr": process.stderr,
        })
        if process.returncode != 0:
            (ROOT / "validation-record.json").write_text(
                json.dumps({"all_assertions_passed": False, "checks": checks}, indent=2) + "\n",
                encoding="utf-8")
            print(json.dumps(checks[-1], indent=2))
            return process.returncode

    stage_log = "\n\n".join(
        f"$ {check['shown_command']}\n{check['stdout']}{check['stderr']}"
        f"EXIT_CODE={check['exit_code']}\n" for check in checks)
    (ROOT / "final-validation.log").write_text(stage_log, encoding="utf-8")
    result = json.loads((ROOT / "result.json").read_text(encoding="utf-8"))
    emulation = json.loads((ROOT / "terminal-emulation.json").read_text(encoding="utf-8"))
    census = json.loads((ROOT / "independent-androguard-validation.json").read_text(encoding="utf-8"))

    # Hash the immutable inputs and calculate the stream through the ELF's
    # actual PT_LOAD segment rather than using RVA==file for this audit.
    apk = APK.read_bytes()
    assert sha(apk) == result["input"]["apk_sha256"]
    assert result["input"]["apk_sha256"] == "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
    with zipfile.ZipFile(io.BytesIO(apk)) as archive:
        elf = archive.read(result["input"]["zip_member"])
    assert sha(elf) == result["input"]["elf_sha256"]
    assert result["input"]["elf_sha256"] == "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
    image = ELFFile(io.BytesIO(elf))
    start_rva = int(result["stream"]["start_rva"], 16)
    count = result["stream"]["length_bytes"]
    segments = [segment for segment in image.iter_segments()
                if segment.header.p_type == "PT_LOAD"
                and segment.header.p_vaddr <= start_rva
                and start_rva + count <= segment.header.p_vaddr + segment.header.p_filesz]
    assert len(segments) == 1
    offset = start_rva - segments[0].header.p_vaddr + segments[0].header.p_offset
    assert offset == int(result["stream"]["start_file_offset"], 16)
    raw = (ROOT / "target-method-stream.bin").read_bytes()
    assert raw == elf[offset:offset + count]
    assert sha(raw) == result["stream"]["sha256"]
    assert result["declaration"]["code_item_absent"]
    assert result["declaration"]["dex_code_offset"] == 0
    assert result["declaration"]["method_index"] == 25077
    assert result["stream"]["length_code_units"] == 28
    assert result["stream"]["end_exclusive_rva"] == "0x91d52"
    assert result["terminal_opcode_semantic"]["encoded_unit"] == "0x3b3"
    assert result["terminal_opcode_semantic"]["handler_rva"] == "0x12836c"
    assert result["terminal_opcode_semantic"]["slot_rela_addend_rva"] == "0x12836c"
    assert result["terminal_opcode_semantic"]["slot_file_offset"] == "0x152490"
    assert result["terminal_opcode_semantic"]["standard_dalvik_opcode_name"] is None
    assert not result["limits"]["stream_executed_end_to_end"]
    assert result["wrapper_call"]["code_context_layout"]["tries_handlers_pointer"]["value"] == 0
    assert result["wrapper_call"]["register_flags"] == [0, 0, 1, 0, 1]
    assert len(result["relocation_table"]) == 256

    pairs = [(0x1122334455667788, "0x1122334455667788"),
             (0xfedcba9876543210, "0xfedcba9876543210")]
    assert len(emulation["cases"]) == 2
    for value, textual in pairs:
        case = next(case for case in emulation["cases"] if int(case["input_reg3"], 16) == value)
        assert case["input_reg3"] == case["return_x0"] == textual
        assert case["emulator_error"] is None
        assert case["instruction_count"] == 40
        assert case["terminal_slot_after_modeled_relocation"] == "0x12836c"
        trace = case["control_flow_trace"]
        assert trace[-1] == {"rva": "0x12dc74", "text": "ret"}
        assert any(line["text"] == "bfi x0, x8, #0x20, #0x20" for line in trace)
        assert not emulation["android_vm_or_linker_executed"]
        assert not emulation["game_or_adb_used"]
    assert census["nmm_mapped_original_java_bodies_recovered"] == 0
    assert census["nmm_mapped_original_java_bodies_unrecovered"] == 1412
    assert census["all_assertions_passed"] is True
    assert census["runtime_tested"] is False
    # The report must remain the only one reviewed/stored for this deliverable;
    # subprocesses must not alter it as a side effect.
    assert (ROOT / "REPORT.md").read_bytes() == report_before

    modules = {name: importlib.import_module(name).__version__
               for name in ["capstone", "elftools", "androguard", "unicorn"]}
    record = {
        "all_assertions_passed": True,
        "workspace": str(WORKSPACE),
        "output_directory_policy": "new proofs and records only under research/vm-semantics",
        "python": sys.version,
        "python_executable": sys.executable,
        "module_versions": modules,
        "checks": checks,
        "independent_input_and_output_revalidation": {
            "apk_sha256": sha(apk), "elf_sha256": sha(elf),
            "stream_sha256": sha(raw), "stream_bytes": len(raw),
            "emulator_cases": 2, "emulator_is_whole_method": False,
            "original_java_bodies_recovered": 0,
        },
        "game_or_adb_used": False,
        "notes": "Exit code zero and assertions pass are subprocess checks, not Android/game validation.",
    }
    (ROOT / "validation-record.json").write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    artifact_names = [
        "README.md", "REPORT.md", "verify_method_stream.py", "emulate_terminal.py",
        "rerun_androguard_validation.py", "verify_evidence.py", "result.json", "target-method-stream.bin",
        "target-wrapper-aarch64.txt", "terminal-handler-aarch64.txt",
        "terminal-emulation.json", "independent-androguard-validation.json",
        "validation-record.json", "final-validation.log",
        "nmmp-c750a945ade66f85550bb233a832fa000295ef6f.zip",
    ]
    hashes = []
    for name in artifact_names:
        artifact = ROOT / name
        assert artifact.is_file() and artifact.stat().st_size > 0
        hashes.append(f"{sha(artifact.read_bytes())}  {name}")
    (ROOT / "SHA256SUMS.txt").write_text("\n".join(hashes) + "\n", encoding="utf-8")
    for check in checks:
        print(f"EXIT_CODE={check['exit_code']} COMMAND={check['shown_command']}")
        assert "ASSERTIONS_PASSED True" in check["stdout"]
    print("STREAM_SHA256", sha(raw))
    print("TERMINAL_CASES", len(emulation["cases"]))
    print("ALL_BOUNDED_VALIDATIONS_PASSED", True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
