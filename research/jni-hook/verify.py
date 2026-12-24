#!/usr/bin/env python3
"""Independent direct-byte validation of the JniHook caller census."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ordinary-jni"))
from validate import DexBytes  # noqa: E402

APK = Path("C:/Users/acera/Downloads/king-mc-3.6.8.apk")
EXPECTED = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"


def main() -> None:
    compile_result = subprocess.run(
        [sys.executable, "-m", "py_compile", str(HERE / "evaluate.py")],
        check=False, capture_output=True, text=True)
    assert compile_result.returncode == 0, compile_result.stderr
    result = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "evaluate.py")],
                            check=False, capture_output=True, text=True)
    print(result.stdout, end="")
    print(result.stderr, end="", file=sys.stderr)
    assert result.returncode == 0, result.returncode
    report = json.loads((HERE / "evidence.json").read_text(encoding="utf-8"))
    assert sha256(APK.read_bytes()).hexdigest() == EXPECTED
    with zipfile.ZipFile(APK) as archive:
        root_names = [name for name in archive.namelist()
                      if "/" not in name and name.endswith(".dex")]
        libraries = {row["name"]: row for row in report["original_arm64_libraries"]}
        assert set(libraries) == {name for name in archive.namelist()
                                  if name.startswith("lib/arm64-v8a/") and name.endswith(".so")}
        for name, row in libraries.items():
            raw = archive.read(name)
            assert len(raw) == row["bytes"]
            assert sha256(raw).hexdigest() == row["sha256"]
            for term, count in row["literal_counts"].items():
                assert raw.count(term.encode()) == count
        for row in report["dex"]:
            name = row["name"]
            assert name in root_names
            raw = archive.read(name)
            assert sha256(raw).hexdigest() == row["sha256"]
            parsed = DexBytes(raw)
            all_types = parsed.types
            exact_definitions = []
            # Restrict raw definitions by class_def.owner, not a method's
            # prototype or an external type reference.
            for i in range(parsed.class_count):
                record = struct.unpack_from("<IIIIIIII", raw, parsed.class_offset + i * 32)
                if all_types[record[0]] == "Lcom/aimline/pro/jnihooklib/JniHook;":
                    exact_definitions.append("Lcom/aimline/pro/jnihooklib/JniHook;")
            definitions = parsed.class_items(set(exact_definitions)) if exact_definitions else {}
            methods = definitions.get("Lcom/aimline/pro/jnihooklib/JniHook;", [])
            native_ids = []
            for method in methods:
                _, method_name, proto = parsed.method_ref(method["method_id"])
                if method["access"] & 0x100:
                    assert method["code_off"] == 0
                    native_ids.append(method["method_id"])
            assert len(native_ids) == sum(m["access"] & 0x100 != 0 for m in row["declarations"])
            assert {m["method_id"] for m in row["declarations"]} == {m["method_id"] for m in methods}
            if methods:
                assert len(exact_definitions) == 1
                assert len(native_ids) == 4
            assert row["direct_caller_count"] == len(row["direct_invoke_callers"])
            for call in row["direct_invoke_callers"]:
                assert call["target_method_id"] in native_ids
                _, method_name, proto = parsed.method_ref(call["target_method_id"])
                assert method_name == "setAccessible"
                assert proto in {
                    "(Ljava/lang/Class;Ljava/lang/reflect/Field;)V",
                    "(Ljava/lang/Class;Ljava/lang/reflect/Method;)V",
                }
                caller_items = parsed.class_items({call["caller_owner"]})[call["caller_owner"]]
                caller = next(m for m in caller_items if m["method_id"] == call["caller_method_id"])
                assert caller["code_off"] != 0
                assert call["dex_code_byte_offset"] % 2 == 0
                assert call["dex_code_byte_offset"] // 2 == call["dex_code_unit"]
                address = caller["code_off"] + 16 + call["dex_code_byte_offset"]
                invocation = raw[address:address + 6]
                assert invocation.hex() == call["invoke_raw_hex"]
                assert invocation[0] == 0x71, hex(invocation[0])  # invoke-static
                assert invocation[1] >> 4 == 2  # Class and reflected member
                assert struct.unpack_from("<H", invocation, 2)[0] == call["target_method_id"]
    assert report["summary"]["registration_status"] == "UNKNOWN"
    assert report["summary"]["direct_root_and_helper_dex_callers"] == sum(
        row["direct_caller_count"] for row in report["dex"])
    assert report["new_original_dalvik_bodies"] == 0
    assert report["android_or_game_verified"] is False
    assert sha256(APK.read_bytes()).hexdigest() == EXPECTED
    output = {
        "status": "PASS",
        "generator_exit": result.returncode,
        "compile_exit": compile_result.returncode,
        "validator_exit": 0,
        "native_declarations": report["summary"]["native_declarations"],
        "direct_invoke_callers": report["summary"]["direct_root_and_helper_dex_callers"],
        "registration_or_native_body_recovered": False,
        "runtime_or_android_verified": False,
        "direct_zero_was_discarded": "Initial use of the method-ID table instead of actual ClassDef encoded methods was invalid; this validator uses encoded code_off plus raw invoke-static bytes.",
    }
    (HERE / "validation.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print("JNI_HOOK_DIRECT_BYTE_VALIDATION=PASS")


if __name__ == "__main__":
    main()
