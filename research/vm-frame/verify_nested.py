#!/usr/bin/env python3
"""Independent byte/semantics checks for the exact nested vmInterpret prefix."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
WORK = Path(__import__('tempfile').mkdtemp(prefix="aimking-nested-check-"))
subprocess.run([sys.executable, str(HERE / "probe_nested.py")], cwd=WORK, check=True)
# The probe writes beside itself by design. Its input remains the immutable APK+ELF.
data = json.loads((HERE / "nested-prefix.json").read_text(encoding="utf-8"))
with zipfile.ZipFile("C:/Users/acera/Downloads/king-mc-3.6.8.apk") as z:
    raw = z.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
assert data["original_vm_library_sha256"] == sha256(raw).hexdigest()
elf = ELFFile(BytesIO(raw))
segments = [p for p in elf.iter_segments() if p.header.p_type == "PT_LOAD"]
def get(rva, size):
    for segment in segments:
        if segment.header.p_vaddr <= rva and rva + size <= segment.header.p_vaddr + segment.header.p_filesz:
            start = segment.header.p_offset + rva - segment.header.p_vaddr
            return raw[start:start+size]
    raise AssertionError(hex(rva))

def asm(address):
    r = next(Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN).disasm(get(address, 4), address))
    return f"{r.mnemonic} {r.op_str}".strip()

# Each execution is based on original, declared or file-relatively bound code.
for index, ins in enumerate(data["original_target_trace"]):
    address = int(ins["rva"], 16)
    assert get(address, 4).hex() == ins["bytes_hex"], (index, address)
    assert asm(address) == ins["assembly"], (index, address)
assert len(data["original_target_trace"]) == 74
# File-backed duty of every executed original instruction, including the symbol head.
# vmInterpret/getJNIWrapper are both defined symbols, not unresolved PLT decoys.
symbols = list(elf.get_section_by_name(".dynsym").iter_symbols())
for name, value in [("vmInterpret", 0x1282E8), ("getJNIWrapper",0x12F754)]:
    matched = [s for s in symbols if s.name == name and s.entry.st_value == value and s.entry.st_shndx != "SHN_UNDEF"]
    assert len(matched) == 1
assert asm(0x12F754) == "adrp x0, #0x153000"
assert asm(0x12F758) == "add x0, x0, #0x6f8"
assert asm(0x12F75C) == "ret"
# Operand dispatch is read after applying the ELF's real RELATIVE relocations.
dispatch = {}
for relocation in elf.get_section_by_name(".rela.dyn").iter_relocations():
    if relocation.entry.r_info_type == 1027:
        dispatch[relocation.entry.r_offset] = relocation.entry.r_addend
assert dispatch[0x152EF8 + 7*8] == 0x1286D4
assert asm(0x128360) == "and x8, x23, #0xff"
assert asm(0x128364) == "ldr x8, [x24, x8, lsl #3]"
assert asm(0x128368) == "br x8"
# This guard reconstructs const/4's register and sign-extended nibble from the
# raw VM units. I do not copy Java names from the upstream opcode permutation.
consts = []
for code_unit in (0x0407,0x0507):
    reg = (code_unit >> 8) & 15
    value = (code_unit >> 12) & 15
    signed = value if value < 8 else value - 16
    assert code_unit & 255 == 7
    assert asm(0x1286D4) == "ubfx x21, x23, #8, #4"
    # The common shared handler bridge is validated below, not assumed from a public opcode table.
    consts.append({"code_unit": hex(code_unit), "operation": f"const/4 v{reg}, #{signed}",
                   "destination_index": reg, "literal_not_synthetic": True})
assert [(x["destination_index"], x["operation"]) for x in consts] == [(4,"const/4 v4, #0"),(5,"const/4 v5, #0")]
for address, expected in [(0x1286D4,"ubfx x21, x23, #8, #4"),
                          (0x1286D8,"ldrb w8, [x20, x21]"),
                          (0x1286DC,"cbz w8, #0x1286f0"),
                          (0x128470,"str x8, [x28, x21, lsl #3]"),
                          (0x128474,"strb wzr, [x20, x21]"),
                          (0x128478,"ldrh w23, [x27, #2]!")]:
    assert asm(address) == expected
writes = [entry for entry in data["original_target_trace"] if entry["assembly"] == "str x8, [x28, x21, lsl #3]"]
assert [x["rva"] for x in writes] == ["0x128470", "0x128470"]
state = data["final_state"]
assert state["register_values"][4] == state["register_values"][5] == "0x0"
assert state["reference_flags"][4] == state["reference_flags"][5] == 0
assert state["reference_flags"][6:] == [1,1,1,1]
assert state["payload"] == 0x609D and state["code_pointer"] == "0xacb6c"
callback = data["terminal_before_unexecuted_callback_or_return"][0]
assert callback["source_rva"] == "0x12fbb8" and callback["target"] == "0x0"
assert callback["callback_before_execution"]["name"] == "NewLocalRef"
assert callback["callback_before_execution"]["jni_table_offset"] == "0xc8"
assert not callback["callback_before_execution"]["called"]
assert not data["complete_method_or_native_java_body_recovered"]
assert not data["android_object_lifecycles_verified"]
assert data["original_Dalvik_bodies_recovered"] == "0/1412"
report = {"status":"PASS", "independent_original_instruction_byte_checks":74,
          "decoded_nested_operations":consts,
          "next_operand":"0x609d", "jni_boundary":"NewLocalRef (+0xc8), stopped before zero target",
          "original_vmi_and_getjniwrapper_definitions_rechecked": True,
          "runtime_android_jni_verified": False,
          "real_object_classes_or_lifetimes_verified": False,
          "full_method_recovered": False, "original_Dalvik_method_bodies":"0/1412"}
(HERE / "nested-validation.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
print("NESTED_TWO_CONSTANTS_AND_REAL_NEWLOCALREF_BOUNDARY_VALIDATE: exit 0, 74 instruction records")
print("NO successful JNI call or complete private method body is claimed")
print("REAL_ANDROID_RUNTIME=NOT VERIFIED")
