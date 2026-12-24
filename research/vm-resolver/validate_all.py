"""Rerun both resolver analysis commands, then the independent byte validator."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parent.parent


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    assert ROOT.name == "vm-resolver"
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    specifications = [
        ("analyze", Path("research/vm-resolver/analyze_resolver.py"), "RESOLVER_STATIC_ASSERTIONS_PASSED True"),
        ("emulate", Path("research/vm-resolver/emulate_resolver.py"), "RESOLVER_EMULATION_ASSERTIONS_PASSED True"),
        ("independent", Path("research/vm-resolver/verify_independent.py"), "RESOLVER_INDEPENDENT_ASSERTIONS_PASSED True"),
    ]
    command_results = []
    log_parts = []
    success = True
    for name, relative, marker in specifications:
        # The third command is an additional independent gate, not a substitute
        # for rerunning both primary commands above.
        if name == "independent" and not all(item["exit_code"] == 0 for item in command_results):
            break
        command = f"python {relative.as_posix()}"
        completed = subprocess.run(
            [sys.executable, "-u", relative.as_posix()], cwd=WORKSPACE, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120,
        )
        output = completed.stdout
        marker_seen = marker in output
        command_results.append({
            "name": name, "command": command, "exit_code": completed.returncode,
            "success_marker_seen": marker_seen,
        })
        log_parts.extend([f"$ {command}", output.rstrip(), f"[exit {completed.returncode}]", ""])
        print(f"{command}: exit {completed.returncode}; marker={marker_seen}")
        if completed.returncode != 0 or not marker_seen:
            success = False
            break

    required_names = {"analyze", "emulate", "independent"}
    success = success and {item["name"] for item in command_results} == required_names
    static = json.loads((ROOT / "resolver-static.json").read_text(encoding="utf-8")) \
        if (ROOT / "resolver-static.json").exists() else {}
    emulation = json.loads((ROOT / "resolver-emulation.json").read_text(encoding="utf-8")) \
        if (ROOT / "resolver-emulation.json").exists() else {}
    independent = json.loads((ROOT / "independent-validation.json").read_text(encoding="utf-8")) \
        if (ROOT / "independent-validation.json").exists() else {}
    success = success and independent.get("all_assertions_passed") is True
    record = {
        "schema_version": 1,
        "scope": "aggregate rerun of resolver static analyzer, bounded emulator, and independent original-byte validator",
        "commands": command_results,
        "reran_static_analyzer": any(item["name"] == "analyze" and item["exit_code"] == 0 for item in command_results),
        "reran_emulator": any(item["name"] == "emulate" and item["exit_code"] == 0 for item in command_results),
        "reran_independent_validator": any(item["name"] == "independent" and item["exit_code"] == 0 for item in command_results),
        "tool_versions": {
            "python": static.get("input", {}).get("python"),
            "capstone": static.get("input", {}).get("capstone"),
            "pyelftools": static.get("input", {}).get("pyelftools"),
            "unicorn": emulation.get("emulator"),
        },
        "checks": {
            "critical_original_instruction_bytes": independent.get("direct_original_instruction_bytes_checked"),
            "static_target_instruction_instances": independent.get("static_target_instruction_instances_checked"),
            "emulated_target_instruction_instances": independent.get("emulated_target_instruction_instances_checked"),
            "findclass_boundary": "0x127f70 via JNIEnv +0x30; real return UNKNOWN",
            "selected_method_lookup_boundary": "0x128010 via JNIEnv +0x388; call not executed, method ID UNKNOWN",
            "unselected_method_lookup": "+0x108 at 0x128000 because accepted w2=1 takes +0x388",
            "fresh_cache_zero_runtime_fact": False,
            "android_jni_or_game_observed": False,
        },
        "decoded_metadata": independent.get("decoded_metadata"),
        "analysis_tool_sha256": {
            name: sha(ROOT / name) for name in (
                "analyze_resolver.py", "emulate_resolver.py", "verify_independent.py", "validate_all.py")
        },
        "evidence_sha256": {
            name: sha(ROOT / name) for name in (
                "resolver-static.json", "resolver-emulation.json", "independent-validation.json")
            if (ROOT / name).exists()
        },
        "original_java_dalvik_body_recovered": False,
        "all_assertions_passed": success,
    }
    (ROOT / "validation-record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    (ROOT / "validation.log").write_text("\n".join(log_parts) + "\n", encoding="utf-8")

    if success:
        manifest_files = [
            "analyze_resolver.py", "emulate_resolver.py", "verify_independent.py", "validate_all.py",
            "report.md", "resolver-aarch64.txt", "resolver-static.json", "resolver-emulation.json",
            "independent-validation.json", "validation-record.json", "validation.log",
        ]
        assert all((ROOT / name).is_file() for name in manifest_files)
        (ROOT / "SHA256SUMS").write_text(
            "".join(f"{sha(ROOT / name)}  {name}\n" for name in manifest_files), encoding="utf-8")
    print("RESOLVER_AGGREGATE_VALIDATION_PASSED", success)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
