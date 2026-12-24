#!/usr/bin/env python3
"""Bound native-loader metadata to the supplied original ARM64 APK.

This is a read-only provenance/control-flow probe. It is not a devirtualizer,
Android runtime, native-body recovery, or proof of server/authentication behavior.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import importlib.metadata
import json
import re
from pathlib import Path
import zipfile

from androguard.core.dex import DEX
from androguard.util import set_log
from loguru import logger
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, CS_GRP_JUMP, CS_GRP_CALL, CS_GRP_RET, CS_GRP_INT
from capstone.arm64 import ARM64_OP_IMM, ARM64_OP_REG
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
APK_SHA256 = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
PRIMARY_SHA256 = "120fac9911afb143fbe3f3e6be76892a48d8e502c3b27891a356e28ad054ac82"
PARTIAL_SHA256 = "3eb3a4e154774683e67613e8196c7661ceea8331ed499dbeedb226da36dcdfc8"
PRIMARY_MEMBER = "lib/arm64-v8a/libcrashlytics.so"
TARGET_DEX = "classes.dex"
TARGET_CLASS = "Lcom/aimline/pro/client/ProNEngine;"
LOAD_API = "Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V"


def method_signature(dex, method_id: int) -> str:
    """Resolve this parser's numeric method reference without repr/string heuristics."""
    if not isinstance(method_id, int) or isinstance(method_id, bool):
        raise TypeError(f"Unresolved DEX method reference: {method_id!r}")
    owner, name, (parameters, result) = dex.CM.get_method(method_id)
    return f"{owner}->{name}{parameters}{result}"


def method_string_literals(dex, instructions: list) -> list[str]:
    values = []
    for instruction in instructions:
        if instruction.get_name() not in ("const-string", "const-string/jumbo"):
            continue
        operands = instruction.get_operands()
        if len(operands) < 2 or not isinstance(operands[1][1], int):
            raise TypeError(f"Invalid const-string operand: {operands!r}")
        values.append(dex.CM.get_string(operands[1][1]))
    return values



def sha(reader) -> str:
    h = hashlib.sha256()
    while block := reader.read(1024 * 1024):
        h.update(block)
    return h.hexdigest()


def file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return sha(stream)


def exact_load_call(dex, method, instruction, preceding: list, code_byte_offset: int) -> dict[str, object]:
    assert code_byte_offset >= 0 and code_byte_offset % 2 == 0
    class_name, name, descriptor = method.get_class_name(), method.get_name(), method.get_descriptor()
    return {
        "class": class_name,
        "method": name,
        "descriptor": descriptor,
        "dex_code_unit_offset": code_byte_offset // 2,
        "dex_code_byte_offset": code_byte_offset,
        "opcode": instruction.get_name(),
        "operands": [[str(part) for part in operand] for operand in instruction.get_operands()],
        # These are nearby literals, not path-sensitive argument resolution.
        "method_string_literal_candidates": method_string_literals(dex, preceding),
        "instruction_bytes": bytes(instruction.get_raw()).hex(),
    }


