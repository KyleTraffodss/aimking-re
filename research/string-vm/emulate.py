#!/usr/bin/env python3
"""Bounded two-mode emulation of the original NMM string-resolver unit.

Local CPU execution of the actual original ELF, with an explicitly synthetic
JNIEnv table and model-only interned strings. This is not an Android/JNI/ART
runtime and must not be reported as an observed game method execution.
"""
from __future__ import annotations
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import zipfile

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UcError, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_PROT_ALL
from unicorn.arm64_const import (
    UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_SP, UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2,
    UC_ARM64_REG_X19, UC_ARM64_REG_X21, UC_ARM64_REG_X23, UC_ARM64_REG_X27,
    UC_ARM64_REG_X8,
    UC_ARM64_REG_X29,
)

HERE = Path(__file__).resolve().parent
APK = Path("C:/Users/acera/Downloads/king-mc-3.6.8.apk")
APK_HASH = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
VM_HASH = "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
PLT_LOCK, PLT_UNLOCK = 0x14C230, 0x14C240
SYN_LOCK, SYN_UNLOCK = 0x321000, 0x322000
SYN_NEW_STR, SYN_NEW_GLOBAL, SYN_NEW_LOCAL = 0x323000, 0x324000, 0x325000
THREAD_LOCAL_SYN = {"pthread_mutex_lock": SYN_LOCK, "pthread_mutex_unlock": SYN_UNLOCK}


def sha(data: bytes) -> str:
    return sha256(data).hexdigest()


