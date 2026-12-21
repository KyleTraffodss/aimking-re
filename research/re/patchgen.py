import struct
from capstone import *
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
def stp_pre(rt,rt2,rn,imm): return 0xA9800000|(((imm//8)&0x7f)<<15)|(rt2<<10)|(rn<<5)|rt
def stp_off(rt,rt2,rn,imm): return 0xA9000000|(((imm//8)&0x7f)<<15)|(rt2<<10)|(rn<<5)|rt
def ldp_off(rt,rt2,rn,imm): return 0xA9400000|(((imm//8)&0x7f)<<15)|(rt2<<10)|(rn<<5)|rt
def ldp_post(rt,rt2,rn,imm): return 0xA8C00000|(((imm//8)&0x7f)<<15)|(rt2<<10)|(rn<<5)|rt
def ldp_s_off(rt,rt2,rn,imm): return 0x2D400000|(((imm//4)&0x7f)<<15)|(rt2<<10)|(rn<<5)|rt
def mov_sp(rd): return 0x91000000|(31<<5)|rd
def str_x(rt,rn,imm): return 0xF9000000|((imm//8)<<10)|(rn<<5)|rt
def ldr_x(rt,rn,imm): return 0xF9400000|((imm//8)<<10)|(rn<<5)|rt
def str_w(rt,rn,imm): return 0xB9000000|((imm//4)<<10)|(rn<<5)|rt
def ldr_w(rt,rn,imm): return 0xB9400000|((imm//4)<<10)|(rn<<5)|rt
def str_s(rt,rn,imm): return 0xBD000000|((imm//4)<<10)|(rn<<5)|rt
def ldr_s(rt,rn,imm): return 0xBD400000|((imm//4)<<10)|(rn<<5)|rt
def movz_w(rd,imm): return 0x52800000|((imm&0xffff)<<5)|rd
def adrp(rd,pc,tgt):
    d=(tgt&~0xfff)-(pc&~0xfff); imm=d>>12
    return 0x90000000|((imm&3)<<29)|(((imm>>2)&0x7ffff)<<5)|rd
def add_imm(rd,rn,imm): return 0x91000000|((imm&0xfff)<<10)|(rn<<5)|rd
def bl(pc,tgt): return 0x94000000|(((tgt-pc)>>2)&0x3ffffff)
def b(pc,tgt):  return 0x14000000|(((tgt-pc)>>2)&0x3ffffff)
def fcvt_d_s(rd,rn): return 0x1E22C000|(rn<<5)|rd

class Emit:
    def __init__(s,base): s.base=base; s.w=[]
    def pc(s): return s.base+4*len(s.w)
    def __call__(s,w): s.w.append(w); return s
    def bytes(s): return b''.join(struct.pack('<I',x) for x in s.w)

CLAIM=0x581670; REPORT=0x581700
TAG1=0x5817c0; FMT1=0x5817d0; TAG2=0x5817f0; FMT2=0x581800
LOG=0x580670; CLAIM_IMPL=0x2a16fc; REPORT_IMPL=0x2a12a4

e=Emit(CLAIM)
e(stp_pre(29,30,31,-0x30)); e(mov_sp(29)); e(stp_off(1,2,31,0x10)); e(str_x(0,31,0x20))
e(movz_w(0,4)); e(adrp(1,e.pc(),TAG1)); e(add_imm(1,1,TAG1&0xfff))
e(adrp(2,e.pc(),FMT1)); e(add_imm(2,2,FMT1&0xfff))
e(ldr_x(3,31,0x10)); e(ldr_x(4,31,0x18)); e(bl(e.pc(),LOG))
e(ldr_x(0,31,0x20)); e(ldp_off(1,2,31,0x10)); e(ldp_post(29,30,31,0x30)); e(b(e.pc(),CLAIM_IMPL))
claim=e.bytes()

e=Emit(REPORT)
e(stp_pre(29,30,31,-0x40)); e(mov_sp(29)); e(stp_off(1,2,31,0x10))
e(str_w(3,31,0x20)); e(str_s(0,31,0x24)); e(str_s(1,31,0x28)); e(str_x(0,31,0x30))
e(movz_w(0,4)); e(adrp(1,e.pc(),TAG2)); e(add_imm(1,1,TAG2&0xfff))
e(adrp(2,e.pc(),FMT2)); e(add_imm(2,2,FMT2&0xfff))
e(ldr_x(3,31,0x10)); e(ldr_x(4,31,0x18)); e(ldr_w(5,31,0x20))
e(ldr_s(0,31,0x24)); e(fcvt_d_s(0,0)); e(ldr_s(1,31,0x28)); e(fcvt_d_s(1,1))
e(bl(e.pc(),LOG))
e(ldr_x(0,31,0x30)); e(ldp_off(1,2,31,0x10)); e(ldr_w(3,31,0x20)); e(ldp_s_off(0,1,31,0x24))
e(ldp_post(29,30,31,0x40)); e(b(e.pc(),REPORT_IMPL))
report=e.bytes()

for name,blob,base in (('claim',claim,CLAIM),('report',report,REPORT)):
    print(f'--- {name} @0x{base:x} ({len(blob)} bytes) ---')
    for i in md.disasm(blob,base): print('  %08x: %-8s %s'%(i.address,i.mnemonic,i.op_str))
open('re/claim.bin','wb').write(claim); open('re/report.bin','wb').write(report)
