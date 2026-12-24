#!/usr/bin/env python3
"""Independent byte/header checks for the bounded ordinary-JNI probe."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
APK = Path("C:/Users/acera/Downloads/king-mc-3.6.8.apk")
APK_HASH = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
PARTIAL = ROOT / "research/native-loader/libcrashlytics.decoded.sections.elf"
PARTIAL_HASH = "3eb3a4e154774683e67613e8196c7661ceea8331ed499dbeedb226da36dcdfc8"
METHOD_LOAD_LIBRARY = "Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V"


def u32(data: bytes, offset: int) -> int:
    assert 0 <= offset <= len(data) - 4
    return struct.unpack_from("<I", data, offset)[0]


def u16(data: bytes, offset: int) -> int:
    assert 0 <= offset <= len(data) - 2
    return struct.unpack_from("<H", data, offset)[0]


def uleb(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    for count in range(5):
        byte = data[offset + count]
        value |= (byte & 0x7f) << (7 * count)
        if not byte & 0x80:
            return value, offset + count + 1
    raise AssertionError("DEX ULEB128 exceeds five bytes")


def signed(value: int, bits: int) -> int:
    sign = 1 << (bits - 1)
    return (value ^ sign) - sign


class DexBytes:
    def __init__(self, raw: bytes):
        self.raw = raw
        assert raw.startswith(b"dex\n")
        assert u32(raw, 32) == len(raw)
        assert u32(raw, 36) == 0x70
        assert u32(raw, 40) == 0x12345678
        assert hashlib.sha1(raw[32:]).digest() == raw[12:32]
        import zlib
        assert zlib.adler32(raw[12:]) & 0xffffffff == u32(raw, 8)
        self.string_count, self.string_offset = struct.unpack_from("<II", raw, 0x38)
        self.type_count, self.type_offset = struct.unpack_from("<II", raw, 0x40)
        self.method_count, self.method_offset = struct.unpack_from("<II", raw, 0x58)
        self.class_count, self.class_offset = struct.unpack_from("<II", raw, 0x60)
        assert self.type_count < 1_000_000 and self.method_count < 1_000_000
        self.types = [self.string(u32(raw, self.type_offset + index * 4))
                      for index in range(self.type_count)]

    def string(self, index: int) -> str:
        assert 0 <= index < self.string_count
        offset = u32(self.raw, self.string_offset + index * 4)
        _, start = uleb(self.raw, offset)
        end = start
        while end < len(self.raw) and self.raw[end]:
            end += 1
        assert end < len(self.raw)
        # The load/signature targets are ASCII DEX modified-UTF8. Reject rather
        # than silently mis-decoding an unexpected non-ASCII owner or argument.
        raw = self.raw[start:end]
        return raw.decode("utf-8", errors="strict")

    def method_ref(self, method_index: int) -> tuple[int, str, str]:
        assert 0 <= method_index < self.method_count
        class_index, proto_index, name_index = struct.unpack_from("<HHI", self.raw,
            self.method_offset + method_index * 8)
        owner = self.types[class_index]
        name = self.string(name_index)
        _, proto_offset = struct.unpack_from("<II", self.raw, 0x48)
        shorty_index, return_index, parameters_offset = struct.unpack_from("<III",
            self.raw, proto_offset + proto_index * 12)
        return_type = self.types[return_index]
        parameters = ""
        if parameters_offset:
            size = u32(self.raw, parameters_offset)
            assert size < 65536
            parameters = "".join(self.types[u16(self.raw, parameters_offset + 4 + i * 2)]
                                 for i in range(size))
        return class_index, name, f"({parameters}){return_type}"

    def class_items(self, wanted: set[str]) -> dict[str, list[dict]]:
        found = {}
        for index in range(self.class_count):
            record = struct.unpack_from("<IIIIIIII", self.raw, self.class_offset + index * 32)
            name = self.types[record[0]]
            if name not in wanted:
                continue
            data_offset = record[6]
            if not data_offset:
                found[name] = []
                continue
            counts = []
            for _ in range(4):
                count, data_offset = uleb(self.raw, data_offset)
                counts.append(count)
            for _ in range(sum(counts[:2])):
                _, data_offset = uleb(self.raw, data_offset)
                _, data_offset = uleb(self.raw, data_offset)
            methods = []
            for count in counts[2:]:
                index = 0
                for _ in range(count):
                    delta, data_offset = uleb(self.raw, data_offset)
                    access, data_offset = uleb(self.raw, data_offset)
                    code_off, data_offset = uleb(self.raw, data_offset)
                    assert code_off == 0 or 16 <= code_off <= len(self.raw) - 16
                    index += delta
                    methods.append({"method_id": index, "access": access, "code_off": code_off})
            found[name] = methods
        assert found.keys() == wanted, (wanted, found.keys())
        return found


def verify_dex(data: bytes, records: list[dict]) -> None:
    dex = DexBytes(data)
    owner_name = "Lcom/aimline/pro/client/ProNEngine;"
    transient_owner = "Lcom/nmmedit/protect/NativeUtil;"
    classes = dex.class_items({owner_name, transient_owner})
    assert len(records) == 2
    seen = set()
    for call in records:
        owner = call["class"]
        method_id = call["method_id"]
        assert owner in classes, owner
        method = next(method for method in classes[owner] if method["method_id"] == method_id)
        assert method["code_off"] != 0
        assert not method["access"] & 0x100
        assert dex.method_ref(call["system_method_id"]) == (
            dex.types.index("Ljava/lang/System;"), "loadLibrary", "(Ljava/lang/String;)V")
        assert call["dex_code_unit_offset"] * 2 == call["dex_code_byte_offset"]
        assert call["api_signature"] == METHOD_LOAD_LIBRARY
        code_offset = method["code_off"]
        registers, incoming, outgoing, tries = struct.unpack_from("<HHHH", data, code_offset)
        debug_info, instruction_count = struct.unpack_from("<II", data, code_offset + 8)
        assert 0 < registers < 65536 and instruction_count < 1_000_000
        pos = code_offset + 16 + call["dex_code_unit_offset"] * 2
        assert pos + 6 <= code_offset + 16 + instruction_count * 2
        raw = data[pos:pos + 6]
        assert raw[0] & 0xff in (0x71, 0x72)
        assert u16(raw, 2) == call["system_method_id"]
        assert raw.hex() == call["instruction_bytes"]
        seen.add((owner, method_id, call["dex_code_unit_offset"]))
    assert len(seen) == 2
    assert {call["class"] for call in records} == {owner_name, transient_owner}
    assert [call["method_string_literal_candidates"] for call in records] == [["crashlytics", "crashlytics32"], ["crashlytics-tranpoline"]]


def verify_elf(probe: dict) -> None:
    with PARTIAL.open("rb") as stream:
        elf = ELFFile(stream)
        rodata = elf.get_section_by_name(".rodata")
        text = elf.get_section_by_name(".text")
        assert rodata is not None and text is not None
        literal_hits = probe["partial_reconstruction"]["literals"]["literal_hits"]
        for hit in literal_hits:
            rva = hit["rva"]
            offset = rodata["sh_offset"] + rva - rodata["sh_addr"]
            assert offset == hit["file_offset"]
            raw = rodata.data()[rva - rodata["sh_addr"]:rva - rodata["sh_addr"] + len(hit["literal"])]
            assert raw == hit["literal"].encode("ascii")
        entry = probe["partial_reconstruction"]["jni_onload"]
        assert entry["symbol"] == "JNI_OnLoad"
        dynsym = elf.get_section_by_name(".dynsym")
        found = [sym for sym in dynsym.iter_symbols() if sym.name == "JNI_OnLoad"]
        assert len(found) == 1
        assert found[0]["st_value"] == entry["symbol_rva"]
        assert found[0]["st_size"] == entry["symbol_size"]
        symbol_offset = entry["symbol_rva"] - text["sh_addr"]
        raw = text.data()[symbol_offset:symbol_offset + 4]
        assert raw.hex() == entry["first_instruction"]["raw_bytes"]
        word = u32(raw, 0)
        assert word & 0x7c000000 == 0x14000000
        expected_target = entry["symbol_rva"] + signed(word & 0x03ffffff, 26) * 4
        assert expected_target == entry["branch_target_rva"]
        mapping = entry["branch_target_mapping"]
        assert mapping["load_rva"] <= expected_target < mapping["load_rva"] + mapping["load_memory_size"]
        target_offset = expected_target - text["sh_addr"]
        if entry["branch_target_in_recovered_text"] is False:
            assert mapping["offset_within_load"] + 4 > mapping["load_file_size"]
            assert mapping["file_backed_in_input"] is False
            assert mapping["section_types"] == ["SHT_NOBITS"]
            assert entry["branch_target_bytes"] is None
            assert entry["branch_target_instructions"] == []
            return
        target_bytes = text.data()[expected_target - text["sh_addr"]:expected_target - text["sh_addr"] + 32]
        assert len(target_bytes) == 32
        assert target_bytes.hex() == entry["branch_target_bytes"]
        for instruction in entry["branch_target_instructions"]:
            offset = instruction["rva"] - text["sh_addr"]
            assert text.data()[offset:offset + 4].hex() == instruction["bytes"]


def main() -> None:
    result = subprocess.run([sys.executable, str(HERE / "analyze.py")], cwd=ROOT,
        capture_output=True, text=True, timeout=240, check=False)
    assert result.returncode == 0, (result.stdout, result.stderr)
    probe = json.loads((HERE / "probe-evidence.json").read_text(encoding="utf-8"))
    assert probe["status"] == "bounded_probe_completed"
    assert probe["complete_original_java_or_native_recovery"] is False
    assert probe["accepted_owner_binding"]["runtime_branch_selected"] is None if "runtime_branch_selected" in probe["accepted_owner_binding"] else True
    assert APK.is_file() and hashlib.sha256(APK.read_bytes()).hexdigest() == APK_HASH
    assert hashlib.sha256(PARTIAL.read_bytes()).hexdigest() == PARTIAL_HASH
    with zipfile.ZipFile(APK) as archive:
        for entry in probe["apk"]["dex"]:
            data = archive.read(entry["member"])
            assert len(data) == entry["size"] and hashlib.sha256(data).hexdigest() == entry["sha256"]
            if entry["member"] == "classes.dex":
                verify_dex(data, probe["method_load_sites"])
    verify_elf(probe)
    assert len(probe["method_load_sites"]) == 2
    report = {
        "validation": "passed",
        "load_call_sites": 2,
        "literal_hits": len(probe["partial_reconstruction"]["literals"]["literal_hits"]),
        "direct_ad_rp_add_xrefs": len(probe["partial_reconstruction"]["direct_ad_rp_add_xrefs"]),
        "native_registration_or_body_recovered": False,
        "runtime_or_android_verified": False,
        "new_original_dalvik_bodies": 0,
        "analyzers": {"generator_exit": result.returncode, "validator_exit": 0},
    }
    (HERE / "validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("ORDINARY_JNI_BYTE_AND_ELF_VALIDATION=PASS")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
