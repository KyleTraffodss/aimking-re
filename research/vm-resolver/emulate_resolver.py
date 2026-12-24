"""Bounded Unicorn execution of resolver 0x127eec under an explicit zero-cache model.

Two cases demarcate the actual cold-miss route for accepted inputs w1=0x6c5,
w2=1. One stops before FindClass. The other supplies only a synthetic non-null
class sentinel, then stops before the selected JNI +0x388 static-method lookup.
No method ID, resolver return, Android/JNI behavior, or live cache is invented.
"""
from __future__ import annotations

import hashlib
from io import BytesIO
import json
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
    UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_SP,
    UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3,
    UC_ARM64_REG_X8, UC_ARM64_REG_X9, UC_ARM64_REG_X19, UC_ARM64_REG_X20, UC_ARM64_REG_X21,
    UC_ARM64_REG_X22, UC_ARM64_REG_X23, UC_ARM64_REG_X24, UC_ARM64_REG_X25,
    UC_ARM64_REG_X26, UC_ARM64_REG_X27, UC_ARM64_REG_X28,
)

ROOT = Path(__file__).resolve().parent
STATIC_PATH = ROOT / "resolver-static.json"
STATIC = json.loads(STATIC_PATH.read_text(encoding="utf-8"))
APK = Path(STATIC["input"]["apk_path"])
LIBRARY = STATIC["input"]["zip_member"]
APK_SHA256 = STATIC["input"]["apk_sha256"]
ELF_SHA256 = STATIC["input"]["elf_sha256"]
RESOLVER = 0x127EEC
CACHE_ENTRY = 0x17B520
CACHE_FIELD = 0x17B530
FINDCLASS_CALL = 0x127F70
LOOKUP_CALL = 0x128010
IMAGE_SIZE = 0x200000
SCRATCH = 0x300000
SCRATCH_SIZE = 0x100000
STACK_POINTER = SCRATCH + 0x20000
JNIENV = SCRATCH + 0x30000
JNI_VTABLE = SCRATCH + 0x31000
RETURN_SENTINEL = SCRATCH + 0x32000
FINDCLASS_SENTINEL = SCRATCH + 0x33000
GET_METHOD_ID_SENTINEL = SCRATCH + 0x34000
GET_STATIC_METHOD_ID_SENTINEL = SCRATCH + 0x35000
CLASS_SENTINEL = SCRATCH + 0x36000


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hx(value: int) -> str:
    return hex(value)


def qword(uc: Uc, address: int) -> int:
    return struct.unpack("<Q", uc.mem_read(address, 8))[0]


def c_string(uc: Uc, address: int, limit: int = 256) -> bytes:
    result = bytearray()
    for offset in range(limit):
        byte = bytes(uc.mem_read(address + offset, 1))
        if byte == b"\0":
            return bytes(result)
        result.extend(byte)
    raise AssertionError("unterminated target string")


