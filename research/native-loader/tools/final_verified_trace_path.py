import os,sys,struct,json,time,hashlib
from pathlib import Path
D=Path(__file__).parent
from unicorn import *
from unicorn.arm64_const import *
from elftools.elf.elffile import ELFFile
limit=int(sys.argv[1],0) if len(sys.argv)>1 else 200_000_000
blob=(D/'libcrashlytics.so').read_bytes();f=(D/'libcrashlytics.so').open('rb');elf=ELFFile(f)
base=0x70000000;stack=base+0x1200000;heap=[base+0x1400000]
out=D/'verified-path-run';out.mkdir(exist_ok=True);crcdir=out/'crc-inputs';crcdir.mkdir(exist_ok=True)
u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u.mem_map(base,0x1200000);u.mem_map(stack,0x200000);u.mem_map(heap[0],0x1100000)
for s in elf.iter_segments():
 if s['p_type']=='PT_LOAD':u.mem_write(base+s['p_vaddr'],s.data())
segs=[s for s in elf.iter_segments() if s['p_type']=='PT_LOAD']
def find32(pc):
 for s in segs:
  r=pc-base
  if s['p_vaddr']<=r<s['p_vaddr']+s['p_filesz']:
   pos=s['p_offset']+r-s['p_vaddr'];return struct.unpack_from('<I',blob,pos)[0]
 return 0
dyn=next(s for s in elf.iter_segments() if s['p_type']=='PT_DYNAMIC');dt={t.entry.d_tag:t.entry.d_val for t in dyn.iter_tags()}
print('DYNAMIC',[(k,hex(v)) for k,v in dt.items()],flush=True)
# Relocate self-relative pointers and intercept imports if reached.
stubs=base+0x1150000;stub_names={}
for i in range(4096):u.mem_write(stubs+i*16,struct.pack('<I',0xd65f03c0))
rels=elf.get_section_by_name('.rela.dyn')
if rels:
 syms=list(elf.get_section_by_name('.dynsym').iter_symbols())
 for rel in rels.iter_relocations():
  typ=rel.entry.r_info_type;sym=syms[rel.entry.r_info_sym];where=base+rel.entry.r_offset
  if typ==1027:value=base+rel.entry.r_addend
  elif typ in (257,1025,1026):
   value=stubs+rel.entry.r_info_sym*16;stub_names[value]=(sym.name,rel.entry.r_offset-base,typ)
  else:raise RuntimeError(('unsupported relocation',typ))
  u.mem_write(where,struct.pack('<Q',value))
# Only exact SVC opcodes in the executable PT_LOAD, not hardcoded guessed addresses.
svcs={}
for s in segs:
 if not s['p_flags']&1:continue
 data=s.data()
 for pos in range(s['p_filesz']-4):
  if data[pos:pos+4]==b'\x01\x00\x00\xd4':svcs[base+s['p_vaddr']+pos]=s['p_vaddr']+pos
regs=[UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_X3,UC_ARM64_REG_X4,UC_ARM64_REG_X5,UC_ARM64_REG_X8]
log=[];stop=['instruction_limit'];t0=time.time()
sections={'text':(0x164000,0x41bf7c),'rodata':(0x91b00,0xb01cc),'mytext':(0x57ff7c,0x5ec),'plt':(0x580570,0x1100)}
def export_sections():
 for name,(rva,n) in sections.items():
  (out/(name+'.bin')).write_bytes(bytes(u.mem_read(base+rva,n)))
def save():
 data={'source_sha256':hashlib.sha256(blob).hexdigest(),'size':len(blob),'base':base,'entry':hex(dt['DT_INIT']),'limit':limit,'reason':stop[0],'pc':hex(u.reg_read(UC_ARM64_REG_PC)-base),'registers':{f'x{i}':hex(u.reg_read(globals()['UC_ARM64_REG_X'+str(i)])) for i in range(31)},'sp':hex(u.reg_read(UC_ARM64_REG_SP)),'elapsed_seconds':time.time()-t0,'svc_rvas':list(map(hex,svcs.values())),'svc_rvas':list(map(hex,svcs.values())),'events':log}
 (out/'events.next.json').write_text(json.dumps(data,indent=2));os.replace(out/'events.next.json',out/'events.json');print('CHECKPOINT',json.dumps({k:v for k,v in data.items() if k not in ('events','svc_rvas','registers')}),flush=True)
