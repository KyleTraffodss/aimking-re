"""Isolated execution of the terminal NMM dispatch in Unicorn.

This does NOT run the APK, Android, a linker, JNI, a virtualized app, or a game.
The model enters vmInterpret at its context-loading instruction with pc set
explicitly to the terminal unit of the extracted stream. It models TLS, one
PLT call, return address, register storage and dispatch-table RELA addends.
The result cannot establish that the preceding 27 stream units reach this pc.
"""
from pathlib import Path
from io import BytesIO
import hashlib
import json
import struct
import zipfile

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile
import unicorn
from unicorn import Uc, UcError
from unicorn.arm64_const import (
    UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_SP, UC_ARM64_REG_X0,
    UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X19, UC_ARM64_REG_X21,
    UC_ARM64_REG_X29,
)

ROOT = Path(__file__).resolve().parent
APK = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")
assert APK.read_bytes() and hashlib.sha256(APK.read_bytes()).hexdigest() == "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
proof = json.loads((ROOT / "result.json").read_text(encoding="utf-8"))
assert proof["scope"] == "one exact NMM method stream and one terminal-dispatch semantic"
stream = (ROOT / "target-method-stream.bin").read_bytes()
assert hashlib.sha256(stream).hexdigest() == proof["stream"]["sha256"]
with zipfile.ZipFile(APK) as archive:
    elf_bytes = archive.read(proof["input"]["zip_member"])
assert hashlib.sha256(elf_bytes).hexdigest() == proof["input"]["elf_sha256"]
elf = ELFFile(BytesIO(elf_bytes))
relocatable = bytearray(elf_bytes)
for entry in elf.get_section_by_name(".rela.dyn").iter_relocations():
    if 0x152EF8 <= entry.entry.r_offset < 0x152EF8 + 256 * 8:
        assert entry.entry.r_info_type == 1027
        struct.pack_into("<Q", relocatable, entry.entry.r_offset, entry.entry.r_addend)

SCRATCH = 0x200000
SCRATCH_SIZE = 0x100000
STACK_POINTER = SCRATCH + 0x1000  # interpreter sp after its real 0x130-byte allocation
CALLER_CONTEXT = STACK_POINTER + 0x130
REGISTERS = SCRATCH + 0x10000
REGISTER_FLAGS = SCRATCH + 0x11000
TLS = SCRATCH + 0x12000
RESOLVER_RESULT = SCRATCH + 0x13000
RETURN_SENTINEL = SCRATCH + 0x14000
JNIEnv_MODEL_SENTINEL = SCRATCH + 0x15000
GUARD = 0xA7C19E5C552D30FF
START = 0x128324
MODELED_PLT = 0x14C260
TABLE = 0x152EF8
TERMINAL_RVA = proof["stream"]["end_exclusive_rva"]
assert isinstance(TERMINAL_RVA, str)
terminal_rva = int(TERMINAL_RVA, 16) - 2

md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)


def qword(uc, address):
    return struct.unpack("<Q", uc.mem_read(address, 8))[0]


