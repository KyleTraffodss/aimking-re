import binascii
import hashlib
import json
import struct
import zipfile
from collections import Counter
from pathlib import Path
from elftools.elf.elffile import ELFFile

D = Path(__file__).resolve().parent
R = D / 'verified-return-run'
Q = D / 'verified-path-run'
APK = Path(r'C:\Users\acera\Downloads\king-mc-3.6.8.apk')
EXPECTED = {
    'rodata': (0x91b00, 0xb01cc, '507615e42f0823508a3c31a4e23effe07646ddb4d7a5d321ded96164e468ed0f'),
    'text': (0x164000, 0x41bf7c, '72e846c81bc61cbf02f77d93aa9139cdd387a533bf3b9d215a91b723948fa4cb'),
    'mytext': (0x57ff7c, 0x5ec, '77fc38eaaf8dd7bfab4af53d10fd3f0ec2cc730e65273ba795a636ac8b883935'),
    'plt': (0x580570, 0x1100, '1a1aeadf83d38472df54a5a361d618f09508848c650be9eed9e154b8e6f92386'),
}
sha = lambda data: hashlib.sha256(data).hexdigest()
trace = json.loads((R / 'events.json').read_text())
flow = json.loads((Q / 'events.json').read_text())
audit = json.loads((R / 'independent-audit.json').read_text())
pack = json.loads((D / 'decoded-elf-packaging.json').read_text())
elf_audit = json.loads((D / 'decoded-elf-audit.json').read_text())
assert trace['reason'] == flow['reason'] == 'harness_return'
assert trace['pc'] == flow['pc'] == '0x1160000'
assert all(z['kind'] != 'crc_compared' or z.get('checksum_match') is True for z in flow['events'])
assert len([z for z in flow['events'] if z['kind'] == 'crc_compared']) == 117
assert audit['observed_all_match'] and audit['standard_crc32_recomputed_all_match']
assert audit['crc_call_count'] == audit['crc_compare_count'] == 117
assert audit['checksum_mismatch_points'] == audit['invalid_crc_events'] == audit['unhandled_syscall_events'] == []
assert elf_audit['unexpected_old_mapped_byte_differences'] == []
assert elf_audit['all_section_headers_checked'] == 30 and elf_audit['all_program_headers_checked'] == 15
assert not any(z['rva'] == 0x87e054 for z in flow['events'])
select = next(z for z in flow['events'] if z['kind'] == 'constructor_indirect_branch')
assert select['rva'] == 0x87e050 and select['x16'] == '0x70871000'
continuation = next(z for z in flow['events'] if z['kind'] == 'thunk_indirect_branch')
assert continuation['x16'] == '0x7017359c'
assert struct.pack('<I', 0xd65f03c0) == (R / 'text.bin').read_bytes()[0x17359c-0x164000:0x1735a0-0x164000]
assert sha(APK.read_bytes()) == 'e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd'
with zipfile.ZipFile(APK) as apk:
    for basename, expected_hash in (
        ('libcrashlytics.so','120fac9911afb143fbe3f3e6be76892a48d8e502c3b27891a356e28ad054ac82'),
        ('libcrashlytics-tranpoline.so','155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0'),
    ):
        matches = [name for name in apk.namelist() if name == 'lib/arm64-v8a/' + basename]
        assert len(matches) == 1
        assert sha(apk.read(matches[0])) == sha((D / basename).read_bytes()) == expected_hash
sections = []
for name,(rva,size,digest) in EXPECTED.items():
    data = (R / (name + '.bin')).read_bytes()
    assert len(data) == size and sha(data) == digest and any(data)
    assert data == (Q / (name + '.bin')).read_bytes()
    assert elf_audit['captured_sections']['.'+name] == {'rva':hex(rva),'size':size,'sha256':digest}
    sections.append({'name':'.'+name,'rva':hex(rva),'size':size,'size_hex':hex(size),'sha256':digest})
output = D / 'libcrashlytics.decoded.sections.elf'
assert pack['source_sha256'] == elf_audit['source_sha256'] == sha((D / 'libcrashlytics.so').read_bytes())
assert pack['output_path'] == str(output) and pack['output_size'] == output.stat().st_size
assert pack['output_sha256'] == elf_audit['output_sha256']
assert pack['crc_comparisons'] == 117 and pack['all_crc_matched'] and pack['full_dt_init_return_checked']
assert [(s['name'],s['rva'],s['sha256']) for s in pack['sections']] == [(s['name'],s['rva'],s['sha256']) for s in sections]
assert any(z['kind']=='wrapper_return' and z['rva']==0x87e034 for z in flow['events'])
assert sha(output.read_bytes()) == elf_audit['output_sha256'] == '3eb3a4e154774683e67613e8196c7661ceea8331ed499dbeedb226da36dcdfc8'
with (D / 'libcrashlytics-tranpoline.so').open('rb') as stream:
    elf = ELFFile(stream)
    wanted = {'JNI_OnLoad','vmInterpret','cacheInitial'}
    symbols = {s.name: {'rva':hex(s['st_value']),'size':s['st_size'],'size_hex':hex(s['st_size'])} for s in elf.get_section_by_name('.dynsym').iter_symbols() if s.name in wanted}
    assert set(symbols) == wanted
    rel = elf.get_section_by_name('.rela.dyn').iter_relocations()
    rel = [r for r in rel if 0x152ef8 <= r['r_offset'] < 0x152ef8 + 256*8]
    assert len(rel) == 256 and all(r['r_info_type'] == 1027 for r in rel)
    assert [r['r_offset'] for r in rel] == list(range(0x152ef8,0x152ef8+256*8,8))