def run_case(mode: str) -> dict:
    modes = {"cold_miss_stop_before_findclass", "cold_miss_synthetic_nonnull_class_stop_before_static_lookup"}
    assert mode in modes
    continued = mode == "cold_miss_synthetic_nonnull_class_stop_before_static_lookup"
    apk_bytes = APK.read_bytes()
    assert sha(apk_bytes) == APK_SHA256
    with zipfile.ZipFile(APK) as archive:
        raw = archive.read(LIBRARY)
    assert len(raw) == STATIC["input"]["elf_length"] and sha(raw) == ELF_SHA256
    elf = ELFFile(BytesIO(raw))
    assert elf.elfclass == 64 and elf.little_endian and elf.header.e_machine == "EM_AARCH64"
    segments = [s for s in elf.iter_segments() if s.header.p_type == "PT_LOAD"]

    def file_offset(rva: int) -> int:
        matches = [s for s in segments
                   if s.header.p_vaddr <= rva < s.header.p_vaddr + s.header.p_filesz]
        assert len(matches) == 1, hx(rva)
        segment = matches[0]
        return rva - segment.header.p_vaddr + segment.header.p_offset

    uc = Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0, IMAGE_SIZE, unicorn.UC_PROT_ALL)
    uc.mem_map(SCRATCH, SCRATCH_SIZE, unicorn.UC_PROT_ALL)
    for segment in segments:
        if segment.header.p_filesz:
            uc.mem_write(segment.header.p_vaddr, segment.data())

    # This zero fill is a deliberate hypothetical, not a live-cache observation.
    # The accepted prefix stopped before this read precisely because the field
    # is file-unbacked BSS. Every resulting event below is conditioned on it.
    uc.mem_write(CACHE_ENTRY, bytes(0x18))
    uc.reg_write(UC_ARM64_REG_SP, STACK_POINTER)
    uc.reg_write(UC_ARM64_REG_X0, JNIENV)
    uc.reg_write(UC_ARM64_REG_X1, 0x6C5)
    uc.reg_write(UC_ARM64_REG_X2, 1)
    uc.reg_write(UC_ARM64_REG_LR, RETURN_SENTINEL)
    uc.mem_write(JNIENV, struct.pack("<Q", JNI_VTABLE))
    uc.mem_write(JNI_VTABLE + 0x30, struct.pack("<Q", FINDCLASS_SENTINEL))
    uc.mem_write(JNI_VTABLE + 0x108, struct.pack("<Q", GET_METHOD_ID_SENTINEL))
    uc.mem_write(JNI_VTABLE + 0x388, struct.pack("<Q", GET_STATIC_METHOD_ID_SENTINEL))

    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    trace = []
    reads = []
    writes = []
    events = [{
        "kind": "synthetic_initialization",
        "runtime_observation": False,
        "cache_entry_rva": hx(CACHE_ENTRY), "cache_bytes_hex": bytes(0x18).hex(),
        "cache_live_runtime_bytes": "UNKNOWN",
        "resolver_entry": {"x0": "synthetic JNIEnv stand-in", "w1": "0x6c5", "w2": "0x1"},
        "jni_vtable": "synthetic pointers at ABI offsets +0x30,+0x108,+0x388",
    }]
    emulator_error = None
    cache_gate_seen = False
    findclass_boundary_seen = False
    findclass_return_simulated = False
    lookup_boundary_seen = False

    def read_overlaps(address: int, size: int) -> bool:
        return any(int(item["address"], 16) < address + size
                   and address < int(item["address"], 16) + item["size"] for item in reads)

    def write_overlaps(address: int, size: int) -> bool:
        return any(int(item["address"], 16) < address + size
                   and address < int(item["address"], 16) + item["size"] for item in writes)

    def target_instruction(address: int) -> dict:
        offset = file_offset(address)
        target_bytes = bytes(uc.mem_read(address, 4))
        assert target_bytes == raw[offset:offset + 4], hx(address)
        instruction = next(md.disasm(target_bytes, address), None)
        assert instruction is not None and instruction.size == 4
        return {"rva": hx(address), "file_offset": hx(offset), "bytes_hex": target_bytes.hex(),
                "text": f"{instruction.mnemonic} {instruction.op_str}".rstrip()}

    def cache_record() -> dict:
        data = bytes(uc.mem_read(CACHE_ENTRY, 0x18))
        return {
            "rva": hx(CACHE_ENTRY), "bytes_hex": data.hex(),
            "class_index_qword_bits": hx(struct.unpack_from("<Q", data, 0)[0]),
            "auxiliary_token_pointer_qword_bits": hx(struct.unpack_from("<Q", data, 8)[0]),
            "method_id_field_qword_bits": hx(struct.unpack_from("<Q", data, 16)[0]),
            "conditioned_on_fresh_zero_model": True,
        }

    def snapshot() -> dict:
        return {
            "pc_rva": hx(uc.reg_read(UC_ARM64_REG_PC)),
            "x0": hx(uc.reg_read(UC_ARM64_REG_X0)), "x1": hx(uc.reg_read(UC_ARM64_REG_X1)),
            "x2": hx(uc.reg_read(UC_ARM64_REG_X2)), "x3": hx(uc.reg_read(UC_ARM64_REG_X3)),
            "x8": hx(uc.reg_read(UC_ARM64_REG_X8)), "x19": hx(uc.reg_read(UC_ARM64_REG_X19)),
            "x20_cache_entry_base": hx(uc.reg_read(UC_ARM64_REG_X20)),
            "x21": hx(uc.reg_read(UC_ARM64_REG_X21)),
            "w22": hx(uc.reg_read(UC_ARM64_REG_X22) & 0xFFFFFFFF),
            "x23": hx(uc.reg_read(UC_ARM64_REG_X23)),
            "x24_after_cache_preindex": hx(uc.reg_read(UC_ARM64_REG_X24)),
            "x25_cache_table_base": hx(uc.reg_read(UC_ARM64_REG_X25)),
            "x26_class_index": hx(uc.reg_read(UC_ARM64_REG_X26)),
            "x27_metadata_entry": hx(uc.reg_read(UC_ARM64_REG_X27)),
            "x28_resolver_index": hx(uc.reg_read(UC_ARM64_REG_X28)),
            "lr": hx(uc.reg_read(UC_ARM64_REG_LR)),
            "cache": cache_record(),
        }

    def on_code(uc: Uc, address: int, size: int, _) -> None:
        nonlocal cache_gate_seen, findclass_boundary_seen, findclass_return_simulated, lookup_boundary_seen
        if address == 0x127F1C:
            cache_gate_seen = True
            assert qword(uc, CACHE_FIELD) == 0
            events.append({
                "kind": "before_cache_read_under_fresh_zero_model", "pc_rva": hx(address),
                "cache_entry_base_x20": hx(uc.reg_read(UC_ARM64_REG_X20)),
                "cache_field_before_preindex_rva": hx(CACHE_FIELD),
                "synthetic_cache_field_value": "0x0", "live_runtime_value": "UNKNOWN",
                "runtime_observation": False,
            })
        if address == FINDCLASS_CALL:
            findclass_boundary_seen = True
            instruction = target_instruction(address)
            owner_pointer = uc.reg_read(UC_ARM64_REG_X1)
            owner = c_string(uc, owner_pointer).decode("ascii")
            assert owner == "java/lang/Integer"
            events.append({
                "kind": "before_findclass_external_boundary",
                "instruction": instruction, "return_to_rva": "0x127f74",
                "x0_jnienv": hx(uc.reg_read(UC_ARM64_REG_X0)),
                "x1_owner_pointer_rva": hx(owner_pointer), "x1_owner_internal_name": owner,
                "x9_vtable_target": hx(uc.reg_read(UC_ARM64_REG_X9)),
                "jni_vtable_offset": "0x30", "abi_identification": "FindClass",
                "runtime_observation": False,
            })
            if not continued:
                uc.emu_stop()
                return
        if address == FINDCLASS_SENTINEL:
            assert continued and findclass_boundary_seen
            findclass_return_simulated = True
            events.append({
                "kind": "synthetic_findclass_nonnull_return",
                "external_sentinel": hx(address), "return_to_rva": hx(uc.reg_read(UC_ARM64_REG_LR)),
                "x0_jnienv_before_return": hx(uc.reg_read(UC_ARM64_REG_X0)),
                "x1_owner_internal_name": c_string(uc, uc.reg_read(UC_ARM64_REG_X1)).decode("ascii"),
                "synthetic_result_x0": hx(CLASS_SENTINEL),
                "real_class_reference": "UNKNOWN", "runtime_observation": False,
            })
            uc.reg_write(UC_ARM64_REG_X0, CLASS_SENTINEL)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
            return
        if address == LOOKUP_CALL:
            lookup_boundary_seen = True
            instruction = target_instruction(address)
            name_pointer = uc.reg_read(UC_ARM64_REG_X2)
            type_pointer = uc.reg_read(UC_ARM64_REG_X3)
            name = c_string(uc, name_pointer).decode("ascii")
            method_type = c_string(uc, type_pointer).decode("ascii")
            assert name == "valueOf" and method_type == "(I)Ljava/lang/Integer;"
            assert uc.reg_read(UC_ARM64_REG_X0) == JNIENV
            assert uc.reg_read(UC_ARM64_REG_X1) == CLASS_SENTINEL
            assert uc.reg_read(UC_ARM64_REG_X8) == GET_STATIC_METHOD_ID_SENTINEL
            events.append({
                "kind": "before_selected_static_method_lookup_external_boundary",
                "instruction": instruction, "jni_vtable_offset": "0x388",
                "abi_identification": "GetStaticMethodID",
                "selected_because_w22_bit_zero": 1,
                "x0_jnienv": hx(JNIENV), "x1_synthetic_class": hx(CLASS_SENTINEL),
                "x2_name_pointer_rva": hx(name_pointer), "x2_method_name": name,
                "x3_type_pointer_rva": hx(type_pointer), "x3_method_type": method_type,
                "x8_vtable_target": hx(uc.reg_read(UC_ARM64_REG_X8)),
                "unselected_alternative": {"jni_vtable_offset": "0x108", "abi_identification": "GetMethodID"},
                "method_id": "UNKNOWN_call_not_executed", "call_executed": False,
                "runtime_observation": False, "cache_at_boundary": cache_record(),
            })
            uc.emu_stop()
            return
        if address in (GET_METHOD_ID_SENTINEL, GET_STATIC_METHOD_ID_SENTINEL, RETURN_SENTINEL):
            raise AssertionError(f"unexpected external or resolver return at {hx(address)}")
        assert address < IMAGE_SIZE, hx(address)
        trace.append(target_instruction(address))
        assert len(trace) <= 128

    uc.hook_add(unicorn.UC_HOOK_CODE, on_code)
    uc.hook_add(unicorn.UC_HOOK_MEM_READ,
                lambda uc, access, address, size, value, data:
                reads.append({"address": hx(address), "size": size}))
    uc.hook_add(unicorn.UC_HOOK_MEM_WRITE,
                lambda uc, access, address, size, value, data:
                writes.append({"address": hx(address), "size": size, "value": hx(value)}))
    try:
        uc.emu_start(RESOLVER, 0, timeout=2_000_000, count=128)
    except UcError as error:
        emulator_error = f"{type(error).__name__}: {error}"
    assert emulator_error is None, (emulator_error, trace[-12:], events)

    executed = [int(step["rva"], 16) for step in trace]
    assert cache_gate_seen and findclass_boundary_seen
    assert read_overlaps(CACHE_FIELD, 8)
    assert 0x12806C not in executed and 0x127FD8 not in executed
    if continued:
        assert lookup_boundary_seen
    else:
        assert not lookup_boundary_seen
    if not continued:
        assert executed == list(range(RESOLVER, FINDCLASS_CALL, 4))
        assert len(trace) == 33 and not findclass_return_simulated
        assert uc.reg_read(UC_ARM64_REG_PC) == FINDCLASS_CALL
        assert bytes(uc.mem_read(CACHE_ENTRY, 0x18)) == bytes(0x18)
        assert not read_overlaps(JNI_VTABLE + 0x108, 8)
        assert not read_overlaps(JNI_VTABLE + 0x388, 8)
    else:
        expected = (list(range(RESOLVER, 0x127F74, 4))
                    + list(range(0x127F74, 0x127FD8, 4))
                    + list(range(0x128004, LOOKUP_CALL, 4)))
        assert executed == expected
        assert len(trace) == 62 and findclass_return_simulated
        assert 0x128000 not in executed and LOOKUP_CALL not in executed
        assert uc.reg_read(UC_ARM64_REG_PC) == LOOKUP_CALL
        assert read_overlaps(JNI_VTABLE + 0x388, 8)
        assert not read_overlaps(JNI_VTABLE + 0x108, 8)
        assert qword(uc, CACHE_ENTRY) == 0x21A
        assert qword(uc, CACHE_ENTRY + 8) == int(STATIC["metadata"]["auxiliary_cache_token"]["pointer_rva"], 16)
        assert qword(uc, CACHE_FIELD) == 0
        assert write_overlaps(CACHE_ENTRY, 2) and write_overlaps(CACHE_ENTRY + 8, 8)
        assert not write_overlaps(CACHE_FIELD, 8)

    return {
        "mode": mode, "runtime_observation": False,
        "model": "fresh resolver cache entry = 24 zero bytes; not a live-runtime claim",
        "instruction_count_before_boundary": len(trace),
        "final_state": snapshot(), "events": events,
        "cache_gate_seen_under_model": cache_gate_seen,
        "findclass_boundary_seen": findclass_boundary_seen,
        "findclass_return_simulated": findclass_return_simulated,
        "selected_lookup_boundary_seen": lookup_boundary_seen,
        "selected_lookup_vtable_offset": "0x388" if continued else None,
        "selected_lookup_call_executed": False,
        "method_id_fabricated": False, "resolver_return_executed": False,
        "common_null_path_0x12acec_executed_or_interpreted": False,
        "control_flow_trace": trace, "memory_reads": reads, "memory_writes": writes,
        "emulator_error": emulator_error,
    }


