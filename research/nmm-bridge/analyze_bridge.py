"""Read-only, bounded official-APK NMM bridge. Writes only this directory.

No full-APK decompiler, ADB, process, or DEX writes. Only root DEX classes,
verified-map rows, two wrappers, one 7-unit stream and one resolver are used.
Run from repository root with:
$env:PYTHONDONTWRITEBYTECODE='1'; python -X utf8 research/nmm-bridge/analyze_bridge.py
"""
from pathlib import Path
import csv
import hashlib
import io
import json
import os
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
import re
import struct
import zipfile
import zlib
from loguru import logger
logger.remove()
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parent
APK = Path(os.environ.get("AIMKING_ORIGINAL_APK", r"C:\Users\acera\Downloads\king-mc-3.6.8.apk"))
APK_SHA256 = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
ELF_MEMBER = "lib/arm64-v8a/libcrashlytics-tranpoline.so"
ELF_SHA256 = "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
TARGET_CLASS = "Lcom/core/loadering/guest/IliL1;"
TARGET_METHOD = "II"
TARGET_SIGNATURE = "()V"
CURRENT_CLASS = "Lcom/aimline/pro/client/core/mc/OOOOOo00;"
CURRENT_METHOD = "I11Ll1Ll1IlI"
QUERIES = ("Lco/ice/", "Lco/mmw/", "Lco/rt/o;", "b68dv0epojwdtwt69md")
DEX_SHA256 = {
    "classes.dex": "0117bf5fa49303c2f7ef763ca9a864d0c92934901112fc5627f69dcb29d27636",
    "classes2.dex": "d9f4de509fc6b47ce4595020df66d86110e2ea814f55585a91403f306d87172a",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def hx(value):
    assert isinstance(value, int)
    return hex(value)


def parse_dex(data):
    """Descriptor/method IDs with bounded ULEB128 and ID decoding.

    The member SHA-256 authenticates the pinned APK. These official DEX headers'
    embedded digest/checksum observations are returned, not assumed to validate.
    """
    assert data[:3] == b"dex"
    assert struct.unpack_from("<I", data, 32)[0] == len(data)
    assert struct.unpack_from("<I", data, 40)[0] == 0x12345678
    checks = {"embedded_sha1_matches_recomputed": hashlib.sha1(data[32:]).hexdigest() == data[12:32].hex(),
        "recomputed_sha1": hashlib.sha1(data[32:]).hexdigest(), "embedded_sha1_hex": data[12:32].hex(),
        "embedded_adler32_matches_recomputed": (zlib.adler32(data[12:]) & 0xffffffff) == struct.unpack_from("<I", data, 8)[0],
        "recomputed_adler32": hx(zlib.adler32(data[12:]) & 0xffffffff)}
    string_count, string_off = struct.unpack_from("<II", data, 56)
    type_count, type_off = struct.unpack_from("<II", data, 64)
    method_count, method_off = struct.unpack_from("<II", data, 88)
    strings = []
    for index in range(string_count):
        start = struct.unpack_from("<I", data, string_off + 4*index)[0]
        assert start < len(data)
        position = start
        shift = 0
        length = 0
        while True:
            assert position < len(data)
            byte = data[position]
            position += 1
            length |= (byte & 0x7f) << shift
            if not byte & 0x80:
                break
            shift += 7
            assert shift <= 28
        end = data.index(0, position)
        raw = data[position:end]
        if all(byte < 128 for byte in raw):
            text = raw.decode("ascii")
            assert length == len(text)
            strings.append(text)
        else:
            # Original raw byte queries also check every non-ASCII string.
            strings.append(raw.decode("utf-8", errors="replace"))
    types = [strings[struct.unpack_from("<I", data, type_off+4*i)[0]] for i in range(type_count)]
    methods = []
    for i in range(method_count):
        owner, proto, name_index = struct.unpack_from("<HHI", data, method_off+8*i)
        methods.append({"id": i, "class": types[owner], "name": strings[name_index]})
    return types, methods, checks


def main():
    archive = zipfile.ZipFile(APK)
    apk = APK.read_bytes()
    assert sha(apk) == APK_SHA256
    dex_data = {name: archive.read(name) for name in ("classes.dex", "classes2.dex")}
    for name, data in dex_data.items():
        assert sha(data) == DEX_SHA256[name]
    dex_items = {name: {"sha256": DEX_SHA256[name]} for name in dex_data}
    dex_ids = {}
    for name, data in dex_data.items():
        dex_ids[name] = parse_dex(data)
        types, _, dex_items[name]["embedded_integrity_observations"] = parse_dex(data)
        dex_items[name]["literal_descriptor_matches"] = {q: sorted(set(x for x in types if q in x)) for q in QUERIES}
        dex_items[name]["raw_byte_query_offsets"] = {q: [m.start() for m in re.finditer(re.escape(q.encode()), data)] for q in QUERIES}
        assert not dex_items[name]["literal_descriptor_matches"]["Lco/ice/"]
        assert not dex_items[name]["literal_descriptor_matches"]["Lco/mmw/"]
        assert not dex_items[name]["raw_byte_query_offsets"]["b68dv0epojwdtwt69md"]
    target_method_objects = []
    for name in dex_data:
        from androguard.core.dex import DEX
        dex = DEX(dex_data[name])
        for cls in dex.get_classes():
            for method in cls.get_methods():
                if cls.get_name() == TARGET_CLASS and method.get_name() == TARGET_METHOD:
                    target_method_objects.append({"dex": name, "class": cls, "method": method})
    assert len(target_method_objects) == 1
    target_method = target_method_objects[0]
    assert target_method["method"].get_descriptor() == TARGET_SIGNATURE
    assert int(target_method["method"].get_access_flags()) & 0x100
    assert target_method["method"].get_code_off() == 0

    calls = []
    package_version_helper = None
    # Inspect only the target owner. A complete caller graph outside it is
    # UNKNOWN, not an incorrectly asserted empty caller list.
    for target in target_method_objects:
        for method in target["class"].get_methods():
            if method.get_code_off() == 0:
                continue
            instructions = list(method.get_instructions())
            if method.get_name() == "LIlilLILiii1":
                package_version_helper = {"container": target["dex"],
                    "method": TARGET_CLASS+"->"+method.get_name()+str(method.get_descriptor()),
                    "matching_instructions": [
                        {"ordinal": n, "instruction": i.get_name(), "operands": i.get_output()}
                        for n, i in enumerate(instructions)
                        if i.get_name().startswith("invoke-") or i.get_name().startswith("iget-")
                    ],
                    "runtime_package_name": "UNKNOWN, no live observation",
                    "runtime_version_name": "UNKNOWN, no live observation"}
            for i in instructions:
                if i.get_name().startswith("invoke-") and TARGET_CLASS+"->II()V" in i.get_output():
                    calls.append({"dex": target["dex"], "caller": TARGET_CLASS+"->"+method.get_name()+str(method.get_descriptor()),
                        "code_off": hx(method.get_code_off()), "instruction": i.get_name(), "operands": i.get_output(),
                        "meaning_limit": "target-class-only direct call; runtime parameter values were not observed"})
    assert len(calls) <= 8, calls
    assert package_version_helper is not None
    helper_instructions = package_version_helper["matching_instructions"]
    assert sum("PackageInfo;->versionName" in x["operands"] for x in helper_instructions) == 3, package_version_helper
    assert any("PackageInfo" in x["operands"] for x in helper_instructions if "ooo0oOoo0OO" in x["operands"])
    component_separation = {"observed": package_version_helper,
        "target_class_only_direct_target_II_edges": calls,
        "direct_callers_outside_target_class": "UNKNOWN",
        "authentication": "No concrete authenticated user/component credentials, token or session value established in this target proof",
        "network": "PackageInfo, JSONObject and helper calls alone do not prove a network request; none was observed"}

    elf_bytes = archive.read(ELF_MEMBER)
    assert (sha(elf_bytes), len(elf_bytes)) == (ELF_SHA256, 1403544)
    elf = ELFFile(io.BytesIO(elf_bytes))
    assert elf.get_machine_arch() == "AArch64"
    segments = [(int(s["p_vaddr"]), int(s["p_offset"]), int(s["p_filesz"])) for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
    relative = {}
    imported_calls = {}
    for section in elf.iter_sections():
        if section["sh_type"] != "SHT_RELA":
            continue
        for entry in section.iter_relocations():
            if entry["r_info_type"] == 1027:
                relative[int(entry["r_offset"])] = int(entry["r_addend"])
            elif entry["r_info_type"] == 1026:
                imported_calls[int(entry["r_offset"])] = elf.get_section(section["sh_link"]).get_symbol(entry["r_info_sym"]).name

    def file_offset(rva, size=1):
        for base, offset, count in segments:
            if rva >= base and rva + size <= base + count:
                return offset+rva-base
        raise AssertionError(("unmapped", hex(rva), size))

    def at(rva, count):
        off = file_offset(rva, count)
        return elf_bytes[off:off+count]

    def u32(rva):
        return struct.unpack("<I", at(rva,4))[0]

    cs = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)

    def decode(start, size):
        rows = [dict(rva=hx(i.address), file_offset=hx(file_offset(i.address)),
                    bytes_hex=i.bytes.hex(), text=(i.mnemonic+" "+i.op_str).rstrip()
                   ) for i in cs.disasm(at(start,size),start)]
        assert len(rows) == size // 4 and sum(len(bytes.fromhex(x["bytes_hex"])) for x in rows) == size
        return rows

    def exact(address, text):
        rows = decode(address,4)
        assert rows[0]["text"] == text, (hex(address),text,rows)
        return rows[0]

    map_path = ROOT.parent/"nmm-recovery"/"nmm_method_map_verified.csv"
    rows = list(csv.DictReader(map_path.open(encoding="utf-8-sig", newline="")))
    assert len(rows) == 1412
    summary = json.loads((map_path.parent/"nmm_validation_summary.json").read_text(encoding="utf-8"))
    assert summary["errors"] == []
    assert not [x for x in rows if "Lco/" in x["class"]]
    candidate = next(x for x in rows if x["class"] == TARGET_CLASS and x["name"] == TARGET_METHOD and x["signature"] == TARGET_SIGNATURE)
    current = next(x for x in rows if x["class"] == CURRENT_CLASS and x["name"] == CURRENT_METHOD and x["signature"] == "(ILjava/lang/String;)Ljava/lang/String;")
    assert int(candidate["method_id_index"]) == 31178
    assert int(current["method_id_index"]) == 25077


    def record_binding(row):
        rva = int(row["method_record_rva"])
        offset = file_offset(rva,24)
        assert offset == int(row["method_record_file_offset"])
        slots = [{"displacement": hx(a-rva), "rva": hx(a), "addend": hx(relative[a])}
                 for a in sorted(relative) if rva <= a < rva+24]
        wrapper = [x for x in slots if int(x["addend"],16) == int(row["native_wrapper_rva"])]
        assert len(wrapper) == 1, (row, slots)
        assert int(wrapper[0]["displacement"], 16) == 0x8, wrapper
        return {"rva": hx(rva), "file_offset": hx(offset), "raw_24_bytes": at(rva,24).hex(),
            "relocations": slots, "wrapper_binding": wrapper[0],
            "requested_plus_0x10_expectation": "NOT OBSERVED for either exact CSV method_record row; +0x8 is measured",
            "source_row": row}

    method_proof = {"candidate": record_binding(candidate), "current": record_binding(current),
        "limit": "Individual sparse method-record bindings, not class-table or registration-table layout as a whole"}

    # Native method -> vmInterpret@plt. The wrapper constructs its arguments;
    # its sole bl is an imported vmInterpret, not an invented common-VM address.
    # 0x156f78 is derived from the PLT instructions, not presumed from its order.
    exact(0x14c1e0, "adrp x16, #0x156000")
    exact(0x14c1e4, "ldr x17, [x16, #0xf78]")
    exact(0x14c1e8, "add x16, x16, #0xf78")
    exact(0x14c1ec, "br x17")
    got = 0x156000+0xf78
    assert imported_calls[got] == "vmInterpret"


    def wrapper(row, pattern):
        rva = int(row["native_wrapper_rva"])
        instructions = decode(rva, 0x180)
        # Find first direct imported vmInterpret call from this wrapper only.
        call = next(x for x in instructions if x["text"] == "bl #0x14c1e0")
        expected = {(int(k,16) if isinstance(k,str) else k):v for k,v in pattern.items()}
        for a,t in expected.items():
            exact(a,t)
        start = min(expected)-rva
        assert start >= 0
        return {"rva": hx(rva), "entry_call_rva": call["rva"], "import": "vmInterpret",
            "plt_rva": "0x14c1e0", "got_rva": hx(got), "got_relocation_type": 1026,
            "bounded_disassembly": decode(rva, int(call["rva"],16)-rva+8)}

    candidate_expected = {
        0x115c20: "adrp x9, #0xad000", 0x115c24: "add x9, x9, #0x494",
        0x115c38: "mov w8, #7", 0x115c40: "str x9, [sp]", 0x115c48: "str w8, [sp, #8]",
        0x115c50: "add x2, x2, #0xec8", 0x115c54: "mov x1, sp",
        0x115c68: "bl #0x14c1e0", 0x115c88: "ret",
    }
    candidate_wrapper = wrapper(candidate, candidate_expected)
    candidate_wrapper["call_shape"] = "vmInterpret(x0=JNI function argument, x1=address_of_stack_struct_at_sp, x2=0x152ec8)"
    candidate_wrapper["constructed_argument_evidence"] = {
        "stream_address_computation": "0xad000+0x494; stored at [sp]",
        "stream_rva": "0xad494", "unit_count": 7,
        "struct_passed_in_x1": True, "resolver_table_passed_in_x2": "0x152ec8"}

    current_expected = {
        0x10d4a4: "adrp x8, #0x91000", 0x10d4a8: "add x8, x8, #0xd1a",
        0x10d4b0: "mov w9, #0x1c", 0x10d4ac: "stp x1, x9, [sp, #0x40]",
        0x10d4c8: "add x2, x2, #0xec8", 0x10d4cc: "mov x1, sp",
        0x10d4d8: "str x8, [sp]", 0x10d4dc: "str w9, [sp, #8]",
        0x10d4e8: "bl #0x14c1e0", 0x10d508: "ret",
    }
    current_wrapper = wrapper(current, current_expected)
    # The stream is an initial interpreter argument; unit0 must be verified by
    # the common interpreter after its prologue before dispatch is attributed.
    for a,t in {
        0x128324: "ldp x28, x20, [x1, #0x10]", 0x128328: "ldr x27, [x1]",
        0x12835c: "ldrh w23, [x27]", 0x128360: "and x8, x23, #0xff",
        0x128364: "ldr x8, [x24, x8, lsl #3]", 0x128368: "br x8",
    }.items():
        exact(a,t)

    stream_rva = 0xad494
    stream_raw = at(stream_rva,14)
    stream = {"rva": hex(stream_rva), "file_offset": hx(file_offset(stream_rva,14)),
        "unit_count": 7, "byte_length": 14, "hex": stream_raw.hex(), "sha256": sha(stream_raw),
        "units": [hx(x) for x in struct.unpack("<7H",stream_raw)]}
    assert stream_raw.hex() == "3b00000007019a40900302115200"
    assert relative[0x152ec8] == 0x127bd8
    resolver_boundaries = {
        0x127bd8: "adrp x8, #0x84000", 0x127bdc: "add x8, x8, #0xa04",
        0x127be0: "ldr w8, [x8, w1, uxtw #2]", 0x127be4: "adrp x9, #0x81000",
        0x127be8: "add x9, x9, #0x88", 0x127bec: "ldr w8, [x9, x8, lsl #2]",
        0x127bf0: "adrp x9, #0x6c000", 0x127bf4: "add x9, x9, #0x6f4",
        0x127bf8: "add x0, x9, x8", 0x127bfc: "ret",
    }
    resolver_instructions = [exact(a,t) for a,t in resolver_boundaries.items()]
    def resolver0(index):
        first = 0x84a04+4*index
        returned = u32(first)
        second = 0x81088+4*returned
        offset = u32(second)
        location = 0x6c6f4+offset
        raw = at(location,256).split(b"\0",1)[0]
        assert raw
        return {"resolver_rva": "0x127bd8", "input_operand": hx(index),
            "table1_base_rva": "0x84a04", "table1_rva": hx(first), "table1_file_offset": hx(file_offset(first)),
            "retrieved_index": returned, "table2_base_rva": "0x81088", "table2_rva": hx(second),
            "table2_file_offset": hx(file_offset(second)), "offset": hx(offset),
            "string_rva": hx(location), "string_file_offset": hx(file_offset(location)),
            "nul_terminated_ascii_hex": raw.hex(), "sha256": sha(raw), "decoded_ascii": raw.decode("ascii")}
    lookup0 = resolver0(0)
    lookup_current = resolver0(0x285)
    assert lookup0["decoded_ascii"] == "B", lookup0
    assert lookup_current["decoded_ascii"] == "[Ljava/lang/Object;", lookup_current
    current_raw = at(0x91d1a,56)
    assert struct.unpack("<3H",current_raw[:6]) == (0x2007,0x72,0x285)
    # Explicit candidate unproved boundary. Do not turn the different 0x72 unit
    # in the other stream into the candidate opcode, or infer Java names from B.
    unknown = {"first_handler": "UNKNOWN for the candidate's initial interpreter state; no inferred Java behavior",
        "resolver_operand": "unit1=0x0000; resolver0(B) proven as raw static string only",
        "next_boundary": "first candidate unit0 handler must be verified before consuming operand or advancing PC. Candidate semantics beyond this static resolver input are UNKNOWN; no general return inferred.",
        "co_identity": "UNKNOWN", "java_body": "UNKNOWN, not reconstructed",
        "network_requests": "UNKNOWN for target; neither literal B, package checks nor guest service helpers prove network behavior",
        "authenticated_component_version": "Separate package/version helper evidence recorded under external_dex_callers_and_values.component_version_separation; no runtime value or network authentication inferred."}

    out = {
        "schema": "aim-nmm-bridge-final-v1",
        "scope": {"read_only": True, "adb_used": False, "dex_written": False, "full_apk_decompilation": False,
            "root_dex_containers": ["classes.dex", "classes2.dex"],
            "note": "No helper-jar DEX absence claim. Only root-official DEX was used for literal co searches; encrypted/runtime nested class existence remains unknown."},
        "inputs": {"apk": {"path": str(APK), "bytes": len(apk), "sha256": APK_SHA256},
            "elf": {"member": ELF_MEMBER, "bytes": len(elf_bytes), "uncompressed_sha256": ELF_SHA256,
                "apk_sha256_for_member_provenance": sha(apk), "mapping": "PT_LOAD vaddr + offset, not guessed constant subtraction"},
            "dex_members": dex_items, "verified_map": {"path": "research/nmm-recovery/nmm_method_map_verified.csv", "bytes": map_path.stat().st_size,
                "sha256": sha(map_path.read_bytes()), "record_count": len(rows), "validation_errors": summary["errors"],
                "registered_cases_count": 298}},
        "nmm_object_search": {
            "requested_co_rt_o_b68_identity": "UNPROVEN HISTORICAL NAME ONLY, no literal match among root DEX descriptors/raw bytes or verified NMM map",
            "map_co_prefixed_methods": 0, "co_ice": "UNKNOWN registration; no root literal",
            "co_mmw": "UNKNOWN registration; no root literal",
            "rva_0x115c3c": {"status": "mid-wrapper, not NMM entry or stream", "instruction": exact(0x115c3c, "stp xzr, x1, [x29, #-0x18]")},
        },
        "verified_method_record": method_proof,
        "candidate": {"identity": TARGET_CLASS+"->II()V", "current_prefix_identity": CURRENT_CLASS+"->"+CURRENT_METHOD+"(ILjava/lang/String;)Ljava/lang/String;",
            "dex_method": {"container": target_method["dex"], "access_flags": target_method["method"].get_access_flags(),
                "code_off": target_method["method"].get_code_off()},
            "exact_direct_dex_callers": calls,
            "wrapper": candidate_wrapper, "stream": stream,
            "resolver_0_operand_0": lookup0, "resolver_disassembly": resolver_instructions,
            "unknowns": unknown},
        "current_prefix_crosscheck": {"row": current, "wrapper": current_wrapper,
            "stream_sha256": sha(current_raw), "stream_rva": "0x91d1a", "unit_count": 28,
            "units_hex": [hx(x) for x in struct.unpack("<28H", current_raw)],
            "resolver0_operand_0x285": lookup_current,
            "note": "Same resolver, operands differ. Candidate lookup pointer 0x810c0 is not that table's base 0x81088; current pointer 0x81f78 is not its base either"},
        "external_dex_callers_and_values": {"direct": calls, "runtime_values": "UNKNOWN, no emulator pretending value recovery",
            "co_dependencies": "UNKNOWN; no second stream metadata operand was resolved",
            "package_version_authentication": "Direct PackageInfo versionName reads kept separate from VM and network; no authentication inferred",
            "component_version_separation": component_separation,
            "no_miniclip_network_claim": True},
        "selection": "Only verified bounded guest_loader candidate is IliL1->II()V at wrapper 0x115c08 / stream 0xad494. It is not identified as co/ice or network. No further stream is promoted.",
        "smallest_boundary": "Prove unit0=0x003b at 0xad494 for candidate with initial VM state, then its operand0=0 effect/PC, before naming any later source descriptor (B alone cannot identify Java).",
    }
    output = ROOT/"bridge-evidence.json"
    output.write_text(json.dumps(out,ensure_ascii=True,indent=2)+"\n",encoding="utf-8")
    (ROOT/"bridge-evidence.sha256.json").write_text(json.dumps({"bridge-evidence.json":sha(output.read_bytes())},indent=2)+"\n",encoding="utf-8")
    print(json.dumps({
        "exit_context":"all bounded assertions passed", "output": str(output.relative_to(ROOT.parent.parent)),
        "bridge_sha256": sha(output.read_bytes()), "candidate": {"wrapper":"0x115c08","record_wrapper_displacement":"+0x8",
            "stream":"0xad494", "raw": stream["hex"], "operand0":lookup0, "direct_callers_in_root_dex":calls},
        "current_prefix":{"wrapper":current["native_wrapper_rva"],"operand":"0x285","decoded":lookup_current["decoded_ascii"]},
        "co_identity":"UNKNOWN", "network":"UNKNOWN", "next":out["smallest_boundary"]},indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