def inspect_applications(apk: Path) -> tuple[dict, list[dict]]:
    result: dict[str, object] = {
        "scope": "System.loadLibrary call sites in the ordinary-JNI owner classes only",
        "runtime_branch_selected": None,
        "runtime_module_loaded": None,
        "warnings": [
            "String literals in the containing method are candidates, not a path-sensitive argument resolution.",
            "A Java declaration/call is not a recovered native body or proof of runtime execution.",
        ],
    }
    load_calls: list[dict] = []
    with zipfile.ZipFile(apk) as archive:
        members = {item.filename: item for item in archive.infolist()}
        primary = members[PRIMARY_MEMBER]
        assert file_hash_checked(archive, primary, PRIMARY_SHA256)
        result["input"] = {"path": str(apk), "sha256": file_hash(apk),
                          "member": PRIMARY_MEMBER,
                          "member_sha256": file_hash_checked(archive, primary, PRIMARY_SHA256),
                          "member_size": primary.file_size}
        result["arm64_members"] = [n for n in sorted(archive.namelist())
                                  if n.startswith("lib/arm64-v8a/")]
        assert result["input"]["sha256"] == APK_SHA256
        dex_data = {n: archive.read(n) for n in sorted(archive.namelist())
                    if re.fullmatch(r"classes\d*\.dex", n)}
        assert len(dex_data) == 2
        result["dex"] = [{"member": n, "sha256": hashlib.sha256(b).hexdigest(), "size": len(b)}
                        for n, b in dex_data.items()]
        for dex_name, raw in dex_data.items():
            dex = DEX(raw)
            for target_class in (TARGET_CLASS, "Lcom/nmmedit/protect/NativeUtil;"):
                # This selects only proven owner classes, not name-like or callee classes.
                cls = dex.get_class(target_class)
                if cls is None:
                    continue
                for method in cls.get_methods():
                    if method.get_access_flags() & 0x100:
                        continue
                    try:
                        instructions = list(method.get_instructions())
                    except KeyError:
                        continue
                    for index, instruction in enumerate(instructions):
                        if instruction.get_name() not in ("invoke-static", "invoke-static/range"):
                            continue
                        operands = instruction.get_operands()
                        if not operands:
                            continue
                        # The final operand is the resolved method reference in this DEX format.
                        method_id = operands[-1][1]
                        signature = method_signature(dex, method_id)
                        if signature != LOAD_API:
                            continue
                        record = exact_load_call(dex, method, instruction, instructions,
                                                 sum(i.get_length() for i in instructions[:index]))
                        record["api_signature"] = signature
                        record["dex"] = dex_name
                        method_index_getter = getattr(method, "get_method_idx", None)
                        declared_method_id = method_index_getter() if callable(method_index_getter) else getattr(method, "method_idx", None)
                        if not isinstance(declared_method_id, int) or isinstance(declared_method_id, bool):
                            raise TypeError(f"Cannot resolve declared method ID for {method}")
                        record["method_id"] = declared_method_id
                        record["system_method_id"] = method_id
                        load_calls.append(record)
        assert load_calls, "Expected static loadLibrary calls validated by previous dossier"
        result["load_calls"] = load_calls
        ephemeral = archive.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
        result["transient_module"] = {
            "member": "lib/arm64-v8a/libcrashlytics-tranpoline.so",
            "sha256": hashlib.sha256(ephemeral).hexdigest(),
            "size": len(ephemeral),
            "runtime_ordinary_jni_registration": None,
        }
    return result, load_calls


def file_hash_checked(archive: zipfile.ZipFile, entry, expected: str) -> str:
    with archive.open(entry) as stream:
        actual = sha(stream)
    assert actual == expected, (entry.filename, expected, actual)
    return actual


def load_references(elf: ELFFile) -> tuple[dict, list[dict]]:
    rodata = elf.get_section_by_name(".rodata")
    assert rodata is not None
    data = rodata.data()
    targets: dict[str, list[int]] = defaultdict(list)
    for literal in [b"nativeMark", b"jni_nativeMark", b"nativeIO", b"classesInit", b"ProNEngine"]:
        cursor = 0
        while (hit := data.find(literal, cursor)) >= 0:
            address = rodata["sh_addr"] + hit
            targets[literal.decode()].append(address)
            cursor = hit + 1
    sections = [{"name": sec.name, "type": sec["sh_type"], "rva": sec["sh_addr"],
                 "file_offset": sec["sh_offset"], "size": sec["sh_size"]}
                for sec in elf.iter_sections() if sec.name]
    refs: list[dict] = []
    for name, addresses in sorted(targets.items()):
        for address in addresses:
            refs.append({"literal": name, "rva": address,
                         "file_offset": rodata["sh_offset"] + address - rodata["sh_addr"]})
    return {"sections": sections, "literal_hits": refs}, refs


