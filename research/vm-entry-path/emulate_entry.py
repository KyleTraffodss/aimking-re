"""Bounded Unicorn execution of the verified NMM entry prefix.

This is not Android/JNI/game execution. The fail-closed case stops before the
class resolver. Other cases return explicitly synthetic class/allocation values
and stop at the next unit or before the common handling block. No return value
is presented as an observed runtime value.
"""
from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path
import platform
import struct
import zipfile

import capstone
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
import elftools
from elftools.elf.elffile import ELFFile
import unicorn
from unicorn import Uc, UcError
from unicorn.arm64_const import (
    UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_SP, UC_ARM64_REG_X0,
    UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3, UC_ARM64_REG_X19,
    UC_ARM64_REG_X21, UC_ARM64_REG_X23, UC_ARM64_REG_X24, UC_ARM64_REG_X27,
    UC_ARM64_REG_X28, UC_ARM64_REG_X29,
)

ROOT = Path(__file__).resolve().parent
APK = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")
STATIC = json.loads((ROOT / "entry-static.json").read_text(encoding="utf-8"))
APK_SHA256 = STATIC["input"]["apk_sha256"]
LIBRARY = STATIC["input"]["zip_member"]
ELF_SHA256 = STATIC["input"]["elf_sha256"]
STREAM = int(STATIC["input"]["stream_rva"], 16)
UNITS = list(struct.unpack("<28H", bytes.fromhex(STATIC["input"]["stream_bytes_hex"])))
RESOLVER = int(STATIC["next_unit"]["resolver_table_rva"], 16)
HANDLER0 = int(STATIC["first_unit"]["handler_rva"], 16)
CLASS_RESOLVER = int(STATIC["next_unit"]["class_resolution"]["resolver_rva"], 16)
COMMON = int(STATIC["next_unit"]["class_resolution"]["null_branch_rva"], 16)
UNIT2_HANDLER = int(STATIC["next_unit"]["bounded_success_edge_only"]["unit2_handler_rva_not_entered_on_this_prefix"], 16)
START = 0x128324

IMAGE_SIZE = 0x200000
SCRATCH = 0x300000
SCRATCH_SIZE = 0x100000
STACK_POINTER = SCRATCH + 0x1000  # start is after the actual 0x130-byte prologue
CALLER_CONTEXT = STACK_POINTER + 0x130
REGISTERS = SCRATCH + 0x10000
REGISTER_FLAGS = SCRATCH + 0x11000
TLS = SCRATCH + 0x12000
RETURN_SENTINEL = SCRATCH + 0x13000
JNIENV = SCRATCH + 0x14000
JNI_VTABLE = SCRATCH + 0x15000
CLASS_SENTINEL = SCRATCH + 0x16000
ARRAY_SENTINEL = SCRATCH + 0x17000
ARRAY_CALL_SENTINEL = SCRATCH + 0x18000
DELETE_CALL_SENTINEL = SCRATCH + 0x19000
GUARD = 0xA7C19E5C552D30FF


def hx(value: int) -> str:
    return hex(value)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def qword(uc: Uc, address: int) -> int:
    return struct.unpack("<Q", uc.mem_read(address, 8))[0]


def c_string(uc: Uc, address: int, limit: int = 256) -> bytes:
    result = bytearray()
    for offset in range(limit):
        byte = bytes(uc.mem_read(address + offset, 1))
        if byte == b"\0":
            return bytes(result)
        result.extend(byte)
    raise AssertionError("unterminated modeled string")


