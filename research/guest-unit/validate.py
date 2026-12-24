"""Independent original-byte validator for bounded guest prefix only."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import zipfile
from io import BytesIO
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parent
APK = Path(r"C:\Users\acera\Downloads\king-mc-3.6.8.apk")


def main():
    command = [sys.executable, "-X", "utf8", str(ROOT / "emulate_guest_unit.py")]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    completed = subprocess.run(command, cwd=ROOT.parent.parent, env=env,
                               capture_output=True, text=True, timeout=120)
    (ROOT/"validation.log").write_text(completed.stdout+completed.stderr+
                                       f"\nEXIT_CODE={completed.returncode}\n",encoding="utf-8")
    if completed.returncode != 0:
        print(completed.stdout, completed.stderr)
        return 1
    result=json.loads((ROOT/"guest-unit-emulated.json").read_text())
    assert result["original_nmm_bodies_recovered"] == "0/1412"
    assert result["first_unit_completed"] is False
    assert result["later_0107_reached"] is False
    assert result["literal_B_return_or_store_proven"] is False
    assert result["actual_lookup_cache_or_native_handles"] == "UNKNOWN"
    assert result["emulation_error"] is None
    assert result["final_state"]["pc"] == "0x14c230"
    assert [e["kind"] for e in result["events"]] == ["unit0_entry","stop_before_pthread_mutex_lock"]

    with zipfile.ZipFile(APK) as archive:
        raw=archive.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
    assert hashlib.sha256(raw).hexdigest()==result["original_elf_sha256"]
    elf=ELFFile(BytesIO(raw))
    def at(rva, size):
        matches=[s for s in elf.iter_segments() if s.header.p_type=="PT_LOAD"
                 and s.header.p_vaddr<=rva and rva+size<=s.header.p_vaddr+s.header.p_filesz]
        assert len(matches)==1,(hex(rva),size)
        s=matches[0]
        off=rva-s.header.p_vaddr+s.header.p_offset
        return raw[off:off+size]
    for instruction in result["target_instruction_trace"]:
        assert at(int(instruction["rva"],16),4).hex()==instruction["bytes_hex"],instruction
    assert len(result["target_instruction_trace"])==43
    assert result["target_instruction_trace"][-1] == {"rva":"0x1280dc","bytes_hex":"55900094","text":"bl #0x14c230"}

    symbols=list(elf.get_section_by_name(".dynsym").iter_symbols())
    slots={r.entry.r_offset:symbols[r.entry.r_info_sym].name
           for r in elf.get_section_by_name(".rela.plt").iter_relocations()
           if r.entry.r_info_type==1026}
    assert slots[0x156fa0]=="pthread_mutex_lock"
    assert slots[0x156f78]=="vmInterpret"
    redirect=struct.unpack("<I",at(0x84a04,4))[0]
    relstring=struct.unpack("<I",at(0x81088+4*redirect,4))[0]
    assert at(0x6c6f4+relstring,8).split(b"\0",1)[0]==b"B"
    # Static resolver-table proof does not imply the completed unit store.
    assert result["literal_B_return_or_store_proven"] is False
    assert hashlib.sha256((ROOT/"emulate_guest_unit.py").read_bytes()).hexdigest()==result["analysis_tool_sha256"]
    report = {
        "command":"python research/guest-unit/emulate_guest_unit.py",
        "exit_code":completed.returncode,
        "validated_target_instruction_count":len(result["target_instruction_trace"]),
        "first_unit_completed":False,"next_unit_executed":False,
        "native_import_boundary":"pthread_mutex_lock",
        "literal_B_return_or_store_proven":False,
        "actual_android_jni_or_game_behavior_verified":False,
        "original_dalvik_declarations_recovered":"0/1412",
        "all_assertions_passed":True,
    }
    (ROOT/"validation.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