def direct_ad_refs(elf: ELFFile, literals: list[dict]) -> list[dict]:
    """Only record direct ADRP + ADD address materialization in a linear region.

    This deliberately does not infer indirect tables, relocated pointers or Java
    registration from name strings. Targets must match a literal's address exactly.
    """
    wanted = {item["rva"] for item in literals}
    text = elf.get_section_by_name(".text")
    assert text is not None
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    bases: dict[int, dict] = {}
    found: list[dict] = []
    for instruction in md.disasm(text.data(), text["sh_addr"]):
        operands = instruction.operands
        if instruction.mnemonic == "adrp" and len(operands) == 2:
            if operands[0].type == ARM64_OP_REG and operands[1].type == ARM64_OP_IMM:
                bases[instruction.operands[0].reg] = {
                    "page": operands[1].imm, "instruction": instruction}
        elif instruction.mnemonic == "add" and len(operands) == 3:
            if all(op.type == ARM64_OP_REG for op in operands[:2]) and operands[2].type == ARM64_OP_IMM:
                base = bases.get(operands[1].reg)
                if base is not None:
                    target = base["page"] + operands[2].imm
                    if target in wanted and base["instruction"].address < instruction.address:
                        found.append({
                            "literal_rva": target,
                            "adrp_rva": base["instruction"].address,
                            "adrp_bytes": base["instruction"].bytes.hex(),
                            "add_rva": instruction.address,
                            "add_bytes": instruction.bytes.hex(),
                        })
                    # Do not treat a data-flow pairing as a function/registration call.
        written = list(instruction.regs_write)
        # Kill the tracked xN even if this instruction writes its wN alias.
        # ADRP installs a new base; ADD consumes it only after any match is stored.
        if instruction.mnemonic != "adrp":
            for register in written:
                name = instruction.reg_name(register)
                for tracked in list(bases):
                    tracked_name = instruction.reg_name(tracked)
                    if name == tracked_name or (name.startswith("w") and tracked_name == "x" + name[1:]):
                        bases.pop(tracked, None)
        if instruction.mnemonic not in ("adrp", "add"):
            for reg in written:
                bases.pop(reg, None)
        elif operands and operands[0].type == ARM64_OP_REG and instruction.mnemonic == "add":
            bases.pop(operands[0].reg, None)
        if any(instruction.group(group) for group in (CS_GRP_JUMP, CS_GRP_CALL, CS_GRP_RET, CS_GRP_INT)):
            bases.clear()
    return found


def loaded_jni_entry(elf: ELFFile) -> dict:
    dynsym = elf.get_section_by_name(".dynsym")
    assert dynsym is not None
    symbols = [sym for sym in dynsym.iter_symbols() if sym.name == "JNI_OnLoad"]
    assert len(symbols) == 1
    sym = symbols[0]
    address = sym["st_value"]
    text = elf.get_section_by_name(".text")
    assert text is not None
    assert text["sh_addr"] <= address < text["sh_addr"] + text["sh_size"]
    data = text.data()
    offset = address - text["sh_addr"]
    decoder = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    decoder.detail = True
    instruction = next(decoder.disasm(data[offset:offset + 4], address))
    assert instruction.mnemonic == "b" and instruction.address == address
    word = int.from_bytes(data[offset:offset + 4], "little")
    assert word & 0x7c000000 == 0x14000000
    immediate = word & 0x03ffffff
    if immediate & (1 << 25):
        immediate -= 1 << 26
    target = address + immediate * 4
    target_in_text = text["sh_addr"] <= target < text["sh_addr"] + text["sh_size"]
    target_insns = []
    target_bytes = None
    if target_in_text:
        raw = data[target - text["sh_addr"]:target - text["sh_addr"] + 32]
        assert len(raw) == 32
        target_bytes = raw.hex()
        for item in Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN).disasm(raw, target):
            target_insns.append({"rva": item.address, "bytes": item.bytes.hex(),
                                 "assembly": f"{item.mnemonic} {item.op_str}"})
    matches = [segment for segment in elf.iter_segments()
               if segment["p_type"] == "PT_LOAD"
               and segment["p_vaddr"] <= target < segment["p_vaddr"] + segment["p_memsz"]]
    assert len(matches) == 1, (hex(target), len(matches))
    load = matches[0]
    target_delta = target - load["p_vaddr"]
    containing_sections = [section for section in elf.iter_sections()
                           if section["sh_addr"] <= target < section["sh_addr"] + section["sh_size"]]
    return {
        "symbol": sym.name,
        "symbol_rva": address,
        "symbol_size": sym["st_size"],
        "symbol_file_offset": text["sh_offset"] + offset,
        "first_instruction": {"rva": address, "raw_bytes": instruction.bytes.hex(),
                              "assembly": f"{instruction.mnemonic} {instruction.op_str}"},
        "branch_target_rva": target,
        "branch_target_in_recovered_text": target_in_text,
        "branch_target_bytes": target_bytes,
        "branch_target_instructions": target_insns,
        "branch_target_mapping": {
            "load_rva": load["p_vaddr"],
            "load_file_offset": load["p_offset"],
            "load_file_size": load["p_filesz"],
            "load_memory_size": load["p_memsz"],
            "load_flags": load["p_flags"],
            "offset_within_load": target_delta,
            "file_backed_in_input": target_delta + 4 <= load["p_filesz"],
            "section_types": [section["sh_type"] for section in containing_sections],
        },
        "note": "Only a branch in retained partial text is decoded. An unbacked executable PT_LOAD target remains an UNKNOWN runtime target, never disassembled, zero-filled or called.",
    }


