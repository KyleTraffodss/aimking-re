"""Independent read-only census using Androguard, followed by exported-map checks."""
from collections import Counter
from pathlib import Path
import csv
import hashlib
import io
import json
import zipfile

from loguru import logger
from androguard.core.dex import DEX

logger.remove()
ROOT = Path(__file__).resolve().parent
APK = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")
APK_SHA256 = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"

mapped = list(csv.DictReader((ROOT / "nmm_method_map_verified.csv").open(encoding="utf-8")))
ordinary = list(csv.DictReader((ROOT / "ordinary_jni_map.csv").open(encoding="utf-8")))
class_rows = json.loads((ROOT / "nmm_class_map_verified.json").read_text(encoding="utf-8"))
elf_summary = json.loads((ROOT / "nmm_validation_summary.json").read_text(encoding="utf-8"))

def descriptor(value):
    # Androguard formats some parameter lists with spaces; baksmali does not.
    return value.replace(" ", "")


def key(dex_name, method):
    return (dex_name, method.get_class_name(), method.get_name(), descriptor(method.get_descriptor()))

def map_key(row):
    return (row["dex"], row["class"], row["name"], descriptor(row["signature"]))

assert hashlib.sha256(APK.read_bytes()).hexdigest() == APK_SHA256
assert len(mapped) == 1412 and not elf_summary["errors"]
assert len(ordinary) == 41 and elf_summary["ordinary_jni_declarations"] == 41
assert len(elf_summary) and elf_summary["registration_count"] == 298
assert len(class_rows) == 298
assert len({map_key(row) for row in mapped}) == 1412
assert all(int(row["dex_code_off"]) == 0 for row in mapped)
assert all(row["class"][1:-1] == row["native_class_descriptor"] for row in mapped)
assert all(int(row["native_wrapper_rva"]) != 0 for row in mapped)
assert len({int(row["native_wrapper_rva"]) for row in mapped}) == 1412
assert Counter((row["dex"], row["registration_method"]) for row in mapped) == {
    ("classes.dex", "classesInit0"): 651,
    ("classes2.dex", "classesInit0"): 117,
    ("classes2.dex", "classes2Init0"): 644,
}

def jni_key(row):
    return (row["dex"], row["class"], row["name"], descriptor(row["proto"]))

census = {}
natives_by_dex = {}
with zipfile.ZipFile(APK) as apk:
    with zipfile.ZipFile(io.BytesIO(apk.read("assets/sdk/mcore.jar"))) as mcore:
        assert hashlib.sha256(mcore.read("classes.dex")).hexdigest() == "10b4be301da67790d0c7aa8cab0e69919627ee5718772dda6be5d8607f90dbb1"
        inputs = [
            ("classes.dex", apk.read("classes.dex")),
            ("classes2.dex", apk.read("classes2.dex")),
            ("mcore!classes.dex", mcore.read("classes.dex")),
        ]
    for name, data in inputs:
        dex = DEX(data)
        natives = []
        code_offsets = []
        methods_with_code = 0
        class_names = set()
        for class_def in dex.get_classes():
            class_names.add(class_def.get_name())
            for method in class_def.get_methods():
                if method.code_off:
                    methods_with_code += 1
                if method.get_access_flags() & 0x100:
                    assert method.code_off == 0
                    natives.append(key(name, method))
                    code_offsets.append(method.code_off)
        natives_by_dex[name] = set(natives)
        if name == "mcore!classes.dex":
            assert "Lcom/nmmedit/protect/NativeUtil;" not in class_names
            assert "Lcom/excelliance/kxqp/platform/ApplicationProxy;" in class_names
        census[name] = {
            "dex_sha256": hashlib.sha256(data).hexdigest(),
            "class_defs": len(list(dex.get_classes())),
            "native_declarations": len(natives),
            "unique_native_declarations": len(set(natives)),
            "native_bearing_classes": len({item[1] for item in natives}),
            "methods_with_code": methods_with_code,
            "all_native_code_offsets_zero": all(offset == 0 for offset in code_offsets),
        }
        print(name, census[name], flush=True)

assert len(natives_by_dex["mcore!classes.dex"]) == 3787
assert census["mcore!classes.dex"]["native_bearing_classes"] == 1134
assert census["mcore!classes.dex"]["methods_with_code"] == 11797
primary_natives = natives_by_dex["classes.dex"] | natives_by_dex["classes2.dex"]
mapped_keys = {map_key(row) for row in mapped}
ordinary_keys = {jni_key(row) for row in ordinary}
declared_keys = mapped_keys | ordinary_keys
print("IDENTITY_DIFFERENCE_COUNTS", len(primary_natives - declared_keys), len(declared_keys - primary_natives), flush=True)
print("ANDROGUARD_ONLY_EXAMPLES", sorted(primary_natives - declared_keys)[:20], flush=True)
print("EXPORTED_ONLY_EXAMPLES", sorted(declared_keys - primary_natives)[:20], flush=True)
assert declared_keys == primary_natives
assert not (mapped_keys & ordinary_keys)
assert len(primary_natives) == 1453
assert Counter(row["class"] for row in ordinary) == {
    "Lcom/aimline/pro/client/ProNEngine;": 24,
    "Lcom/aimline/pro/norecord/BallDataNative;": 8,
    "Lcom/aimline/pro/jnihooklib/JniHook;": 4,
    "Lcom/aimline/pro/client/XUnwind;": 3,
    "Lcom/nmmedit/protect/NativeUtil;": 2,
}
assert len({row["class"] for row in class_rows}) == 298

result = {
    "apk_sha256": APK_SHA256,
    "validator": "Androguard EncodedMethod census + CSV/JSON table assertions",
    "dex_census": census,
    "nmm_mapped_original_java_bodies_recovered": 0,
    "nmm_mapped_original_java_bodies_unrecovered": 1412,
    "ordinary_primary_jni_declarations": 41,
    "mcore_native_declarations": 3787,
    "distinct_bodiless_native_declarations_total": 5240,
    "original_java_bodies_for_ordinary_jni_or_mcore_recovered": 0,
    "all_assertions_passed": True,
    "runtime_tested": False,
}
(ROOT / "final_validation.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2), flush=True)