def run_case(mode: str) -> dict:
    assert mode in {"stop_at_class_resolution", "synthetic_success", "synthetic_null_class", "synthetic_null_allocation"}
    apk_bytes = APK.read_bytes()
    assert sha(apk_bytes) == APK_SHA256
    with zipfile.ZipFile(APK) as archive:
        raw = archive.read(LIBRARY)
    assert len(raw) == 1_403_544 and sha(raw) == ELF_SHA256
    elf = ELFFile(BytesIO(raw))
    assert elf.elfclass == 64 and elf.little_endian and elf.header.e_machine == "EM_AARCH64"

    uc = Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0, IMAGE_SIZE, unicorn.UC_PROT_ALL)
    uc.mem_map(SCRATCH, SCRATCH_SIZE, unicorn.UC_PROT_ALL)
    # Map PT_LOAD bytes by p_vaddr, not by assuming every file offset is an RVA.
    for segment in elf.iter_segments():
        if segment.header.p_type == "PT_LOAD" and segment.header.p_filesz:
            uc.mem_write(segment.header.p_vaddr, segment.data())
    # Model only ELF relative relocations with load base zero. The meaningful
    # on-disk table values are RELA addends, not observed Android loader data.
    relative_count = 0
    for entry in elf.get_section_by_name(".rela.dyn").iter_relocations():
        if entry.entry.r_info_type == 1027:
            uc.mem_write(entry.entry.r_offset, struct.pack("<Q", entry.entry.r_addend))
            relative_count += 1
    # Execute the target's real PLT thunk and 12-byte getJNIWrapper body. This
    # one defined JUMP_SLOT is statically resolved; no Android linker is run.
    dynsym = list(elf.get_section_by_name(".dynsym").iter_symbols())
    internal_jump_slots = []
    for entry in elf.get_section_by_name(".rela.plt").iter_relocations():
        symbol = dynsym[entry.entry.r_info_sym]
        if symbol.name == "getJNIWrapper":
            assert symbol.entry.st_shndx != "SHN_UNDEF" and symbol.entry.st_value == 0x12F754
            uc.mem_write(entry.entry.r_offset, struct.pack("<Q", symbol.entry.st_value))
            internal_jump_slots.append({"got_rva": hx(entry.entry.r_offset), "symbol": symbol.name,
                                        "target_rva": hx(symbol.entry.st_value)})
    assert len(internal_jump_slots) == 1

    # Initial structure matches the actual wrapper. regs[2..4] contain explicit
    # synthetic stand-ins for unavailable native arguments; none should be read
    # on the bounded prefix. regs[0..1] and all five initial flag bytes are exact.
    uc.reg_write(UC_ARM64_REG_SP, STACK_POINTER)
    uc.reg_write(UC_ARM64_REG_X29, STACK_POINTER + 0xD0)
    uc.reg_write(UC_ARM64_REG_X0, JNIENV)
    uc.reg_write(UC_ARM64_REG_X1, CALLER_CONTEXT)
    uc.reg_write(UC_ARM64_REG_X2, RESOLVER)
    uc.reg_write(UC_ARM64_REG_X19, JNIENV)
    uc.reg_write(UC_ARM64_REG_X21, RESOLVER)
    uc.reg_write(UC_ARM64_REG_LR, RETURN_SENTINEL)
    uc.mem_write(STACK_POINTER + 0x10, struct.pack("<Q", TLS))
    uc.mem_write(TLS + 0x28, struct.pack("<Q", GUARD))
    uc.mem_write(STACK_POINTER + 0xD0 + 8, struct.pack("<Q", RETURN_SENTINEL))
    uc.mem_write(STACK_POINTER + 0xD0 - 0x20, struct.pack("<Q", GUARD))
    uc.mem_write(CALLER_CONTEXT, struct.pack("<Q", STREAM))
    uc.mem_write(CALLER_CONTEXT + 8, struct.pack("<I", 28))
    uc.mem_write(CALLER_CONTEXT + 0x10, struct.pack("<Q", REGISTERS))
    uc.mem_write(CALLER_CONTEXT + 0x18, struct.pack("<Q", REGISTER_FLAGS))
    uc.mem_write(CALLER_CONTEXT + 0x20, struct.pack("<Q", 0))
    synthetic_regs = (0, 0, 0x2222222222222222, 0xFFFFFFFF80000001, 0x4444444444444444)
    uc.mem_write(REGISTERS, struct.pack("<5Q", *synthetic_regs))
    uc.mem_write(REGISTER_FLAGS, bytes([0, 0, 1, 0, 1]))
    uc.mem_write(JNIENV, struct.pack("<Q", JNI_VTABLE))
    uc.mem_write(JNI_VTABLE + 0x560, struct.pack("<Q", ARRAY_CALL_SENTINEL))
    uc.mem_write(JNI_VTABLE + 0xB8, struct.pack("<Q", DELETE_CALL_SENTINEL))

    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    trace = []
    reads = []
    writes = []
    events = []
    handler0_entries = 0
    class_boundary_seen = False
    next_unit_boundary_seen = False
    common_boundary_seen = False
    emulator_error = None

    def snapshot() -> dict:
        return {
            "pc_rva": hx(uc.reg_read(UC_ARM64_REG_PC)),
            "vm_instruction_pointer_rva": hx(uc.reg_read(UC_ARM64_REG_X27)),
            "encoded_unit_w23": hx(uc.reg_read(UC_ARM64_REG_X23) & 0xFFFF),
            "regs": [hx(qword(uc, REGISTERS + index * 8)) for index in range(5)],
            "register_flags": list(bytes(uc.mem_read(REGISTER_FLAGS, 5))),
        }

    def record_event(kind: str, **fields) -> None:
        events.append({"kind": kind, **fields})

    def on_code(uc: Uc, address: int, size: int, _) -> None:
        nonlocal handler0_entries, class_boundary_seen, next_unit_boundary_seen, common_boundary_seen
        if address == HANDLER0:
            handler0_entries += 1
            if handler0_entries == 2:
                next_unit_boundary_seen = True
                record_event("stop_before_unit3_handler", **snapshot())
                uc.emu_stop()
                return
        if address == CLASS_RESOLVER:
            class_boundary_seen = True
            argument = c_string(uc, uc.reg_read(UC_ARM64_REG_X1))
            assert argument == b"Ljava/lang/Object;"
            record_event("class_resolution_boundary", pc_rva=hx(address),
                         return_to_rva=hx(uc.reg_read(UC_ARM64_REG_LR)),
                         x0_jnienv=hx(uc.reg_read(UC_ARM64_REG_X0)),
                         x1_rva=hx(uc.reg_read(UC_ARM64_REG_X1)), argument_ascii=argument.decode("ascii"),
                         mode=mode)
            if mode == "stop_at_class_resolution":
                record_event("fail_closed_before_class_resolver_return", **snapshot())
                uc.emu_stop()
                return
            result = 0 if mode == "synthetic_null_class" else CLASS_SENTINEL
            record_event("synthetic_class_resolver_return", result=hx(result), runtime_observation=False)
            uc.reg_write(UC_ARM64_REG_X0, result)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
            return
        if address == ARRAY_CALL_SENTINEL:
            result = 0 if mode == "synthetic_null_allocation" else ARRAY_SENTINEL
            record_event("synthetic_jni_slot_0x560_return", return_to_rva=hx(uc.reg_read(UC_ARM64_REG_LR)),
                         x0=hx(uc.reg_read(UC_ARM64_REG_X0)), w1=hx(uc.reg_read(UC_ARM64_REG_X1) & 0xFFFFFFFF),
                         x2=hx(uc.reg_read(UC_ARM64_REG_X2)), x3=hx(uc.reg_read(UC_ARM64_REG_X3)),
                         result=hx(result), standard_jni_abi_name="NewObjectArray", runtime_observation=False)
            uc.reg_write(UC_ARM64_REG_X0, result)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
            return
        if address == DELETE_CALL_SENTINEL:
            record_event("synthetic_jni_slot_0xb8_return", return_to_rva=hx(uc.reg_read(UC_ARM64_REG_LR)),
                         x1=hx(uc.reg_read(UC_ARM64_REG_X1)),
                         standard_jni_abi_name="DeleteLocalRef", runtime_observation=False)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
            return
        if address == COMMON:
            common_boundary_seen = True
            record_event("stop_before_unreconstructed_common_block", **snapshot())
            uc.emu_stop()
            return
        if address == RETURN_SENTINEL:
            raise AssertionError("unexpected interpreter return")
        assert address < IMAGE_SIZE, hx(address)
        instruction = next(md.disasm(bytes(uc.mem_read(address, 4)), address), None)
        assert instruction is not None and instruction.size == 4, hx(address)
        trace.append({"rva": hx(address), "bytes_hex": bytes(instruction.bytes).hex(),
                      "text": f"{instruction.mnemonic} {instruction.op_str}".rstrip()})
        assert len(trace) <= 512

    uc.hook_add(unicorn.UC_HOOK_CODE, on_code)
    uc.hook_add(unicorn.UC_HOOK_MEM_READ,
                lambda uc, access, address, size, value, data: reads.append({"address": hx(address), "size": size}))
    uc.hook_add(unicorn.UC_HOOK_MEM_WRITE,
                lambda uc, access, address, size, value, data: writes.append({"address": hx(address), "size": size,
                                                                                "value": hx(value)}))
    try:
        uc.emu_start(START, 0, timeout=2_000_000, count=512)
    except UcError as error:
        emulator_error = f"{type(error).__name__}: {error}"
    assert emulator_error is None, (emulator_error, trace[-20:], events)
    executed_rvas = {int(step["rva"], 16) for step in trace}
    assert HANDLER0 in executed_rvas and 0x128BF0 in executed_rvas and 0x127BD8 in executed_rvas
    assert UNIT2_HANDLER not in executed_rvas
    assert 0x12F754 in executed_rvas and 0x12F75C in executed_rvas  # real getJNIWrapper body
    argument_read_addresses = {int(item["address"], 16) for item in reads}
    for index in (2, 3, 4):
        assert not any(REGISTERS + index * 8 <= address < REGISTERS + (index + 1) * 8
                       for address in argument_read_addresses)
    for offset in (0, 2, 4):
        assert STREAM + offset in argument_read_addresses

    if mode == "stop_at_class_resolution":
        assert class_boundary_seen and not next_unit_boundary_seen and not common_boundary_seen
        assert qword(uc, REGISTERS) == 2 and bytes(uc.mem_read(REGISTER_FLAGS, 1)) == b"\0"
        assert uc.reg_read(UC_ARM64_REG_X27) == STREAM + 2
    elif mode == "synthetic_success":
        assert class_boundary_seen and next_unit_boundary_seen and not common_boundary_seen
        assert qword(uc, REGISTERS) == ARRAY_SENTINEL
        assert bytes(uc.mem_read(REGISTER_FLAGS, 1)) == b"\1"
        assert uc.reg_read(UC_ARM64_REG_X27) == STREAM + 6
        assert (uc.reg_read(UC_ARM64_REG_X23) & 0xFFFF) == 0x0107
        array_event = next(event for event in events if event["kind"] == "synthetic_jni_slot_0x560_return")
        assert array_event["w1"] == "0x2" and array_event["x2"] == hx(CLASS_SENTINEL) and array_event["x3"] == "0x0"
    else:
        assert class_boundary_seen and common_boundary_seen and not next_unit_boundary_seen
        assert uc.reg_read(UC_ARM64_REG_X27) == STREAM + 2
        if mode == "synthetic_null_allocation":
            array_event = next(event for event in events if event["kind"] == "synthetic_jni_slot_0x560_return")
            assert array_event["result"] == "0x0"
            delete_event = next(event for event in events if event["kind"] == "synthetic_jni_slot_0xb8_return")
            assert delete_event["x1"] == hx(CLASS_SENTINEL)

    return {
        "mode": mode, "runtime_observation": False,
        "instruction_count_before_boundary": len(trace),
        "initial_regs": [hx(value) for value in synthetic_regs],
        "initial_reg0_and_flags_are_actual_wrapper_values": True,
        "initial_other_argument_storage_is_synthetic": True,
        "final_state": snapshot(), "events": events,
        "class_boundary_seen": class_boundary_seen,
        "next_unit_boundary_seen": next_unit_boundary_seen,
        "common_boundary_seen": common_boundary_seen,
        "unit2_handler_executed": False,
        "control_flow_trace": trace,
        "memory_reads": reads, "memory_writes": writes,
        "relative_relocations_modeled": relative_count,
        "defined_jump_slots_modeled": internal_jump_slots,
        "emulator_error": emulator_error,
    }


