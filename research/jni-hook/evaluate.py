#!/usr/bin/env python3
"""Original root-DEX declarations and direct invocations for JniHook ordinary JNI.
No Java invocation, native registration inference, or runtime-state assumption.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import sys
import zipfile

from androguard.core.dex import DEX
from loguru import logger

logger.disable("androguard")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "ordinary-jni"))
from validate import DexBytes  # noqa: E402

APK = Path("C:/Users/acera/Downloads/king-mc-3.6.8.apk")
APK_SHA256 = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
DEX_NAMES = None  # Populated from the original ZIP index; never assumed.
OWNER = "Lcom/aimline/pro/jnihooklib/JniHook;"
EXPECTED = {
    ("nativeOffset", "()V"),
    ("nativeOffset2", "()V"),
    ("setAccessible", "(Ljava/lang/Class;Ljava/lang/reflect/Field;)V"),
    ("setAccessible", "(Ljava/lang/Class;Ljava/lang/reflect/Method;)V"),
}
LIBRARY_NAMES = (
    "lib/arm64-v8a/libcrashlytics.so",
    "lib/arm64-v8a/libcrashlytics-tranpoline.so",
)


def main() -> None:
    assert hashlib.sha256(APK.read_bytes()).hexdigest() == APK_SHA256
    result = {
        "scope": "Exact owner, declaration and direct invoke census in the two original root DEX plus byte-presence checks in the two original ARM64 libraries",
        "not_proven": [
            "runtime invocation, reflection, generated/later DEX, or dynamically loaded class usage",
            "native registration, function pointer association or original Java/Dalvik method bodies",
            "local absence of a symbol/literal proves absence in dynamically shipped modules",
        ],
        "dex": [],
        "original_arm64_libraries": [],
        "member_id_is_per_dex": True,
        "new_original_dalvik_bodies": 0,
        "android_or_game_verified": False,
    }
    with zipfile.ZipFile(APK) as archive:
        assert set(n for n in archive.namelist() if n.startswith("lib/arm64-v8a/") and n.endswith(".so")) == set(LIBRARY_NAMES)
        for name in LIBRARY_NAMES:
            raw = archive.read(name)
            target_terms = (b"com/aimline/pro/jnihooklib/JniHook", b"nativeOffset", b"nativeOffset2")
            result["original_arm64_libraries"].append({
                "name": name,
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "literal_counts": {term.decode(): raw.count(term) for term in target_terms},
                "not_a_registration_proof": "Even if a literal existed, its presence alone would not establish a registration table or function binding.",
            })
        dex_names = tuple(name for name in archive.namelist()
                          if "/" not in name and name.endswith(".dex"))
        assert dex_names, "No original root DEX"
        for name in dex_names:
            raw = archive.read(name)
            dex = DEX(raw)
            parser = DexBytes(raw)
            # Query definitions, not every referenced type. The latter includes
            # thousands of external classes without class_data in this DEX.
            present_owner = {c.get_name() for c in dex.get_classes()} & {OWNER}
            if present_owner:
                declarations = parser.class_items(present_owner)[OWNER]
                owner, method_name, proto = next(
                    (parser.types[ref[0]], ref[1], ref[2])
                    for ref in map(parser.method_ref, (r["method_id"] for r in declarations))
                )
                assert owner == OWNER
            else:
                declarations = []
            native_ids = []
            methods = []
            for declaration in declarations:
                class_index, method_name, proto = parser.method_ref(declaration["method_id"])
                row = {
                    "owner": parser.types[class_index],
                    "method_name": method_name,
                    "prototype": proto,
                    "method_id": declaration["method_id"],
                    "access": declaration["access"],
                    "code_off": declaration["code_off"],
                }
                methods.append(row)
                if declaration["access"] & 0x100:
                    native_ids.append(declaration["method_id"])
            target_ids = set(native_ids)
            if declarations:
                native_methods = [m for m in methods if m["access"] & 0x100]
                assert {(m["method_name"], m["prototype"]) for m in native_methods} == EXPECTED
                assert len(native_ids) == 4
                assert all(m["code_off"] == 0 for m in native_methods)
            callers = []
            # DEX.get_methods() returns MethodIdItem on this Androguard
            # version, not EncodedMethod. Executing its get_code_off() would
            # either fail or (if skipped) produce a false zero caller count.
            for class_definition in dex.get_classes():
                owner = class_definition.get_name()
                for method in class_definition.get_methods():
                    code_off = method.get_code_off()
                    if not code_off:
                        continue
                    for code_byte_offset, instruction in method.get_instructions_idx():
                        if not instruction.get_name().startswith("invoke-"):
                            continue
                        operands = instruction.get_operands()
                        if not operands or not isinstance(operands[-1][1], int):
                            continue
                        target = operands[-1][1]
                        if target not in target_ids:
                            continue
                        assert instruction.get_raw()[2:4] == target.to_bytes(2, "little")
                        callers.append({
                            "caller_owner": owner,
                            "caller_method_ref": [method.get_name(), method.get_descriptor()],
                            "caller_method_id": method.get_method_idx(),
                            "dex_code_byte_offset": code_byte_offset,
                            "dex_code_unit": code_byte_offset // 2,
                            "target_method_id": target,
                            "invoke": instruction.get_output(),
                            "invoke_raw_hex": instruction.get_raw().hex(),
                        })
            dex_row = {
                "name": name,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "defined_owner_class": bool(declarations),
                "declarations": methods,
                "direct_invoke_callers": callers,
                "direct_caller_count": len(callers),
                "reflection_or_generated_or_later_dex_unknown": True,
            }
            result["dex"].append(dex_row)
            print(name, "definitions", len(declarations), "native_methods", len(native_ids), "direct_callers", len(callers), flush=True)
    assert len(result["original_arm64_libraries"]) == 2
    assert len(result["dex"]) == len(dex_names)
    assert hashlib.sha256(APK.read_bytes()).hexdigest() == APK_SHA256
    result["summary"] = {
        "original_dex_owner_definitions": sum(row["defined_owner_class"] for row in result["dex"]),
        "native_declarations": sum(bool(row["defined_owner_class"]) * 4 for row in result["dex"]),
        "direct_root_and_helper_dex_callers": sum(row["direct_caller_count"] for row in result["dex"]),
        "ordinary_native_registrations_or_bodies_recovered": 0,
        "registration_status": "UNKNOWN",
        "no_negative_runtime_claim": "Static census does not exclude runtime/reflection/generated or nested DEX callers or registration.",
    }
    output = Path(__file__).with_name("evidence.json")
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("JNI_HOOK_BOUNDED_EVALUATION_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