def syscall(uc,addr,size,_):
 a=[uc.reg_read(r) for r in regs];nr=a[-1];ret=0
 if nr==222:
  if a[0] and a[3]&0x10:ret=a[0]
  else:ret=heap[0];heap[0]+=(a[1]+0xfff)&~0xfff
 elif nr in (215,226,57):
  if nr==215:
   left=a[1];zero=bytes([0])*4096
   for offset in range(0,left,len(zero)):uc.mem_write(a[0]+offset,zero[:min(len(zero),left-offset)])
  ret=0
 else:
  stop[0]='unhandled syscall';print('UNHANDLED',nr,list(map(hex,a)),flush=True);save();uc.emu_stop();return
 row={'kind':'syscall','rva':hex(addr-base),'nr':nr,'args':list(map(hex,a)),'ret':hex(ret)};log.append(row);print('SYS',row,flush=True);uc.reg_write(UC_ARM64_REG_X0,ret);uc.reg_write(UC_ARM64_REG_PC,addr+4)
 if nr==222 and a[0] and a[3]&0x10:
  end=a[0]+a[1];p=a[0]
  while p<end:uc.mem_write(p,bytes([0])*min(4096,end-p));p+=4096
for addr in svcs:u.hook_add(UC_HOOK_CODE,syscall,begin=addr,end=addr)
checks={0x87e018:'wrapper_entry',0x87e030:'call_unpacker',0x887400:'unpacker_entry',0x87f308:'reconstruction_body',0x87f0dc:'transform_call',0x87f12c:'crc_call',0x87f134:'crc_computed',0x87f140:'crc_compared',0x87f47c:'invalid_crc',0x87e034:'wrapper_return',0x87e04c:'constructor_branch_select',0x87e050:'constructor_indirect_branch',0x87e054:'zero_path_ret',0x871000:'constructor_entry_thunk',0x871034:'thunk_inner_return',0x87105c:'thunk_restore_return',0x871064:'thunk_indirect_branch',0x871068:'thunk_zero_return',0x8a2540:'target_return_thunk'}
def event(uc,addr,size,name):
 a=[uc.reg_read(r) for r in regs];row={'kind':name,'rva':addr-base,'regs':list(map(hex,a))}
 sp=uc.reg_read(UC_ARM64_REG_SP)
 row['sp']=hex(sp)
 if name in ('wrapper_return','zero_path_ret','constructor_branch_select','constructor_indirect_branch','constructor_entry_thunk','thunk_inner_return','thunk_restore_return','thunk_indirect_branch','thunk_zero_return','target_return_thunk'):
  row['x16']=hex(uc.reg_read(UC_ARM64_REG_X16));row['x30']=hex(uc.reg_read(UC_ARM64_REG_X30));row['x29']=hex(uc.reg_read(UC_ARM64_REG_X29))
 if name=='wrapper_return':
  (out/'late-loader-memory.bin').write_bytes(bytes(uc.mem_read(base+0x870000,0xc000)))
 if name in ('constructor_entry_thunk','target_return_thunk'):
  row['instructions_hex']=bytes(uc.mem_read(addr,0x80)).hex()

 if name=='crc_call':
  row['crc_input']={'buffer_rva':hex(a[0]-base),'length':a[1],'context_rva':hex(a[2]-base)}
  data=bytes(uc.mem_read(a[0],a[1]));digest=hashlib.sha256(data).hexdigest();filename='%03d-%s.bin' % (sum(e['kind']=='crc_call' for e in log),digest)
  (crcdir/filename).write_bytes(data);row['crc_data_file']='crc-inputs/'+filename;row['crc_data_sha256']=digest
 if name in ('crc_computed','crc_compared','invalid_crc','wrapper_return'):
  try:
   sp=uc.reg_read(UC_ARM64_REG_SP)
   row['actual_crc_w0']=a[0]&0xffffffff
   row['expected_crc_sp_cc']=hex(struct.unpack('<I',bytes(uc.mem_read(sp+0xcc,4)))[0])
   row['checksum_match']=row['actual_crc_w0']==int(row['expected_crc_sp_cc'],16)
   row['descriptor']=bytes(uc.mem_read(uc.reg_read(UC_ARM64_REG_X19),32)).hex();row['slot']=uc.reg_read(UC_ARM64_REG_X26);row['group']=uc.reg_read(UC_ARM64_REG_X20)
  except Exception as e:row['error']=str(e)
 if name in ('invalid_crc',):stop[0]=name
 if name!='constructor_return' and stop[0] not in ('instruction_limit',name):raise RuntimeError(('events outlived terminal reason',stop[0],name))
 log.append(row)
 if name=='wrapper_return':
  (out/'final-stream.bin').write_bytes(bytes(uc.mem_read(base+0x892de0,0x431b06+0xea0)))
 export_sections()
 if name not in ('transform_call','crc_call','crc_computed'):save()
 if name in ('invalid_crc','wrapper_return','constructor_return'):export_sections()
 if name in ('invalid_crc',):uc.emu_stop()
 
