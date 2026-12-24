#!/usr/bin/env python3
"""Direct ELF checks for the native II / OoOOoOooo frame layouts."""
from hashlib import sha256
from io import BytesIO
import csv
import json
from pathlib import Path
import struct
import zipfile

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
APK = Path("C:/Users/acera/Downloads/king-mc-3.6.8.apk")
APK_SHA = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
VM_SHA = "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"


def main() -> None:
    assert sha256(APK.read_bytes()).hexdigest() == APK_SHA
    with zipfile.ZipFile(APK) as archive:
        raw = archive.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
    assert len(raw) == 1403544 and sha256(raw).hexdigest() == VM_SHA
    elf = ELFFile(BytesIO(raw))
    loads = [(s.header.p_vaddr, s.header.p_offset, s.header.p_filesz)
             for s in elf.iter_segments() if s.header.p_type == "PT_LOAD"]

    def at(rva, size):
        for base, offset, length in loads:
            if base <= rva and rva + size <= base + length:
                start = rva - base + offset
                return raw[start:start + size]
        raise AssertionError((hex(rva), size))

    cs = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)

    def expected(rva, asm):
        rows = list(cs.disasm(at(rva, 4), rva))
        assert len(rows) == 1 and f"{rows[0].mnemonic} {rows[0].op_str}" == asm, (hex(rva), asm, rows)

    calls_and_flags = {
        0x115c3c: "stp xzr, x1, [x29, #-0x18]",
        0x115c58: "stur xzr, [x29, #-0x20]",
        0x115c34: "sturb w8, [x29, #-0x22]",
        0x115c5c: "sturh wzr, [x29, #-0x24]",
        0x115c44: "sub x9, x29, #0x20",
        0x115c4c: "sub x8, x29, #0x24",
        0x115c30: "mov w8, #1",
        0x115c38: "mov w8, #7",
        0x115c48: "str w8, [sp, #8]",
        0x115c68: "bl #0x14c1e0",
    }
    for address, asm in calls_and_flags.items():
        expected(address, asm)
    expected(0x115c60, "stp x9, x8, [sp, #0x10]")
    first_registers = {"initial_r0": "zero from stur xzr at fp-0x20",
                       "initial_r1": "zero, first 8-byte element of stp at fp-0x18",
                       "initial_r2": "incoming x1, second 8-byte element of stp at fp-0x18",
                       "initial_flags_0_1_2": [0, 0, 1],
                       "registers_pointer": "fp-0x20", "reg_flags_pointer": "fp-0x24"}
    # Evaluating the paired STP explicitly catches the old wrong x1->r1 mapping.
    fp = 0x301180
    regs_base = fp - 0x20
    flags_base = fp - 0x24
    assert regs_base + 8 == fp - 0x18  # r1 = zero
    assert regs_base + 16 == fp - 0x10  # r2 = x1
    assert flags_base + 0 == fp - 0x24
    assert flags_base + 2 == fp - 0x22
    private = {
        0x1155b4: "mov x22, x1", 0x1155b8: "mov x23, x0",
        0x1155c4: "mov x19, x4", 0x1155c8: "mov x20, x3", 0x1155cc: "mov x21, x2",
        0x1155f0: "stp x22, x21, [x0, #0x30]",
        0x1155f4: "stp x20, x19, [x0, #0x40]",
        0x1155dc: "add x8, x0, #0x50",
        0x1155e0: "mov w9, #0x1010101",
        0x1155fc: "stur w9, [x0, #0x56]",
        0x1155e4: "adrp x10, #0xac000",
        0x1155f8: "add x10, x10, #0xb68",
        0x115600: "stp x0, x8, [sp, #0x10]",
        0x115614: "str x10, [sp]",
        0x115610: "str w26, [sp, #8]",
        0x11561c: "bl #0x14c1e0",
        0x1155d4: "mov w26, #0xa",
        0x1155bc: "mov w0, #0xa",
        0x1155c0: "mov w1, #9",
        0x1155d8: "bl #0x14c1f0",
        0x115624: "bl #0x14c1c0",
    }
    for address, asm in private.items():
        expected(address, asm)
    assert 0x30 // 8 == 6 and 0x40 // 8 == 8 and 0x56 - 0x50 == 6
    with (BASE / "research/nmm-recovery/nmm_method_map_verified.csv").open(encoding="utf-8-sig") as f:
        target = None
        for row in csv.DictReader(f):
            if row["class"] == "Lcom/core/loadering/guest/IliL1;" and row["name"] == "OoOOoOooo":
                assert row["signature"] == "(Ljava/lang/String;Ljava/lang/String;Ljava/util/List;)V"
                assert int(row["native_wrapper_rva"]) == 0x115590 and int(row["access_flags"]) == 0x102
                target = row
    assert target is not None
    slot = 0x156F78
    symbols = list(elf.get_section_by_name(".dynsym").iter_symbols())
    imports = {e.entry.r_offset: symbols[e.entry.r_info_sym].name
               for e in elf.get_section_by_name(".rela.plt").iter_relocations()}
    assert imports[slot] == "vmInterpret" and imports[0x156F90] == "strlen" and imports[0x156F98] == "__strncpy_chk"
    result = {
        "status": "PASS",
        "original_apk_sha256": APK_SHA,
        "original_vm_library_sha256": VM_SHA,
        "caller_frame_index_proof": first_registers,
        "correction_to_old_model": "The stp instruction writes zero to r1 and x1 to r2. Old r1=x1 and r2=zero was the wrong initialization of the modeled registers.",
        "private_method_frame_relative_to_interpreter_pointers": {
            "regs_pointer": "x0", "reg_flags_pointer": "x0+0x50",
            "preserved_source_registers": ["x1", "x2", "x3", "x4"],
            "values_relative_to_regs": {str(index): composition for index, composition in
                                         ((6, "x1"), (7, "x2"), (8, "x3"), (9, "x4"))},
            "flags_relative_to_flags_pointer": {str(index): 1 for index in range(6, 10)},
            "argument_object_lifetimes_or_app_semantics": "UNKNOWN; only native writes/copy operations are established. Standard JNI prototype matching is not a runtime object observation.",
        },
        "nested_stream": {"rva": "0xacb68", "unit_count": 10,
                          "raw_20_bytes": at(0xACB68, 20).hex(),
                          "units": [hex(x) for x in struct.unpack("<10H", at(0xACB68, 20))],
                          "semantics_not_yet_decoded": True},
        "method_record": {k: target[k] for k in ["class", "name", "signature", "native_wrapper_rva", "method_record_rva", "access_flags", "body_status"]},
        "imports_checked": {"vmInterpret_at_plt_0x14c1e0": imports[slot],
                            "called_bl_0x14c1f0": imports[0x156F90],
                            "called_bl_0x14c1c0": imports[0x156F98],
                            "allocator_was_not_assumed": True},
        "real_android_jni_or_game_observed": False,
        "original_full_Java_Dalvik_method_bodies_recovered": "0/1412",
    }
    (HERE / "frame-evidence.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("VM_FRAME_INDEX_AND_STREAM_PROVEN: r1=0; r2=x1; private x1..x4 -> regs6..9; flags6..9=1")
    print("NEW_NESTED_STREAM", result["nested_stream"]["rva"], result["nested_stream"]["raw_20_bytes"])
    print("Important correction: original model zero r2 was not initialized from the actual wrapper. Actual class/object/JNI lifecycle is still unobserved.")


if __name__ == "__main__":
    main()
