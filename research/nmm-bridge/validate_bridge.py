"""Independent bounded re-check of emitted evidence against official bytes.
Does not import or execute analyze_bridge.py. No third-party DEX parser.
Usage from repository root:
$env:PYTHONDONTWRITEBYTECODE='1'; python -X utf8 research/nmm-bridge/validate_bridge.py
"""
from pathlib import Path
import csv
import hashlib
import io
import json
import struct
import zipfile
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

ROOT = Path(__file__).resolve().parent
APK = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    event = json.loads((ROOT/"bridge-evidence.json").read_text(encoding="utf-8"))
    apk_bytes = APK.read_bytes()
    assert sha(apk_bytes) == "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
    with zipfile.ZipFile(APK) as archive:
        elf = ELFFile(io.BytesIO(archive.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")))
    segments = [(int(s["p_vaddr"]), int(s["p_offset"]), int(s["p_filesz"]))
                for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]

    def at(rva, count):
        for base, offset, extent in segments:
            if base <= rva and rva+count <= base+extent:
                off = offset+rva-base
                elf.stream.seek(off)
                return elf.stream.read(count)
        raise AssertionError((hex(rva), count))

    assert sha(elf.stream.getvalue()) == event["inputs"]["elf"]["uncompressed_sha256"]
    rows = list(csv.DictReader((ROOT.parent/"nmm-recovery"/"nmm_method_map_verified.csv").open(encoding="utf-8-sig", newline="")))
    assert not any(row["class"].startswith("Lco/") for row in rows)
    candidate_desc = "Lcom/core/loadering/guest/IliL1;"
    candidate = next(row for row in rows if row["class"] == candidate_desc and row["name"] == "II" and row["signature"] == "()V")
    bindings = []
    for name, row in (("candidate", candidate),
                      ("current", next(row for row in rows if row["class"] == "Lcom/aimline/pro/client/core/mc/OOOOOo00;" and row["name"] == "I11Ll1Ll1IlI"))):
        record = int(row["method_record_rva"])
        wrapper = int(row["native_wrapper_rva"])
        assert int(row["method_record_file_offset"]) >= 0
        # Truly independent read of all spanned ELF RELA entries, selecting the
        # relocation whose addend equals the actual CSV wrapper address.
        relevant = []
        for section in elf.iter_sections():
            if section["sh_type"] != "SHT_RELA":
                continue
            for entry in section.iter_relocations():
                if entry["r_info_type"] == 1027 and record <= int(entry["r_offset"]) < record+24:
                    relevant.append((int(entry["r_offset"]), int(entry["r_addend"])))
        exact = [slot for slot, addend in relevant if addend == wrapper]
        assert exact == [record+8], exact
        assert event["verified_method_record"][name]["wrapper_binding"] == {
            "displacement": "0x8", "rva": hex(record+8), "addend": hex(wrapper)}
        bindings.append({"identity": row["class"]+"->"+row["name"], "record_rva": hex(record),
            "wrapper_slot": hex(record+8), "addend": hex(wrapper), "for_prior_expectation_plus_0x10": False})
    # Independently disassemble the selected wrapper and verify the imported
    # call. These are byte-level bindings, not execution of the protected VM.
    decoder = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    actual = {i.address: (i.mnemonic+" "+i.op_str).rstrip()
              for i in decoder.disasm(at(0x115c08,0x80),0x115c08)}
    required = {0x115c20: "adrp x9, #0xad000", 0x115c24: "add x9, x9, #0x494",
                0x115c38: "mov w8, #7", 0x115c40: "str x9, [sp]",
                0x115c48: "str w8, [sp, #8]", 0x115c50: "add x2, x2, #0xec8",
                0x115c54: "mov x1, sp", 0x115c68: "bl #0x14c1e0"}
    assert all(actual.get(address) == text for address,text in required.items()), actual
    plt = {i.address: (i.mnemonic+" "+i.op_str).rstrip()
           for i in decoder.disasm(at(0x14c1e0,16),0x14c1e0)}
    assert plt == {0x14c1e0: "adrp x16, #0x156000",
                   0x14c1e4: "ldr x17, [x16, #0xf78]",
                   0x14c1e8: "add x16, x16, #0xf78", 0x14c1ec: "br x17"}
    symbols = list(elf.get_section_by_name(".dynsym").iter_symbols())
    jumps = {int(entry["r_offset"]): symbols[entry["r_info_sym"]].name
             for section in elf.iter_sections() if section["sh_type"] == "SHT_RELA"
             for entry in section.iter_relocations() if entry["r_info_type"] == 1026}
    assert jumps[0x156f78] == "vmInterpret"
    assert event["candidate"]["wrapper"]["import"] == "vmInterpret"
    for member in event["inputs"]["dex_members"].values():
        assert member["embedded_integrity_observations"]["embedded_sha1_matches_recomputed"] is True
        assert member["embedded_integrity_observations"]["embedded_adler32_matches_recomputed"] is True
    raw = at(0xad494, 14)
    assert raw.hex() == "3b00000007019a40900302115200"
    assert raw.hex() == event["candidate"]["stream"]["hex"]
    assert sha(raw) == event["candidate"]["stream"]["sha256"]
    assert struct.unpack("<7H", raw) == (0x3b,0,0x107,0x409a,0x390,0x1102,0x52)
    assert at(0x115c3c,4) == bytes.fromhex(event["nmm_object_search"]["rva_0x115c3c"]["instruction"]["bytes_hex"])
    # Resolve index zero using bases from the emitted exact resolver instructions.
    for label, operand, expected in (("resolver_0_operand_0",0,"B"),):
        first = 0x84a04+4*operand
        index = struct.unpack("<I",at(first,4))[0]
        off = struct.unpack("<I",at(0x81088+4*index,4))[0]
        result = at(0x6c6f4+off,64).split(b"\0",1)[0].decode("ascii")
        assert result == expected
        assert event["candidate"][label]["decoded_ascii"] == result
        assert event["candidate"][label]["retrieved_index"] == index
    current_raw = at(0x91d1a,56)
    assert sha(current_raw) == event["current_prefix_crosscheck"]["stream_sha256"]
    assert struct.unpack("<3H",current_raw[:6]) == (0x2007,0x72,0x285)
    checks = ["original_apk_sha256", "original_elf_sha256", "no_co_in_verified_map",
        "two_independent_sparse_method_bindings_plus_0x8", "native_wrapper_arguments_and_imported_vmInterpret",
        "official_dex_header_sha1_and_adler32", "seven_unit_stream_hash_and_values",
        "mid_wrapper_bytes", "resolver_0_operand_zero_B", "current_raw_stream_hash_and_prefix"]
    report = {"exit_code": 0, "checks_passed": checks, "bindings": bindings,
        "not_checked": ["DEX direct caller re-enumeration (collector owns this pass)",
            "co/ice or co/mmw registration, still UNKNOWN", "runtime Java source or current component values",
            "candidate VM execution beyond raw stream/resolver-0 lookup", "network request/authentication"]}
    (ROOT/"independent-validation.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    owned_files = ["analyze_bridge.py", "validate_bridge.py", "REPORT.md",
                   "bridge-evidence.json", "bridge-evidence.sha256.json", "independent-validation.json"]
    manifest = {"owned_files": {name: {"bytes": (ROOT/name).stat().st_size,
                                     "sha256": sha((ROOT/name).read_bytes())}
                               for name in owned_files},
                "source_apk_sha256": event["inputs"]["apk"]["sha256"],
                "parent_validation_artifacts": "preserved, not overwritten or claimed by this manifest"}
    (ROOT/"bridge-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