def main() -> None:
    set_log("ERROR")
    logger.disable("androguard")
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk", type=Path, default=Path("C:/Users/acera/Downloads/king-mc-3.6.8.apk"))
    args = parser.parse_args()
    apk = args.apk.resolve()
    partial_path = ROOT / "research/native-loader/libcrashlytics.decoded.sections.elf"
    assert file_hash(partial_path) == PARTIAL_SHA256
    provenance, call_sites = inspect_applications(apk)
    with partial_path.open("rb") as stream:
        elf = ELFFile(stream)
        assert elf.elfclass == 64 and elf["e_machine"] == "EM_AARCH64"
        literals, literal_rows = load_references(elf)
        direct_refs = direct_ad_refs(elf, literal_rows)
        entry = loaded_jni_entry(elf)
    result = {
        "status": "bounded_probe_completed",
        "complete_original_java_or_native_recovery": False,
        "apk": provenance,
        "method_load_sites": call_sites,
        "partial_reconstruction": {"path": str(partial_path.relative_to(ROOT)), "sha256": PARTIAL_SHA256,
                                   "literals": literals, "direct_ad_rp_add_xrefs": direct_refs,
                                   "jni_onload": entry},
        "accepted_owner_binding": {
            "owner": TARGET_CLASS,
            "library_member": PRIMARY_MEMBER,
            "basis": "Verified JVM System.loadLibrary call; still requires separate native registration/call binding for each method.",
        },
        "unknowns": [
            "Which source branch chooses crashlytics versus crashlytics32 at runtime.",
            "Actual RegisterNatives registration, addresses and semantics of the ordinary nativeMark methods.",
            "Whether the nativeMark-looking literals participate in those registrations or are unrelated template strings.",
            "Live Android runtime and any Miniclip/server behavior.",
        ],
        "tool_versions": {package: importlib.metadata.version(package)
                          for package in ("androguard", "capstone", "pyelftools")},
    }
    destination = Path(__file__).with_name("probe-evidence.json")
    destination.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"BOUND_ORDINARY_JNI_PROBE_EXIT=0 load_calls={len(call_sites)} literal_hits={len(literal_rows)} direct_xrefs={len(direct_refs)}")
    for call in call_sites:
        print("LOAD_CALL", call["class"], call["method"], hex(call["dex_code_unit_offset"]),
              call["api_signature"], call["method_string_literal_candidates"])
    for row in literal_rows:
        print("LITERAL", row["literal"], hex(row["rva"]), hex(row["file_offset"]))
    for ref in direct_refs:
        print("DIRECT_REF", hex(ref["literal_rva"]), hex(ref["adrp_rva"]), hex(ref["add_rva"]))
    print("JNI_ONLOAD_BRANCH", hex(entry["symbol_rva"]), hex(entry["branch_target_rva"]), "IN_RECOVERED_TEXT", entry["branch_target_in_recovered_text"])
    for insn in entry["branch_target_instructions"]:
        print("TARGET", hex(insn["rva"]), insn["assembly"])


if __name__ == "__main__":
    main()
