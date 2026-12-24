#!/usr/bin/env python3
"""Independent resolver metadata and DEX/native-declaration verification."""
import csv
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
sys.path.insert(0, str(BASE / 'research' / 'ordinary-jni'))
from validate import DexBytes
APK = Path('C:/Users/acera/Downloads/king-mc-3.6.8.apk')
NAME='ooo0oOoo0OO'
SIGNATURE='(Ljava/lang/String;Ljava/lang/String;Ljava/util/List;Ljava/lang/String;Lorg/json/JSONObject;)V'
CLASS='Lcom/core/loadering/guest/IliL1;'
OWNER='com/core/loadering/guest/IliL1'
subprocess.run([sys.executable,'-X','utf8',str(HERE/'verify_nested_model.py')],check=True)
subprocess.run([sys.executable,'-X','utf8',str(HERE/'probe_nested.py'),'--model-class-lookup'],check=True)
data=json.loads((HERE/'nested-lookup.json').read_text(encoding='utf-8'))
with zipfile.ZipFile(APK) as z:
    # The complete APK SHA-256 and DexBytes' DEX SHA-1/adler/size checks pin this member.
    raw=z.read("lib/arm64-v8a/libcrashlytics-tranpoline.so")
    dex=DexBytes(z.read('classes.dex'))
assert sha256(raw).hexdigest()==data['original_vm_library_sha256']
assert sha256(APK.read_bytes()).hexdigest()==data['original_apk_sha256']
elf=ELFFile(BytesIO(raw))
loads=[segment for segment in elf.iter_segments() if segment.header.p_type=='PT_LOAD']
def at(rva,size):
    for segment in loads:
        if segment.header.p_vaddr<=rva and rva+size<=segment.header.p_vaddr+segment.header.p_filesz:
            offset=segment.header.p_offset+rva-segment.header.p_vaddr
            return raw[offset:offset+size]
    raise AssertionError((hex(rva),size))

def asm(rva):
    ins=next(Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN).disasm(at(rva,4),rva))
    return f'{ins.mnemonic} {ins.op_str}'.strip()

assert len(data['original_target_trace'])==data['original_instruction_records']==226
for index,instruction in enumerate(data['original_target_trace']):
    address=int(instruction['rva'],16)
    assert at(address,4).hex()==instruction['bytes_hex'],(index,address)
    assert asm(address)==instruction['assembly'],(index,address)
assert asm(int(data['vmInterpret_entry'],16))==data['original_target_trace'][0]['assembly']
model_events=data['model_only_events']
assert len(model_events)==5
locals_events,classes_events=model_events[:4],model_events[4:]
for i,value in enumerate((0x306100,0x306200,0x306300,0x306400)):
    event=locals_events[i]
    assert event['kind']=='model_only_NewLocalRef'
    assert int(event['incoming_opaque_jni_value'],16)==int(event['returned_opaque_alias'],16)==value
    assert event['actual_android_jni_executed'] is False
assert len(classes_events)==1
class_event=classes_events[0]
assert class_event['kind']=='model_only_FindClass'
assert class_event['actual_original_metadata_owner']==OWNER
assert int(class_event['returned_opaque_class_sentinel'],16)==0x365000
assert class_event['actual_android_jni_executed'] is False
end=data['terminal_before_unexecuted_callback_or_return']
assert len(end)==1
end=end[0]
assert end['boundary']=='before_unexecuted_method_lookup'
assert end['source_rva']=='0x128010'
assert end['lookup']=='GetMethodID' and end['jni_table_offset']=='0x108'
assert end['called'] is False and end['actual_method_id_returned'] is False
assert end['method_name_from_native_argument']==NAME
assert end['signature_from_native_argument']==SIGNATURE
assert int(end['owner_class_sentinel'],16)==0x365000
# Prove which callback-selection path was truly executed under this model.
addresses=[entry['rva'] for entry in data['original_target_trace']]
assert '0x127fcc' in addresses and '0x128000' in addresses
assert '0x127fd0' not in addresses
assert asm(0x127FCC)=='tbz w22, #0, #0x128000'
assert asm(0x128000)=='ldr x8, [x8, #0x108]'
assert asm(0x12800C)=='mov x2, x23'
assert asm(0x128008)=='mov x1, x21'
assert asm(0x128010)=='blr x8'
assert '0x128014' not in addresses
assert data['final_state']['register_values'][:6]==['0x306100','0x306200','0x306300','0x306400','0x0','0x0']
assert data['final_state']['reference_flags'][:6]==[1,1,1,1,0,0]
# Independently prove that the name and signature correspond to a real protected
# declaration, rather than a generic public-VM example.
methods=dex.class_items({CLASS})[CLASS]
matching=[]
for method in methods:
    owner,name,sig=dex.method_ref(method['method_id'])
    if name==NAME and sig==SIGNATURE:
        assert dex.types[owner]==CLASS
        assert method['method_id']==31207
        assert method['access']==0x102
        assert method['code_off']==0
        matching.append(method)
assert len(matching)==1
nmm_path=BASE/'research/nmm-recovery/nmm_method_map_verified.csv'
with nmm_path.open(encoding='utf-8-sig') as stream:
    rows=[row for row in csv.DictReader(stream)
          if row['dex']=='classes.dex' and row['class']==CLASS and row['name']==NAME and row['signature']==SIGNATURE]
assert len(rows)==1
row=rows[0]
assert int(row['method_id_index'])==31207 and int(row['access_flags'])==0x102
record=int(row['method_record_rva'])
wrapper=int(row['native_wrapper_rva'])
relocations=[]
for relocation in elf.get_section_by_name('.rela.dyn').iter_relocations():
    if relocation.entry.r_offset==record+8:
        assert relocation.entry.r_info_type==1027
        assert relocation.entry.r_addend==wrapper
        relocations.append(relocation)
assert len(relocations)==1
at(wrapper,32)
assert int(row['dex_code_off'])==0
assert not data['complete_method_or_native_java_body_recovered']
assert data['original_Dalvik_bodies_recovered']=='0/1412'
result={'status':'PASS','original_instruction_byte_checks':226,
        'baseline_validators':'PASS (74 zero-callback and 198 local-ref cases; these were re-run)',
        'opaque_NewLocalRef_returns_used':4,'opaque_FindClass_return_used':1,
        'real_Android_FindClass_or_GetMethodID_executed':False,
        'lookup':end,
        'protected_declaration':{'dex':'classes.dex','class':CLASS,'name':NAME,'signature':SIGNATURE,
            'method_id':31207,'access_flags':'0x102','code_off':0,
            'native_record_rva':hex(record),'native_wrapper_rva':hex(wrapper),
            'original_full_Java_Dalvik_body_recovered':False},
        'SDK_or_network_semantics':'UNKNOWN',
        'classloader_and_object_lifetimes':'UNKNOWN_not_modeled',
        'no_MethodID_or_java_invocation_fabricated':True,
        'original_full_bodies':'0/1412'}
(HERE/'nested-lookup-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('NESTED_LOOKUP_BYTES_AND_DEX_RELOCATION_PASS')
print('PENDING GetMethodID:',NAME,SIGNATURE,'wrapper',hex(wrapper))
print('No actual GetMethodID / Java method call; no Android class/object observation')