def main() -> int:
    cases = [run_case(mode) for mode in
             ("stop_at_class_resolution", "synthetic_success", "synthetic_null_class", "synthetic_null_allocation")]
    result = {
        "scope": "actual VM entry through the next bounded edge, with explicit external-result models",
        "emulator": f"Unicorn {unicorn.__version__}", "python": platform.python_version(),
        "capstone": capstone.__version__, "pyelftools": elftools.__version__,
        "analysis_tool": Path(__file__).name, "analysis_tool_sha256": sha(Path(__file__).read_bytes()),
        "entry_rva": hx(START), "stream_entry_rva": hx(STREAM),
        "prologue_handling": "starts at 0x128324 after the actual prologue and separately initializes its saved TLS/caller-frame state",
        "android_linker_executed": False, "android_jni_executed": False,
        "game_or_adb_used": False, "whole_method_executed": False,
        "synthetic_components": [
            "TLS canary storage and return sentinel", "native argument stand-ins regs[2..4] (not read on this prefix)",
            "class resolver return except in fail-closed case", "JNI slot +0x560 allocation result where reached",
            "JNI slot +0xb8 cleanup return where reached", "RELATIVE relocations and one defined getJNIWrapper JUMP_SLOT at load base zero",
        ],
        "cases": cases,
    }
    (ROOT / "entry-emulation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for case in cases:
        print(json.dumps({"mode": case["mode"], "instructions": case["instruction_count_before_boundary"],
                          "class_boundary": case["class_boundary_seen"],
                          "unit3_boundary": case["next_unit_boundary_seen"],
                          "common_boundary": case["common_boundary_seen"],
                          "final": case["final_state"], "error": case["emulator_error"]}, indent=2))
    print("ENTRY_EMULATION_ASSERTIONS_PASSED", True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