def run_case(value):
    uc = Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0, (len(relocatable) + 0xFFF) & ~0xFFF, unicorn.UC_PROT_ALL)
    uc.mem_write(0, bytes(relocatable))
    uc.mem_map(SCRATCH, SCRATCH_SIZE, unicorn.UC_PROT_ALL)
    uc.reg_write(UC_ARM64_REG_SP, STACK_POINTER)
    uc.reg_write(UC_ARM64_REG_X29, STACK_POINTER + 0xD0)
    uc.reg_write(UC_ARM64_REG_X0, JNIEnv_MODEL_SENTINEL)
    uc.reg_write(UC_ARM64_REG_X1, CALLER_CONTEXT)
    uc.reg_write(UC_ARM64_REG_X2, 0x152EC8)  # modeled resolver pointer
    uc.reg_write(UC_ARM64_REG_X19, JNIEnv_MODEL_SENTINEL)
    uc.reg_write(UC_ARM64_REG_X21, 0x152EC8)
    # A local reconstruction of the wrapper's exact context stores. Unlike
    # the real wrapper, pc starts at terminal unit 27 so this is a unit test.
    # This model starts after the real prologue; stage its saved TLS on the
    # separate interpreter frame. Caller-owned vmCode-like storage is placed
    # 0x130 bytes above its stack pointer, exactly as the real prologue leaves
    # it, so the saved TLS cannot alias the register-array pointer.
    uc.mem_write(STACK_POINTER + 0x10, struct.pack("<Q", TLS))
    uc.mem_write(TLS + 0x28, struct.pack("<Q", GUARD))
    uc.mem_write(STREAM_POINTER := terminal_rva, elf_bytes[terminal_rva:terminal_rva + 2])
    uc.mem_write(CALLER_CONTEXT, struct.pack("<Q", STREAM_POINTER))
    uc.mem_write(CALLER_CONTEXT + 8, struct.pack("<I", len(stream) // 2))
    uc.mem_write(CALLER_CONTEXT + 0x10, struct.pack("<Q", REGISTERS))
    uc.mem_write(CALLER_CONTEXT + 0x18, struct.pack("<Q", REGISTER_FLAGS))
    uc.mem_write(CALLER_CONTEXT + 0x20, struct.pack("<Q", 0))
    uc.mem_write(STACK_POINTER + 0xD0 + 8, struct.pack("<Q", RETURN_SENTINEL))
    uc.mem_write(STACK_POINTER + 0xD0 - 0x20, struct.pack("<Q", GUARD))
    uc.mem_write(REGISTERS, struct.pack("<5Q", 0, 0, 0x2222222222222222,
                                                value, 0x4444444444444444))
    uc.mem_write(REGISTER_FLAGS, bytes([0, 0, 1, 0, 1]))

    trace = []
    reads = set()
    writes = set()
    calls = []
    return_seen = False

    def on_code(uc, address, size, _):
        nonlocal return_seen
        if address == MODELED_PLT:
            calls.append({"address": hex(address), "return_to": hex(uc.reg_read(UC_ARM64_REG_LR)),
                          "model": "return synthetic resolver state; skip import body"})
            uc.reg_write(UC_ARM64_REG_X0, RESOLVER_RESULT)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))
            return
        if address == RETURN_SENTINEL:
            return_seen = True
            uc.emu_stop()
            return
        instruction = next(md.disasm(bytes(uc.mem_read(address, 4)), address), None)
        assert instruction is not None and instruction.size == 4
        trace.append({"rva": hex(address), "text": f"{instruction.mnemonic} {instruction.op_str}".rstrip()})
        assert len(trace) <= 128

    uc.hook_add(unicorn.UC_HOOK_CODE, on_code)
    uc.hook_add(unicorn.UC_HOOK_MEM_READ,
                lambda uc, access, address, size, value, data: reads.add((address, size)))
    uc.hook_add(unicorn.UC_HOOK_MEM_WRITE,
                lambda uc, access, address, size, value, data: writes.add((address, size)))

    emulator_error = None
    try:
        # The sentinel is an exclusive `until` address: Unicorn can stop
        # there without invoking the code hook. Let the hook observe it instead.
        uc.emu_start(START, 0, timeout=1_000_000, count=128)
    except UcError as error:
        emulator_error = f"{type(error).__name__}: {error}"
    assert emulator_error is None, (emulator_error, trace)
    assert return_seen, (hex(uc.reg_read(UC_ARM64_REG_PC)), trace)
    assert trace[-1]["rva"] == "0x12dc74" and trace[-1]["text"] == "ret"
    actual = uc.reg_read(UC_ARM64_REG_X0)
    assert actual == value, (hex(actual), hex(value))
    selected = [step["rva"] for step in trace]
    assert "0x12836c" in selected and "0x12837c" in selected and "0x12dc34" in selected
    assert not any(0x128380 <= int(step["rva"], 16) < 0x12DC34 for step in trace)
    assert not any(REGISTER_FLAGS <= address < REGISTER_FLAGS + 5 for address, size in reads), sorted(reads)
    assert any(address == REGISTERS + 3 * 8 and size == 4 for address, size in reads)
    assert any(address == REGISTERS + 3 * 8 + 4 and size == 4 for address, size in reads)
    return {
        "input_reg3": hex(value), "return_x0": hex(actual),
        "terminal_pc_rva": hex(terminal_rva),
        "terminal_slot_after_modeled_relocation": hex(qword(uc, TABLE + 0xB3 * 8)),
        "instruction_count": len(trace),
        "modeled_calls": calls,
        "control_flow_trace": trace,
        "memory_reads": [{"address": hex(address), "size": size} for address, size in sorted(reads)],
        "memory_writes": [{"address": hex(address), "size": size} for address, size in sorted(writes)],
        "emulator_error": emulator_error,
    }


result = {
    "emulator": f"{unicorn.__name__} {unicorn.__version__}",
    "execution_scope": "synthetic terminal-unit context starting at vmInterpret RVA 0x128324",
    "execution_scope_is_whole_method": False,
    "pc_initialization": "extracted terminal unit at RVA/file offset 0x91d50, not original stream entry",
    "modeled_components": ["TLS canary storage", "one PLT call at RVA 0x14c260",
                           "256 R_AARCH64_RELATIVE handler-table addends",
                           "stack/register storage", "return sentinel"],
    "android_vm_or_linker_executed": False,
    "game_or_adb_used": False,
    "cases": [run_case(0x1122334455667788), run_case(0xFEDCBA9876543210)],
}
(ROOT / "terminal-emulation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: result[key] for key in
                  ["emulator", "execution_scope", "execution_scope_is_whole_method",
                   "android_vm_or_linker_executed", "game_or_adb_used"]}, indent=2))
for case in result["cases"]:
    print("CASE", case["input_reg3"], "RETURN", case["return_x0"],
          "INSTRUCTIONS", case["instruction_count"], "ERROR", case["emulator_error"])
print("TERMINAL_EMULATION_ASSERTIONS_PASSED", True)