for r,name in checks.items():u.hook_add(UC_HOOK_CODE,event,begin=base+r,end=base+r,user_data=name)
def external(uc,addr,size,st):
 name,rva,typ=stub_names[addr];a=[uc.reg_read(r) for r in regs];row={'kind':'import','name':name,'got_rva':rva,'args':list(map(hex,a))};log.append(row);print('IMPORT',row,flush=True)
 if name in ('memcpy','memmove','memset'):
  dst,src,n=a[:3];uc.reg_write(UC_ARM64_REG_X0,dst)
  if name=='memset':uc.mem_write(dst,bytes([src&255])*n)
  else:uc.mem_write(dst,bytes(uc.mem_read(src,n)))
 elif name in ('strlen','strncmp','strcmp'):
  def cstr(p):
   b=bytearray()
   while uc.mem_read(p+len(b),1)[0]:b+=uc.mem_read(p+len(b),1)
   return bytes(b)
  if name=='strlen':uc.reg_write(UC_ARM64_REG_X0,len(cstr(a[0])))
  else:uc.reg_write(UC_ARM64_REG_X0,0 if cstr(a[0])[:a[2] if name=='strncmp' else None]==cstr(a[1])[:a[2] if name=='strncmp' else None] else 1)
 elif name=='__errno':uc.reg_write(UC_ARM64_REG_X0,0)
 else:
  stop[0]='unhandled import '+name;print('UNHANDLED_IMPORT',name,flush=True);save();uc.emu_stop()
for addr,name in stub_names.items():u.hook_add(UC_HOOK_CODE,external,begin=addr,end=addr,user_data=None)
def inval(uc,access,addr,size,value,_):
 stop[0]='invalid memory '+hex(access);print('INVALID',stop[0],hex(addr),hex(uc.reg_read(UC_ARM64_REG_PC)),flush=True);save();return False
u.hook_add(UC_HOOK_MEM_INVALID,inval)
sentinel=base+0x1160000
def returned_to_caller(uc,addr,size,_):
 sp=uc.reg_read(UC_ARM64_REG_SP);lr=uc.reg_read(UC_ARM64_REG_LR)
 assert sp==stack+0x100000, ('caller stack was not restored',hex(sp),hex(stack+0x100000))
 assert lr==sentinel, ('unexpected caller return register',hex(lr))
 row={'kind':'harness_return','rva':hex(addr-base),'pc_absolute':hex(addr),'sp':hex(sp),'lr':hex(lr)}
 log.append(row);stop[0]='harness_return'
 export_sections();save();uc.emu_stop()
u.hook_add(UC_HOOK_CODE,returned_to_caller,begin=sentinel,end=sentinel)
u.reg_write(UC_ARM64_REG_SP,stack+0x100000);u.reg_write(UC_ARM64_REG_LR,sentinel)
for r in regs:u.reg_write(r,0)
try:u.emu_start(base+dt['DT_INIT'],base+0x1160000+4,count=limit)
except Exception as e:stop[0]=repr(e);print('ERROR',stop[0],flush=True)
export_sections()
save()
