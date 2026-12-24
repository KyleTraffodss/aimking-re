#!/usr/bin/env python3
"""Independent validation of the separate nested prefix and opt-in local-ref model."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import struct
import subprocess
import sys
import zipfile
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
subprocess.run([sys.executable, str(HERE / "verify_nested.py")], check=True)
subprocess.run([sys.executable, str(HERE / "probe_nested.py"), "--model-local-refs"], check=True)
report = json.loads((HERE / "nested-localrefs.json").read_text(encoding="utf-8"))
with zipfile.ZipFile("C:/Users/acera/Downloads/king-mc-3.6.8.apk") as archive:
    raw = archive.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
assert sha256(raw).hexdigest() == report["original_vm_library_sha256"] == "155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0"
elf = ELFFile(BytesIO(raw))
loads = [segment for segment in elf.iter_segments() if segment.header.p_type == "PT_LOAD"]
def at(rva, size):
    for segment in loads:
        if segment.header.p_vaddr <= rva and rva + size <= segment.header.p_vaddr + segment.header.p_filesz:
            offset = rva - segment.header.p_vaddr + segment.header.p_offset
            return raw[offset:offset+size]
    raise AssertionError((hex(rva),size))

def assembly(rva):
    return next(Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN).disasm(at(rva,4),rva)).mnemonic

trace = report["original_target_trace"]
assert len(trace) == 198
for i, instruction in enumerate(trace):
    address = int(instruction["rva"],16)
    assert at(address,4).hex() == instruction["bytes_hex"], (i,address)
# Actual original symbols (not a bypass to a fabricated vmInterpret).
sym = elf.get_section_by_name('.dynsym')
vm = [s for s in sym.iter_symbols() if s.name == 'vmInterpret' and s.entry.st_value == 0x1282E8 and s.entry.st_size == 0x5C74 and s.entry.st_shndx != 'SHN_UNDEF']
assert len(vm)==1
assert trace[0]['rva'] == '0x1282e8'
assert len([i for i in trace if i['rva'] == '0x12f754']) == 1
expected = [
    ("0x306100", "0x609d"), ("0x306200", "0x719d"),
    ("0x306300", "0x829d"), ("0x306400", "0x939d")]
events = report['model_only_events']
assert len(events) == 4
for i,(value,operand) in enumerate(expected):
    event = events[i]
    assert event['kind']=='model_only_NewLocalRef'
    assert event['incoming_opaque_jni_value']==event['returned_opaque_alias']==value
    assert event['next_operand']==operand
    assert event['actual_android_jni_executed'] is False
    assert event['input_object_class_or_lifecycle']=='UNKNOWN'
state = report['final_state']
assert state['register_values'][:6] == ['0x306100','0x306200','0x306300','0x306400','0x0','0x0']
assert state['register_values'][6:] == [x[0] for x in expected]
assert state['reference_flags'][:6] == [1,1,1,1,0,0]
assert state['reference_flags'][6:] == [1,1,1,1]
end = report['terminal_before_unexecuted_callback_or_return']
assert len(end)==1
end=end[0]
assert end['boundary']=='before_unexecuted_FindClass'
assert end['called'] is False and end['JNI_table_offset']=='0x30'
assert end['source_rva']=='0x127f70'
pointer = int(end['name_pointer'],16)
expected_name = b'com/core/loadering/guest/IliL1\0'
assert at(pointer,len(expected_name)) == expected_name
assert end['class_lookup_name_from_native_argument'] == expected_name[:-1].decode()
assert at(0x127F64,4) == bytes.fromhex('5701088b')
assert at(0x127F68,4) == bytes.fromhex('e10317aa')
assert at(0x127F6C,4) == bytes.fromhex('f30300aa')
assert at(0x127F70,4) == bytes.fromhex('20013fd6')
assert not report['android_object_lifecycles_verified']
assert not report['complete_method_or_native_java_body_recovered']
assert report['original_Dalvik_bodies_recovered']=='0/1412'
result={'status':'PASS',
        'original_default_prefix_instruction_records':74,
        'independent_additional_prefix_instruction_records':len(trace),
        'model_only_new_local_ref_events':4,
        'four_model_opaque_aliases':expected,
        'pending_FindClass_owner':end['class_lookup_name_from_native_argument'],
        'FindClass_executed':False,
        'Android_JNIEnv_calls_executed':False,
        'real_device_JNI_object_or_class_lifecycle_observed':False,
        'full_Java_Dalvik_bodies_recovered':'0/1412',
        'all_trace_bytes_checked_against_original_elf':198}
(HERE/'nested-model-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('NESTED_MODEL_VALIDATED: 198 original instructions; 4 model-only alias returns')
print('PENDING FindClass(com/core/loadering/guest/IliL1), NOT EXECUTED')
print('NO JNI/ANDROID success or full Java/native body proven')