non_crc_flow = [z for z in flow['events'] if z['kind'] in ('wrapper_entry','call_unpacker','unpacker_entry','reconstruction_body','wrapper_return','constructor_branch_select','constructor_indirect_branch','constructor_entry_thunk','thunk_inner_return','thunk_restore_return','thunk_indirect_branch','harness_return')]
result = {
    'scope': 'Bounded static reconstruction using official ARM64 APK and isolated Unicorn execution of DT_INIT, with modeled Linux syscalls and imported symbols.',
    'official_apk': {'path':str(APK),'sha256':sha(APK.read_bytes()),'no_bytes_uploaded':True},
    'primary_capture': str(R), 'diagnostic_capture':str(Q),
    'primary_execution_exit_code':int((D / 'verified-return-exit.txt').read_text()),
    'diagnostic_execution_exit_code':int((D / 'verified-path-exit.txt').read_text()),
    'primary_elapsed_seconds':trace['elapsed_seconds'], 'diagnostic_elapsed_seconds':flow['elapsed_seconds'],
    'terminal': {'reason':flow['reason'],'pc_rva':flow['pc'],'absolute_pc':'0x71160000','sp':flow['sp'],'lr':'0x71160000'},
    'observed_control_flow':non_crc_flow,
    'nonzero_branch_taken':True,'literal_ret_87e054_executed':False,
    'final_continuation_rva':'0x17359c','final_continuation_opcode':'c0035fd6','final_continuation_instruction':'ret',
    'crc32': {'count':117,'total_input_bytes':audit['total_crc_input_bytes'],'all_inputs_independently_matched':True,'all_observed_values_match_expected_sp_cc':True,'invalid_crc_events':0,'comparison_instruction_rva':'0x87f140','detail_file':str(R / 'independent-audit.json')},
    'event_counts':dict(Counter(z['kind'] for z in flow['events'])),
    'syscall_counts':{str(k):v for k,v in Counter(z['nr'] for z in flow['events'] if z['kind']=='syscall').items()},
    'sections':sections,'total_captured_section_bytes':sum(x['size'] for x in sections),
    'decoded_elf':{'path':str(output),'size':output.stat().st_size,'sha256':sha(output.read_bytes()),'program_headers_checked':15,'section_headers_checked':30,'complete_relocated_process_image':False},
    'package_manifest':str(D / 'decoded-elf-packaging.json'),'structural_audit':str(D / 'decoded-elf-audit.json'),
    'stream':{'path':str(R / 'final-stream.bin'),'size':(R / 'final-stream.bin').stat().st_size,'sha256':sha((R / 'final-stream.bin').read_bytes()),'magic_hex':(R / 'final-stream.bin').read_bytes()[:8].hex(),'magic_ascii':'VMZ3LZM2'},
    'trampoline_symbols':symbols,'trampoline_relative_handler_table':{'offset':'0x152ef8','entries':256,'type':'R_AARCH64_RELATIVE'},
    'old_root_dependency':None,
    'unresolved': ['Full VM stream opcode semantics and exact transform dispatcher semantics beyond the executed reconstruction trace and resulting CRC blocks.', 'Data outside the four exported ranges, including relocation/application state required for a complete running image.', 'Secondary comparison against king_mc_368_installed.apk: absent from both checked temporary roots.', 'Android linker, JNI invocation, live-process behavior, and in-game validation.'],
    'retired_snapshots': ['verified-loader-run','prior-captures','stream-trace','interrupted-360'],
    'repository_or_original_apk_modified':False,
}
# Preserve the corrected report byte-for-byte after independently checking it.
(R / 'RESULT.json').write_text(json.dumps(result,indent=2))
(D / 'flow-evidence.json').write_text(json.dumps({'control_flow':non_crc_flow,'counts':result['event_counts'],'section_outputs_identical_to_primary':True},indent=2))
with output.open('rb') as stream:
    elf = ELFFile(stream)
    for entry in sections:
        section = elf.get_section_by_name(entry['name'])
        assert section['sh_addr'] == int(entry['rva'],16)
        assert section['sh_offset'] == section['sh_addr']
        assert section['sh_type'] == 'SHT_PROGBITS'
        assert sha(section.data()) == entry['sha256']
print(json.dumps({k:v for k,v in result.items() if k not in ('observed_control_flow','crc32')},indent=2))
print('FINAL_RESULT_GATE=PASS')