def main() -> None:
    assert sha(APK.read_bytes()) == APK_HASH
    with zipfile.ZipFile(APK) as archive:
        raw = archive.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
    assert len(raw) == 1403544 and sha(raw) == VM_HASH
    elf = ELFFile(BytesIO(raw))
    symbols = list(elf.get_section_by_name(".dynsym").iter_symbols())
    imports = {entry.entry.r_offset: symbols[entry.entry.r_info_sym].name
               for entry in elf.get_section_by_name(".rela.plt").iter_relocations()}
    for offset, name in [(0x156FA0, "pthread_mutex_lock"),
                         (0x156FA8, "pthread_mutex_unlock")]:
        assert imports[offset] == name
    original_loads = []
    for segment in elf.iter_segments():
        if segment.header.p_type != "PT_LOAD":
            continue
        head = segment.header
        original_loads.append({"rva": head.p_vaddr, "offset": head.p_offset, "size": head.p_filesz})
    stack, caller, tls = 0x301000, 0x301130, 0x302000
    regs, flags = caller + 0x30, caller + 0x2C
    env = 0x303000
    vtable = 0x310000
    local_string, global_string = 0x306000, 0x306008
    unexpected_return = 0x304000
    outputs = []

    for mode in ("cold", "warm"):
        uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        uc.mem_map(0, 0x200000, UC_PROT_ALL)
        uc.mem_map(0x300000, 0x100000, UC_PROT_ALL)
        for seg in original_loads:
            uc.mem_write(seg["rva"], raw[seg["offset"]:seg["offset"] + seg["size"]])
        for reloc in elf.get_section_by_name(".rela.dyn").iter_relocations():
            if reloc.entry.r_info_type == 1027:  # AARCH64_RELATIVE
                uc.mem_write(reloc.entry.r_offset, struct.pack("<Q", reloc.entry.r_addend))
        for entry in elf.get_section_by_name(".rela.plt").iter_relocations():
            symbol = symbols[entry.entry.r_info_sym]
            if symbol.name == "getJNIWrapper":
                assert symbol.entry.st_value == 0x12F754
                uc.mem_write(entry.entry.r_offset, struct.pack("<Q", symbol.entry.st_value))
            elif symbol.name in THREAD_LOCAL_SYN:
                uc.mem_write(entry.entry.r_offset,
                             struct.pack("<Q", THREAD_LOCAL_SYN[symbol.name]))
        uc.reg_write(UC_ARM64_REG_SP, stack)
        uc.reg_write(UC_ARM64_REG_X29, stack + 0xD0)
        uc.reg_write(UC_ARM64_REG_X0, env)
        uc.reg_write(UC_ARM64_REG_X1, caller)
        uc.reg_write(UC_ARM64_REG_X2, 0x152EC8)
        uc.reg_write(UC_ARM64_REG_X19, env)
        uc.reg_write(UC_ARM64_REG_X21, 0x152EC8)
        uc.reg_write(UC_ARM64_REG_LR, unexpected_return)
        uc.mem_write(stack + 0x10, struct.pack("<Q", tls))
        uc.mem_write(tls + 0x28, struct.pack("<Q", 0xA7C19E5C552D30FF))
        uc.mem_write(stack + 0xD8, struct.pack("<Q", unexpected_return))
        uc.mem_write(stack + 0xB0, struct.pack("<Q", 0xA7C19E5C552D30FF))
        uc.mem_write(caller, struct.pack("<Q", 0xAD494))
        uc.mem_write(caller + 8, struct.pack("<I", 7))
        uc.mem_write(caller + 0x10, struct.pack("<Q", regs))
        uc.mem_write(caller + 0x18, struct.pack("<Q", flags))
        uc.mem_write(caller + 0x20, struct.pack("<Q", 0))
        uc.mem_write(regs, struct.pack("<Q", 0))
        uc.mem_write(regs + 8, struct.pack("<Q", 0x305000))
        uc.mem_write(flags, bytes([0, 0, 1]))
        uc.mem_write(env, struct.pack("<Q", vtable))
        # Only the three JNI entries needed for this proven resolver are set.
        # All other entries are zero, so unexpected JNI activity cannot be
        # mistaken for a successful Android method result.
        uc.mem_write(vtable + 0x538, struct.pack("<Q", SYN_NEW_STR))
        uc.mem_write(vtable + 0xA8, struct.pack("<Q", SYN_NEW_GLOBAL))
        uc.mem_write(vtable + 0xC8, struct.pack("<Q", SYN_NEW_LOCAL))
        if mode == "warm":
            uc.mem_write(0x17CCA0, struct.pack("<Q", global_string))
        events, trace = [], []
        seen_store = False
        seen_unit_tail = False
        seen_const4_entry = False
        seen_const4_store = False
        seen_const4_tail = False
        decoder = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
        terminal = {"next_unit": False, "unexpected": None}

        def get_original(address: int, size: int) -> bytes:
            hits = [seg for seg in original_loads
                    if seg["rva"] <= address and address + size <= seg["rva"] + seg["size"]]
            assert len(hits) == 1, (hex(address), hits)
            seg = hits[0]
            offset = address - seg["rva"] + seg["offset"]
            return raw[offset:offset + size]

        def model_return(return_value: int) -> None:
            uc.reg_write(UC_ARM64_REG_X0, return_value)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))

        def hook(_uc, address: int, size: int, _opaque) -> None:
            nonlocal seen_store, seen_unit_tail, seen_const4_entry, seen_const4_store, seen_const4_tail
            try:
                if address == unexpected_return:
                    terminal["unexpected"] = "native return before next VM unit"
                    uc.emu_stop()
                    return
                if address in (SYN_LOCK, SYN_UNLOCK):
                    events.append({"model_call": "pthread_mutex_lock" if address == SYN_LOCK
                                      else "pthread_mutex_unlock", "return": 0})
                    model_return(0)
                    return
                if address in (SYN_NEW_STR, SYN_NEW_GLOBAL, SYN_NEW_LOCAL):
                    if address == SYN_NEW_STR:
                        argument = uc.reg_read(UC_ARM64_REG_X1)
                        assert argument != 0, "Invalid null NewStringUTF argument"
                        content = bytes(uc.mem_read(argument, 64)).split(b"\0", 1)[0]
                        content.decode("utf-8", errors="strict")
                        events.append({"jni_function": "NewStringUTF", "jni_vtable_offset": "0x538",
                                       "argument_ascii_hex": content.hex(),
                                       "argument_pointer": hex(argument),
                                       "argument_payload_from_original_metadata": True,
                                       "model_return": hex(local_string)})
                        model_return(local_string)
                    elif address == SYN_NEW_GLOBAL:
                        assert uc.reg_read(UC_ARM64_REG_X1) == local_string
                        events.append({"jni_function": "NewGlobalRef", "jni_vtable_offset": "0xa8",
                                       "argument": hex(local_string), "model_return": hex(global_string)})
                        model_return(global_string)
                    else:
                        assert uc.reg_read(UC_ARM64_REG_X1) == global_string
                        events.append({"jni_function": "NewLocalRef", "jni_vtable_offset": "0xc8",
                                       "argument": hex(global_string), "model_return": hex(local_string)})
                        model_return(local_string)
                    return
                word = uc.reg_read(UC_ARM64_REG_X23) & 0xFFFF
                if address == 0x128BE0:
                    seen_unit_tail = True
                if address == 0x1286D4 and seen_store and seen_unit_tail:
                    assert word == 0x0107, hex(word)
                    seen_const4_entry = True
                    events.append({"kind": "second_unit_entry", "unit": "0x0107",
                                   "native_handler_rva": "0x1286d4"})
                if address == 0x128470 and seen_const4_entry:
                    assert uc.reg_read(UC_ARM64_REG_X21) == 1
                    assert uc.reg_read(UC_ARM64_REG_X8) == 0
                    seen_const4_store = True
                    events.append({"kind": "const4_v1_zero_store", "value_x8": hex(uc.reg_read(UC_ARM64_REG_X8)),
                                   "native_instruction": "str x8, [x28, x21, lsl #3]"})
                if address == 0x128478 and seen_const4_store:
                    seen_const4_tail = True
                    events.append({"kind": "second_unit_tail", "rva": hex(address),
                                   "stream_pointer_before": hex(uc.reg_read(UC_ARM64_REG_X27))})
                if address == 0x12C764 and seen_const4_tail:
                    terminal["next_unit"] = True
                    events.append({"kind": "stop_before_third_handler", "native_rva": "0x12c764",
                                   "encoded_selector_word": hex(word),
                                   "stream_pointer": hex(uc.reg_read(UC_ARM64_REG_X27)),
                                   "native_instruction_not_executed": True})
                    uc.emu_stop()
                    return
                if address == 0x128880:
                    seen_store = True
                    events.append({"kind": "string_reference_store", "rva": hex(address),
                                   "model_return": hex(uc.reg_read(UC_ARM64_REG_X0))})
                instruction_bytes = get_original(address, 4)
                insn = next(decoder.disasm(instruction_bytes, address), None)
                assert insn is not None, (hex(address), instruction_bytes.hex())
                trace.append({"rva": hex(address), "bytes_hex": instruction_bytes.hex(),
                              "assembly": f"{insn.mnemonic} {insn.op_str}"})
                if address == 0x128844:
                    events.append({"kind": "unit_entry", "unit": hex(word),
                                   "string_resolver_rva": "0x127bd8"})
                assert len(trace) < 500
            except (AssertionError, UcError) as exc:
                terminal["unexpected"] = repr(exc)
                uc.emu_stop()

        uc.hook_add(UC_HOOK_CODE, hook)
        error = None
        try:
            uc.emu_start(0x128324, 0x12C324, timeout=3_000_000, count=500)
        except UcError as exc:
            error = f"{type(exc).__name__}: {exc}"
        register0, register1 = struct.unpack("<QQ", uc.mem_read(regs, 16))
        result = {
            "mode": mode,
            "initial_cached_reference": "0" if mode == "cold" else hex(global_string),
            "synthetic_local_string": hex(local_string),
            "synthetic_global_string": hex(global_string),
            "events": events,
            "original_target_instruction_count": len(trace),
            "original_target_instruction_trace": trace,
            "final_registers_0_1": [hex(register0), hex(register1)],
            "flags_0_1": list(uc.mem_read(flags, 2)),
            "next_unit_reached": terminal["next_unit"],
            "unexpected_terminal": terminal["unexpected"],
            "emulation_error": error,
            "cache_final": hex(struct.unpack("<Q", uc.mem_read(0x17CCA0, 8))[0]),
            "returned_string_object_is_synthetic": True,
            "actual_android_jni_or_game_observed": False,
            "second_unit_reached_and_completed": terminal["next_unit"],
            "completed_vm_instruction_count_under_model": 2 if terminal["next_unit"] else 0,
            "second_unit_after_003b_dispatch": "0x0107 -> const/4 v1, #0; stop at third handler 0x12c764 before executing it",
        }
        outputs.append(result)
        print(mode, "trace", len(trace), "next", terminal["next_unit"],
              "events", events, "regs", [hex(register0), hex(register1)],
              "flags", list(uc.mem_read(flags, 2)), "error", error or terminal["unexpected"], flush=True)
    # The report is emitted even when a model fails. It is marked unvalidated
    # until an independent validator accepts all fields and all traced bytes.
    record = {
        "scope": "two explicitly conditioned local Unicorn cases for the original guest stream unit 0x003b",
        "apk_sha256": APK_HASH,
        "original_arm64_library_sha256": VM_HASH,
        "stream_rva": "0xad494", "stream_count": 7, "raw_stream": "3b00000007019a40900302115200",
        "wrapper_prologue_source": "research/guest-unit/emulate_guest_unit.py; source frame, not an observed game frame",
        "synthetic_inputs": ["opaque caller arg, TLS/canaries/frame return sentinel",
                             "synthetic JNIEnv vtable with exactly NewStringUTF, NewGlobalRef and NewLocalRef",
                             "model-only local/global Java string references and cache for each mode",
                             "pthread_mutex_lock/unlock returning zero as synthetic native imports"],
        "cases": outputs,
        "status": "UNVALIDATED",
        "runtime_or_android_observed": False,
        "nmm_original_bodies_recovered": "0/1412",
        "not_proven": ["original full Dalvik/Java method body", "actual runtime cache, jobject or JNIEnv values",
                       "runtime execution order, exception behavior, return to Android", "Miniclip or network behavior"],
    }
    (HERE / "emulated.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print("DUAL_STRING_RESOLVER_EXECUTION_FINISHED")
    if not all(case["next_unit_reached"] and case["final_registers_0_1"] == [hex(local_string), "0x0"]
               and case["flags_0_1"] == [1, 0] for case in outputs):
        raise SystemExit("String-resolver execution did not meet its next-unit assertions; see emulated.json")
    print("STRING_RESOLVER_MODEL_ASSERTIONS_PASS")


if __name__ == "__main__":
    main()
