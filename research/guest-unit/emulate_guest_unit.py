"""Bounded real-ELF emulation through the first native locking boundary.

A local Unicorn model only; this is NOT Android, JNI, ART, or Miniclip runtime.
Synthetic input sentinels and fresh BSS are stated explicitly. It does not
claim completion of a VM unit or reconstruction of an original Java body.
"""
from __future__ import annotations
import hashlib
import json
import struct
import zipfile
from io import BytesIO
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UcError, UC_ARCH_ARM64, UC_MODE_ARM, UC_PROT_ALL
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm64_const import (UC_ARM64_REG_LR, UC_ARM64_REG_PC,
    UC_ARM64_REG_SP, UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2,
    UC_ARM64_REG_X19, UC_ARM64_REG_X21, UC_ARM64_REG_X23, UC_ARM64_REG_X27,
    UC_ARM64_REG_X29)

ROOT = Path(__file__).resolve().parent
APK = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")
APK_SHA = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
ELF_SHA = "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
LOCK_PLT = 0x14C230


def sha(value):
    return hashlib.sha256(value).hexdigest()


def main():
    assert sha(APK.read_bytes()) == APK_SHA
    with zipfile.ZipFile(APK) as archive:
        raw = archive.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
    assert len(raw) == 1403544 and sha(raw) == ELF_SHA
    elf = ELFFile(BytesIO(raw))
    symbols = list(elf.get_section_by_name(".dynsym").iter_symbols())
    imports = {entry.entry.r_offset: symbols[entry.entry.r_info_sym].name
               for entry in elf.get_section_by_name(".rela.plt").iter_relocations()
               if entry.entry.r_info_type == 1026}
    assert imports[0x156f78] == "vmInterpret"
    assert imports[0x156fa0] == "pthread_mutex_lock"

    stack = 0x301000
    caller = stack + 0x130
    registers = caller + 0x30  # exact wrapper offsets x29-0x20 / x29-0x18
    flags = caller + 0x2C      # exact wrapper flag area x29-0x24
    tls = 0x302000
    jni_env = 0x303000  # opaque placeholder, NOT an actual Android JNIEnv
    return_sentinel = 0x304000
    opaque_arg = 0x305000       # placeholder for native X1, not observed caller data
    guard = 0xA7C19E5C552D30FF

    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(0, 0x200000, UC_PROT_ALL)
    uc.mem_map(0x300000, 0x100000, UC_PROT_ALL)
    for segment in elf.iter_segments():
        if segment.header.p_type == "PT_LOAD" and segment.header.p_filesz:
            uc.mem_write(segment.header.p_vaddr, segment.data())
    relative_sites = 0
    for entry in elf.get_section_by_name(".rela.dyn").iter_relocations():
        if entry.entry.r_info_type == 1027:
            uc.mem_write(entry.entry.r_offset, struct.pack("<Q", entry.entry.r_addend))
            relative_sites += 1
    internal_slots = []
    for entry in elf.get_section_by_name(".rela.plt").iter_relocations():
        symbol = symbols[entry.entry.r_info_sym]
        if symbol.name == "getJNIWrapper":
            assert symbol.entry.st_value == 0x12F754
            uc.mem_write(entry.entry.r_offset, struct.pack("<Q", symbol.entry.st_value))
            internal_slots.append({"rva": entry.entry.r_offset, "symbol": symbol.name,
                                    "target": symbol.entry.st_value})
    assert len(internal_slots) == 1

    # After modeled prologue: use the guest wrapper's actual field layout.
    uc.reg_write(UC_ARM64_REG_SP, stack)
    uc.reg_write(UC_ARM64_REG_X29, stack + 0xD0)
    uc.reg_write(UC_ARM64_REG_X0, jni_env)
    uc.reg_write(UC_ARM64_REG_X1, caller)
    uc.reg_write(UC_ARM64_REG_X2, 0x152EC8)
    uc.reg_write(UC_ARM64_REG_X19, jni_env)
    uc.reg_write(UC_ARM64_REG_X21, 0x152EC8)
    uc.reg_write(UC_ARM64_REG_LR, return_sentinel)
    uc.mem_write(stack + 0x10, struct.pack("<Q", tls))
    uc.mem_write(tls + 0x28, struct.pack("<Q", guard))
    uc.mem_write(stack + 0xD8, struct.pack("<Q", return_sentinel))
    uc.mem_write(stack + 0xB0, struct.pack("<Q", guard))
    uc.mem_write(caller, struct.pack("<Q", 0xAD494))
    uc.mem_write(caller + 8, struct.pack("<I", 7))
    uc.mem_write(caller + 0x10, struct.pack("<Q", registers))
    uc.mem_write(caller + 0x18, struct.pack("<Q", flags))
    uc.mem_write(caller + 0x20, struct.pack("<Q", 0))
    uc.mem_write(registers, struct.pack("<Q", 0))
    # Measured II wrapper stp xzr,x1,[fp-0x18]: r1=0 and r2=x1.
    uc.mem_write(registers + 8, struct.pack("<Q", 0))
    uc.mem_write(registers + 16, struct.pack("<Q", opaque_arg))
    assert bytes(uc.mem_read(0x115C3C, 4)).hex() == "bf873ea9"
    uc.mem_write(flags, bytes([0, 0, 1]))

    events = []
    trace = []
    reads = []
    writes = []
    decoder = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)

    def state():
        return {
            "pc": hex(uc.reg_read(UC_ARM64_REG_PC)),
            "vm_stream_pointer": hex(uc.reg_read(UC_ARM64_REG_X27)),
            "encoded_unit": hex(uc.reg_read(UC_ARM64_REG_X23) & 0xffff),
            "regs_0_1": [hex(struct.unpack_from("<Q", uc.mem_read(registers, 8))[0]),
                                 hex(struct.unpack_from("<Q", uc.mem_read(registers + 8, 8))[0])],
            "flags_0_1": list(uc.mem_read(flags, 2)),
        }

    def hook(uc, address, size, _):
        if address == 0x128844:
            assert uc.reg_read(UC_ARM64_REG_X27) == 0xAD494
            assert (uc.reg_read(UC_ARM64_REG_X23) & 0xffff) == 0x003B
            events.append({"kind": "unit0_entry", **state()})
        if address == LOCK_PLT:
            events.append({"kind": "stop_before_pthread_mutex_lock",
                           "native_call_not_executed": True, **state()})
            uc.emu_stop()
            return
        if address == return_sentinel:
            raise AssertionError("unexpected return before the boundary")
        data = bytes(uc.mem_read(address, 4))
        instruction = next(decoder.disasm(data, address), None)
        assert instruction is not None, {"pc": hex(address), "bytes": data.hex(),
                                          "trace_tail": trace[-8:]}
        trace.append({"rva": hex(address), "bytes_hex": data.hex(),
                      "text": f"{instruction.mnemonic} {instruction.op_str}"})
        assert len(trace) < 256

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.hook_add(UC_HOOK_MEM_READ, lambda _uc, _access, address, size, value, data:
        reads.append({"address": hex(address), "size": size}))
    uc.hook_add(UC_HOOK_MEM_WRITE, lambda _uc, _access, address, size, value, data:
        writes.append({"address": hex(address), "size": size, "value": hex(value)}))
    error = None
    try:
        uc.emu_start(0x128324, 0x12C324, timeout=2_000_000, count=256)
    except UcError as error_value:
        error = f"{type(error_value).__name__}: {error_value}"
    final = state()
    if error or len(events) != 2 or final["pc"] != hex(LOCK_PLT):
        raise AssertionError({"error": error, "final": final, "events": events,
                              "trace_tail": trace[-12:]})
    assert [event["kind"] for event in events] == ["unit0_entry", "stop_before_pthread_mutex_lock"]
    assert trace[-1]["rva"] == "0x1280dc"
    assert raw[0x6c75e:0x6c75f] == b"B"
    result = {
        "scope": "proved entry of guest VM unit 0x003b through native cached-class path, stopping before pthread_mutex_lock",
        "original_apk_sha256": APK_SHA,
        "original_elf_sha256": ELF_SHA,
        "stream_rva": "0xad494", "stream_count": 7,
        "raw_stream": bytes(uc.mem_read(0xAD494, 14)).hex(),
        "started_after_existing_prologue": "0x128324; wrapper entry and Android linker not executed",
        "input_provenance": "original ELF, wrapper stream/count, caller fields and register/flag layouts",
        "synthetic_components": [
            "post-prologue frame, TLS/local canaries and return sentinel",
            "opaque JNIEnv and native X1 stand-ins, not caller observations",
            "fresh BSS/zero-cache model, not actual live cache state",
            "PT_LOAD contents and RELATIVE addend relocations at load-base-zero model",
            "internal getJNIWrapper definition only; no Android library implementation",
        ],
        "final_state": final,
        "events": events,
        "target_instruction_count": len(trace),
        "target_instruction_trace": trace,
        "memory_reads": reads, "memory_writes": writes,
        "relative_relocations_modeled": relative_sites,
        "internal_jump_slots_modeled": internal_slots,
        "first_unit_completed": False,
        "later_0107_reached": False,
        "literal_B_return_or_store_proven": False,
        "actual_lookup_cache_or_native_handles": "UNKNOWN",
        "next_dependency": "actual native cache and imported pthread_mutex_lock semantics/return",
        "static_B_metadata_note": "Separate accepted bridge gives static resolver0(0)='B'; this is not claimed as a completed unit-0 result here.",
        "android_jni_or_game_observed": False,
        "original_Dalvik_body_recovered": False,
        "original_nmm_bodies_recovered": "0/1412",
        "analysis_tool_sha256": sha(Path(__file__).read_bytes()),
        "emulation_error": error,
    }
    (ROOT / "guest-unit-emulated.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"verified_bounded_guest_entry": True, "instructions": len(trace),
                      "stopped_before_pthread_mutex_lock": True,
                      "unit0_completed": False, "target_final_pc": final["pc"],
                      "android_or_game_observed": False}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
