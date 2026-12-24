"""Bounded, read-only APK/ELF analysis of one registered NMM wrapper.

Writes only alongside this script. All addresses in output records name their
address space explicitly. No Android process, linker, ADB, or game is used.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import zipfile

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parent
APK = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")
APK_SHA256 = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
LIBRARY = "lib/arm64-v8a/libcrashlytics-tranpoline.so"
LIB_SHA256 = "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
CLASS = "Lcom/aimline/pro/client/core/mc/OOOOOo00;"
NAME = "I11Ll1Ll1IlI"
SIGNATURE = "(ILjava/lang/String;)Ljava/lang/String;"
WRAPPER = 0x10D47C
VM_INTERPRET = 0x1282E8
VM_INTERPRET_SIZE = 0x5C74
TABLE = 0x152EF8
TABLE_COUNT = 256


def hx(value: int) -> str:
    return f"0x{value:x}"


def parse_u2(operand: str) -> int:
    return int(operand.removeprefix("#"), 0)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    assert ROOT.name == "vm-semantics" and ROOT.parent.name == "research"
    apk_sha = sha(APK.read_bytes())
    assert apk_sha == APK_SHA256, (apk_sha, APK_SHA256)
    with zipfile.ZipFile(APK) as zf:
        library_info = zf.getinfo(LIBRARY)
        elf = zf.read(LIBRARY)
    assert sha(elf) == LIB_SHA256
    image = ELFFile(io.BytesIO(elf))
    assert image.elfclass == 64 and image.little_endian
    assert image.header.e_machine == "EM_AARCH64"
    segments = [segment for segment in image.iter_segments()
                if segment.header.p_type == "PT_LOAD"]

    def file_offset(rva: int) -> int:
        matches = [segment for segment in segments
                   if segment.header.p_vaddr <= rva
                   and rva < segment.header.p_vaddr + segment.header.p_filesz]
        assert len(matches) == 1, (hx(rva), len(matches))
        segment = matches[0]
        return rva - segment.header.p_vaddr + segment.header.p_offset

    def bytes_at(rva: int, size: int) -> bytes:
        assert size >= 0 and isinstance(rva, int) and isinstance(size, int)
        offset = file_offset(rva)
        assert 0 <= offset <= len(elf) and offset + size <= len(elf)
        # Mapping is checked once for all endpoints: no non-contiguous reads.
        assert file_offset(rva + size - 1) == offset + size - 1 if size else True
        return elf[offset:offset + size]

    symbols = [s for s in image.get_section_by_name(".dynsym").iter_symbols()
               if s.name == "vmInterpret" and s.entry.st_shndx != "SHN_UNDEF"]
    assert len(symbols) == 1
    assert symbols[0].entry.st_value == VM_INTERPRET
    assert symbols[0].entry.st_size == VM_INTERPRET_SIZE
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)

    def instructions(rva: int, size: int) -> list[dict]:
        result = []
        for insn in md.disasm(bytes_at(rva, size), rva):
            result.append({"rva": hx(insn.address),
                           "file_offset": hx(file_offset(insn.address)),
                           "bytes_hex": insn.bytes.hex(),
                           "text": f"{insn.mnemonic} {insn.op_str}".rstrip()})
        return result

    def exact(rva: int, text: str) -> None:
        insns = instructions(rva, 4)
        assert len(insns) == 1, (hx(rva), insns)
        actual = insns[0]["text"]
        assert actual == text, (hx(rva), actual, text)

    # The caller's decimal wrapper value is independently converted here.
    assert 1102972 == WRAPPER
    map_path = ROOT.parent / "nmm-recovery" / "nmm_method_map_verified.csv"
    rows = []
    with map_path.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if (row["class"] == CLASS and row["name"] == NAME
                    and row["signature"].replace(" ", "") == SIGNATURE):
                rows.append(row)
    assert len(rows) == 1, rows
    row = rows[0]
    assert int(row["native_wrapper_rva"]) == WRAPPER
    assert int(row["dex_code_off"]) == 0
    assert row["dex"] == "classes.dex"
    method_record_rva = int(row["method_record_rva"])
    assert file_offset(method_record_rva) == int(row["method_record_file_offset"])

    # Independently re-read the target DEX declaration through Androguard.
    # The log handler is removed only to keep diagnostic noise out of evidence.
    from loguru import logger
    from androguard.core.dex import DEX
    logger.remove()
    with zipfile.ZipFile(APK) as zf:
        dex = DEX(zf.read("classes.dex"))
    declarations = []
    for class_def in dex.get_classes():
        if class_def.get_name() != CLASS:
            continue
        for method in class_def.get_methods():
            if method.get_name() == NAME:
                assert method.get_descriptor().replace(" ", "") == SIGNATURE
                declarations.append({
                    "method_index": method.method_idx,
                    "access_flags": hx(method.access_flags),
                    "dex_code_offset": method.code_off,
                    "code_item_absent": method.get_code() is None,
                })
    assert len(declarations) == 1 and declarations[0]["access_flags"] == "0x101"
    assert declarations[0]["dex_code_offset"] == 0
    assert declarations[0]["code_item_absent"]

    # Decode static ARM64 construction of the vmCode-like stack context.
    # These expected instructions pin the data-flow; they are not prototypes
    # inferred from a class or method name.
    wrapper_instructions = instructions(WRAPPER, 0x94)
    assert len(wrapper_instructions) == 37
    assert wrapper_instructions[-1]["rva"] == "0x10d50c"
    stream_rva = 0x91000 + 0xD1A
    code_unit_count = 0x1C
    resolver_rva = 0x152000 + 0xEC8
    expected_wrapper = {
        0x10D494: "sxtw x9, w2",
        0x10D49C: "adrp x2, #0x152000",
        0x10D4A4: "adrp x8, #0x91000",
        0x10D4A8: "add x8, x8, #0xd1a",
        0x10D4AC: "stp x1, x9, [sp, #0x40]",
        0x10D4B0: "mov w9, #0x1c",
        0x10D4B4: "add x11, sp, #0x30",
        0x10D4B8: "str wzr, [sp, #0x28]",
        0x10D4BC: "strb w10, [sp, #0x2a]",
        0x10D4C0: "strb w10, [sp, #0x2c]",
        0x10D4C4: "add x10, sp, #0x28",
        0x10D4C8: "add x2, x2, #0xec8",
        0x10D4CC: "mov x1, sp",
        0x10D4D0: "str x3, [sp, #0x50]",
        0x10D4D4: "stp xzr, xzr, [sp, #0x30]",
        0x10D4D8: "str x8, [sp]",
        0x10D4DC: "str w9, [sp, #8]",
        0x10D4E0: "stp x11, x10, [sp, #0x10]",
        0x10D4E4: "str xzr, [sp, #0x20]",
        0x10D4E8: "bl #0x14c1e0",
        0x10D508: "ret",
        0x10D50C: "bl #0x14c1d0",
    }
    for rva, text in expected_wrapper.items():
        exact(rva, text)
    # w10 is initialized to one and x0 is forwarded unchanged to the call.
    exact(0x10D498, "mov w10, #1")
    for insn in wrapper_instructions:
        if insn["rva"] == "0x10d4e8":
            break
        assert not insn["text"].startswith(("mov x0,", "ldr x0,", "add x0,"))

    # Resolve the two PLT entries against entries/st_val in this ELF, not
    # static addresses believed to be function addresses in memory.
    plt_relocations = {r.entry.r_offset: r
                       for r in image.get_section_by_name(".rela.plt").iter_relocations()}
    dynsym = image.get_section_by_name(".dynsym")
    vm_rel = plt_relocations[0x156F78]
    symbol_indices = {s.name: index for index, s in enumerate(dynsym.iter_symbols())}
    assert symbol_indices["vmInterpret"] == vm_rel.entry.r_info_sym
    assert plt_relocations[0x156F70].entry.r_info_sym == symbol_indices["__stack_chk_fail"]
    exact(0x14C1E0, "adrp x16, #0x156000")
    exact(0x14C1E4, "ldr x17, [x16, #0xf78]")
    exact(0x14C1D0, "adrp x16, #0x156000")
    exact(0x14C1D4, "ldr x17, [x16, #0xf70]")

    # Confirm the relocated 256-entry computed-dispatch table and terminal
    # dispatch entry. RELA addends are RVAs, not runtime virtual addresses.
    dyn_relocations = {r.entry.r_offset: r
                       for r in image.get_section_by_name(".rela.dyn").iter_relocations()}
    wrapper_pointer_relocations = [{
        "relocation_rva": hx(offset),
        "relocation_file_offset": hx(file_offset(offset)),
        "target_wrapper_rva": hx(relocation.entry.r_addend),
    } for offset, relocation in dyn_relocations.items()
        if relocation.entry.r_addend == WRAPPER
        and abs(offset - method_record_rva) <= 64]
    assert len(wrapper_pointer_relocations) == 1
    handlers = []
    for index in range(TABLE_COUNT):
        offset = TABLE + index * 8
        rel = dyn_relocations[offset]
        assert rel.entry.r_info_type == 1027  # R_AARCH64_RELATIVE
        addend = rel.entry.r_addend
        assert addend >= VM_INTERPRET and addend < VM_INTERPRET + VM_INTERPRET_SIZE
        handlers.append({"index": index, "relocation_rva": hx(offset),
                         "relocation_file_offset": hx(file_offset(offset)),
                         "target_rva": hx(addend),
                         "target_file_offset": hx(file_offset(addend))})

    stream_size = code_unit_count * 2
    stream = bytes_at(stream_rva, stream_size)
    (ROOT / "target-method-stream.bin").write_bytes(stream)
    code_units = list(struct.unpack(f"<{code_unit_count}H", stream))
    assert code_units[-1] == 0x03B3
    terminal_index = code_units[-1] & 0xFF
    terminal_aa = code_units[-1] >> 8

    # The next separately generated wrapper names the byte immediately after
    # this stream and supplies a new length. This independently corroborates
    # the boundary without treating it as an opcode-table recovery.
    expected_next = {
        0x10D528: "adrp x9, #0x91000",
        0x10D52C: "add x9, x9, #0xd52",
        0x10D540: "mov w8, #0x17",
        0x10D548: "str x9, [sp]",
        0x10D550: "str w8, [sp, #8]",
    }
    for rva, text in expected_next.items():
        exact(rva, text)
    assert stream_rva + stream_size == 0x91D52

    # Prove which target instructions the terminal unit selects. In this
    # ELF the slot's raw bytes are zero; its RELA addend is the meaningful
    # pre-relocation value. The model applies an image base of zero only.
    terminal_slot = TABLE + terminal_index * 8
    terminal_handler = handlers[terminal_index]["target_rva"]
    assert terminal_handler == "0x12836c"
    exact(0x128324, "ldp x28, x20, [x1, #0x10]")
    exact(0x128328, "ldr x27, [x1]")
    exact(0x128348, "adrp x24, #0x152000")
    exact(0x12834C, "add x24, x24, #0xef8")
    exact(0x12835C, "ldrh w23, [x27]")
    exact(0x128360, "and x8, x23, #0xff")
    exact(0x128364, "ldr x8, [x24, x8, lsl #3]")
    exact(0x128368, "br x8")
    expected_terminal = {
        0x12836C: "ubfx x8, x23, #8, #0x18",
        0x128370: "add x8, x28, w8, uxtw #3",
        0x128374: "ldp w9, w8, [x8]",
        0x128378: "stp x8, x9, [sp, #0x18]",
        0x12837C: "b #0x12dc34",
        0x12DC44: "b.ne #0x12dc78",
        0x12DC48: "ldp x8, x9, [sp, #0x18]",
        0x12DC68: "mov w0, w9",
        0x12DC6C: "bfi x0, x8, #0x20, #0x20",
        0x12DC74: "ret",
    }
    for rva, text in expected_terminal.items():
        exact(rva, text)
    assert terminal_aa == 3

    (ROOT / "target-wrapper-aarch64.txt").write_text(
        "\n".join(f"{i['rva']} (file {i['file_offset']}): "
                   f"{i['bytes_hex']}  {i['text']}" for i in wrapper_instructions) + "\n",
        encoding="utf-8")
    semantic_ranges = [(VM_INTERPRET, 0x84), (0x12DC34, 0x44)]
    semantic_text = []
    for rva, size in semantic_ranges:
        for insn in instructions(rva, size):
            semantic_text.append(f"{insn['rva']} (file {insn['file_offset']}): "
                                 f"{insn['bytes_hex']}  {insn['text']}")
    (ROOT / "terminal-handler-aarch64.txt").write_text(
        "\n".join(semantic_text) + "\n", encoding="utf-8")

    result = {
        "scope": "one exact NMM method stream and one terminal-dispatch semantic",
        "input": {
            "apk_path": str(APK), "apk_sha256": apk_sha,
            "zip_member": LIBRARY, "elf_sha256": LIB_SHA256,
            "elf_length": len(elf),
            "zip_member_crc32": hx(library_info.CRC),
            "zip_member_compression": library_info.compress_type,
        },
        "declaration": {
            "class": CLASS, "name": NAME, "signature": SIGNATURE,
            "registration_name": row["registration_method"],
            "registration_note": "independent DEX declaration; existing map cross-check",
            **declarations[0],
        },
        "address_convention": {
            "rva": "link-time virtual address relative to ELF PT_LOAD vaddr",
            "file_offset": "byte offset in uncompressed APK zip member",
            "runtime_virtual_address": "not observed; would be load_base + RVA on this ELF",
            "all_used_rvas_have_identity_mapped_file_offsets": all(
                file_offset(rva) == rva for rva in [WRAPPER, stream_rva, TABLE, VM_INTERPRET,
                                                    terminal_slot, int(terminal_handler, 16)])
        },
        "wrapper_call": {
            "rva": hx(WRAPPER), "file_offset": hx(file_offset(WRAPPER)),
            "record_chain": {
                "map_method_record_rva": row["method_record_rva"],
                "map_method_record_file_offset": row["method_record_file_offset"],
                "relocated_wrapper_reference": wrapper_pointer_relocations[0],
                "registration_domain": row["registration_domain"],
                "registration_method": row["registration_method"],
                "note": "independent DEX declaration plus existing exact-map and ELF-record cross-check",
            },
            "vm_interpret_export_rva": hx(VM_INTERPRET),
            "vm_interpret_export_size": hx(VM_INTERPRET_SIZE),
            "vm_interpret_branch_instruction_rva": "0x10d4e8",
            "vm_interpret_plt_entry_rva": "0x14c1e0",
            "vm_interpret_got_relocation_rva": "0x156f78",
            "resolver_pointer_rva": hx(resolver_rva),
            "resolver_pointer_file_offset": hx(file_offset(resolver_rva)),
            "code_context_layout": {
                "size_used_by_wrapper": 40,
                "insns_pointer": {"stack_offset": "sp+0", "rva": hx(stream_rva),
                                    "file_offset": hx(file_offset(stream_rva))},
                "insns_size": {"stack_offset": "sp+8", "width": 4,
                                 "value": code_unit_count, "unit": "16-bit code units"},
                "regs_pointer": {"stack_offset": "sp+0x10", "value": "sp+0x30"},
                "reg_flags_pointer": {"stack_offset": "sp+0x18", "value": "sp+0x28"},
                "tries_handlers_pointer": {"stack_offset": "sp+0x20", "value": 0},
            },
            "registers_initialized_contiguously": [
                {"index": 0, "bits": "0"},
                {"index": 1, "bits": "0"},
                {"index": 2, "bits": "native argument x1"},
                {"index": 3, "bits": "sign-extend-64(native argument w2)"},
                {"index": 4, "bits": "native argument x3"},
            ],
            "register_flags": [0, 0, 1, 0, 1],
            "encoding_layout_reference": {
                "project": "https://github.com/maoabc/nmmp",
                "commit": "c750a945ade66f85550bb233a832fa000295ef6f",
                "source": "nmmvm/nmmvm/src/main/cpp/vm/include/vm.h:27-60",
                "status": "field-name/ABI cross-reference, not target-source proof",
                "target_proof": "actual ARM64 context stores and interpreter entry loads",
            },
        },
        "stream": {
            "start_rva": hx(stream_rva), "start_file_offset": hx(file_offset(stream_rva)),
            "end_exclusive_rva": hx(stream_rva + stream_size),
            "end_exclusive_file_offset": hx(file_offset(stream_rva + stream_size)),
            "length_bytes": stream_size, "length_code_units": code_unit_count,
            "endianness": "little-endian 16-bit code units",
            "sha256": sha(stream), "bytes_hex": stream.hex(),
            "code_units_hex": [f"0x{value:04x}" for value in code_units],
            "boundary_corroboration": {
                "next_wrapper_rva": "0x10d510", "next_stream_rva": "0x91d52",
                "next_stream_code_units": 0x17,
                "note": "independent wrapper adjacency, not a symbolic stream decoder",
            },
        },
        "terminal_opcode_semantic": {
            "stream_code_unit_index": code_unit_count - 1,
            "encoded_unit": hx(code_units[-1]),
            "dispatch_index": hx(terminal_index),
            "dispatch_table_base_rva": hx(TABLE),
            "slot_rva": hx(terminal_slot), "slot_file_offset": hx(file_offset(terminal_slot)),
            "slot_rela_addend_rva": terminal_handler,
            "handler_rva": terminal_handler,
            "register_index": terminal_aa,
            "normal_return": "x0 = bits[63:0] of regs[3]; no subsequent instruction fetch",
            "epilogue_rva": "0x12dc34",
            "exception_or_canary_failure_path_not_tested": True,
            "standard_dalvik_opcode_name": None,
            "java_behavior_recovered": False,
            "note": "target-specific register/return data-flow only, not an opcode-table mapping",
        },
        "relocation_table": handlers,
        "limits": {
            "all_dex_bodies_recovered": False,
            "all_opcode_names_or_widths_recovered": False,
            "stream_executed_end_to_end": False,
            "android_linker_executed": False,
            "adb_used": False, "game_used": False,
        },
    }
    (ROOT / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in
                      ["scope", "declaration", "stream", "terminal_opcode_semantic", "limits"]},
                     indent=2))
    print("ASSERTIONS_PASSED", True)
    print("WRITTEN", str(ROOT))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"VALIDATION_FAILED {type(error).__name__}: {error}", file=sys.stderr)
        raise