def main() -> int:
    assert ROOT.name == "vm-resolver"
    cases = [run_case(mode) for mode in (
        "cold_miss_stop_before_findclass",
        "cold_miss_synthetic_nonnull_class_stop_before_static_lookup",
    )]
    result = {
        "schema_version": 1, "scope": STATIC["scope"],
        "input": {
            "apk_path": str(APK), "apk_sha256": APK_SHA256,
            "zip_member": LIBRARY, "elf_sha256": ELF_SHA256,
            "stream_sha256": STATIC["input"]["stream_sha256"],
            "resolver_static_sha256": sha(STATIC_PATH.read_bytes()),
            "accepted_prefix_commit": STATIC["accepted_prefix"]["commit"],
            "accepted_prefix_artifact_sha256": STATIC["accepted_prefix"]["artifact_sha256"],
        },
        "emulator": f"Unicorn {unicorn.__version__}", "python": platform.python_version(),
        "capstone": capstone.__version__, "pyelftools": elftools.__version__,
        "analysis_tool": Path(__file__).name,
        "analysis_tool_sha256": sha(Path(__file__).read_bytes()),
        "entry_rva": hx(RESOLVER),
        "android_linker_executed": False, "android_jni_executed": False,
        "game_or_adb_used": False, "whole_wrapper_or_method_executed": False,
        "synthetic_components": [
            "24 zero bytes at cache entry 0x17b520 solely to select the cold-miss route",
            "JNIEnv/vtable pointers, stack, and scratch external sentinels at load base zero",
            "only the continued case's non-null FindClass result 0x336000",
        ],
        "runtime_unknown": STATIC["runtime_unknown"],
        "explicitly_not_modeled": [
            "live cache bytes or a claim that the real resolver is cold",
            "actual Android FindClass implementation or class reference",
            "selected +0x388 lookup return/method ID, later cleanup, cache method-ID write, and resolver return",
            "unselected +0x108 route, null FindClass route, common block 0x12acec, and all later stream units",
        ],
        "cases": cases,
    }
    (ROOT / "resolver-emulation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for case in cases:
        print(json.dumps({
            "mode": case["mode"], "instructions": case["instruction_count_before_boundary"],
            "findclass_return_simulated": case["findclass_return_simulated"],
            "selected_lookup_vtable_offset": case["selected_lookup_vtable_offset"],
            "final_pc": case["final_state"]["pc_rva"],
            "method_id_fabricated": case["method_id_fabricated"],
            "error": case["emulator_error"],
        }, indent=2))
    print("RESOLVER_EMULATION_ASSERTIONS_PASSED", True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
