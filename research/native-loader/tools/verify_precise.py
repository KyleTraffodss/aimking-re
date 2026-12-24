import binascii, hashlib, json
from pathlib import Path
D = Path(__file__).resolve().parent
P = D / 'verified-return-run'
t = json.loads((P/'events.json').read_text())
pairs = []
contexts = {}
nonzero = {}
for c in [e for e in t['events'] if e['kind'] == 'crc_call']:
    info = c['crc_input']
    if 'crc_data_file' in c:
        data = (P / c['crc_data_file']).read_bytes()
        assert hashlib.sha256(data).hexdigest() == c['crc_data_sha256']
    else:
        data = bytes.fromhex(c['crc_data'])
    assert len(data) == info['length'] and len(data) > 0
    actual = binascii.crc32(data) & 0xffffffff
    contexts[info['context_rva']] = contexts.get(info['context_rva'], 0) + 1
    nonzero[info['buffer_rva']] = nonzero.get(info['buffer_rva'], 0) + 1
    pairs.append({'sequence':len(pairs),'buffer_rva':info['buffer_rva'],'context_rva':info['context_rva'],'length':len(data),'sha256':hashlib.sha256(data).hexdigest(),'computed_crc32':'0x%08x' % actual,'data_file':c.get('crc_data_file')})
checks = [e for e in t['events'] if e['kind']=='crc_compared']
assert t['reason'] == 'harness_return' and t['pc'] == '0x1160000'
assert any(e['kind']=='harness_return' and e['rva']=='0x1160000' and e['sp']=='0x71300000' for e in t['events'])
assert any(e['kind']=='wrapper_return' and e['rva']==0x87e034 for e in t['events'])
assert not any(e['kind']=='invalid_crc' for e in t['events'])
assert len(pairs)==len(checks)==117
assert all(e.get('checksum_match') is True for e in checks)
mismatches = []
for i,(p,e) in enumerate(zip(pairs,checks)):
    p['observed_crc'] = '0x%08x' % e['actual_crc_w0']
    p['expected_crc'] = e['expected_crc_sp_cc']
    p['observed_equals_expected'] = e['actual_crc_w0'] == int(e['expected_crc_sp_cc'],16)
    p['crc32_equals_observed'] = int(p['computed_crc32'],16) == e['actual_crc_w0']
    p['raw_call_pc'] = e['rva']
    if not p['observed_equals_expected'] or not p['crc32_equals_observed']:mismatches.append(i)
sections = []
for name,rva,size in [('text',0x164000,0x41bf7c),('rodata',0x91b00,0xb01cc),('mytext',0x57ff7c,0x5ec),('plt',0x580570,0x1100)]:
    b=(P/(name+'.bin')).read_bytes()
    assert len(b)==size and any(b)
    old=D/'prior-captures'/(name+'.bin')
    sections.append({'name':name,'rva':hex(rva),'size':hex(size),'sha256':hashlib.sha256(b).hexdigest()})
report={'source_sha256':t['source_sha256'],'endpoint_reason':t['reason'],'final_pc':t['pc'],'crc_call_count':len(pairs),'crc_compare_count':len(checks),'total_crc_input_bytes':sum(p['length'] for p in pairs),'constructor_flow_events':[e for e in t['events'] if e['kind'] in ('constructor_return','harness_return')],'checksum_mismatch_points':mismatches,'observed_all_match':all(p['observed_equals_expected'] for p in pairs),'standard_crc32_recomputed_all_match':all(p['crc32_equals_observed'] for p in pairs),'crc_contexts':contexts,'invalid_crc_events':[e for e in t['events'] if e['kind']=='invalid_crc'],'unhandled_syscall_events':[e for e in t['events'] if e.get('kind')=='unhandled syscall'],'sections':sections,'individual_crc_evidence':pairs,'emulated_only':True}
(P/'independent-audit.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k not in ['individual_crc_evidence']},indent=2))
