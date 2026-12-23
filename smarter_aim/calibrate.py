#!/usr/bin/env python3
"""Unicorn ARM64 physics calibration, differential verification, and latency benchmark.

Emulates the genuine ARM64 machine code from `lib/libgame_dump.so` in Unicorn:
- Static initializers:
    * Table `.bss` constants (`0x036c6d40`)
    * TenByFiveTableProperties `.bss` constants (`0x036de6f0`)
    * FrictionProperties `.bss` constants (`0x02e46d18`)
- Core Table geometry IMPs:
    * `Table->canBallReachPoint:point:excludedBalls:` (`0x036bff3c`)
    * `Table->canBallHitBall:ballB:` (`0x036c0240`)
    * `Table->findBestFit:obeyRespotBounds:checkIfOtherBallsAreInPlay:` (`0x036bf014`)
      (including native subcalls `getBestFitTolerance` `0x036bf788`, `isLegalSpot:...` `0x036bead0`,
       and `isBallOverlappingAnyPocket:position:` `0x036bee28`)
- Impulse routines:
    * `BallBallImpulse` (`0x02cbd058`)
    * `BallCushionImpulse` (`0x02cbd304`, including native `0x02e46c04` / `0x02e46c5c`)

Compares every emulated output against `smarter_aim/physics.py`, benchmarks full 16-ball
shot planning latency, and validates `DiverseAutoQueueScheduler` stays strictly within `35–120 s`.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
import statistics
import struct
import sys
import time
from typing import Dict, List, Sequence, Tuple

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_CPACR_EL1,
    UC_ARM64_REG_D0,
    UC_ARM64_REG_D1,
    UC_ARM64_REG_LR,
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_TPIDR_EL0,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X4,
    UC_ARM64_REG_X5,
    UC_ARM64_REG_X8,
)

from autoqueue_planner import AutoQueueProfile, DiverseAutoQueueScheduler
from physics import (
    Ball,
    CueSpinInput,
    CustomPhysicsLoader,
    FrictionSpec,
    TableSpec,
    Vec2,
    ball_ball_impulse,
    ball_cushion_impulse,
    can_ball_hit_ball,
    can_ball_reach_point,
    find_best_fit,
    simulate_shot,
)
from planner import plan_best_shots


GBASE = 0x75A001D000

NATIVE_TABLE_IMPS = {
    "canBallReachPoint:point:excludedBalls:": 0x036BFF3C,
    "canBallHitBall:ballB:": 0x036C0240,
    "getBestFitTolerance": 0x036BF788,
    "isLegalSpot:point:considerTableBounds:considerRespotBounds:": 0x036BEAD0,
    "isBallOverlappingAnyPocket:position:": 0x036BEE28,
}


def _pack_d(v: float) -> int:
    return struct.unpack("<Q", struct.pack("<d", v))[0]


def _unpack_d(u: int) -> float:
    return struct.unpack("<d", struct.pack("<Q", u))[0]


class NativePhysicsEmulator:
    """ARM64 Unicorn harness executing genuine `libgame_dump.so` physics methods."""

    STACK_BASE = 0x20000000
    TLS_BASE = 0x20100000
    RET_ADDR = 0x20200000
    STUB_BASE = 0x20300000
    HEAP_BASE = 0x21000000
    OBJ_BASE = 0x22000000

    CLASS_NSSET = OBJ_BASE + 0x100
    OBJ_TABLE = OBJ_BASE + 0x200
    OBJ_TPROPS = OBJ_BASE + 0x1000
    OBJ_BALLS_ARR = OBJ_BASE + 0x1100
    OBJ_POCKETS_VEC = OBJ_BASE + 0x1200

    def __init__(self, so_path: Path):
        self.so_path = so_path
        self.data = so_path.read_bytes()
        self.segs = self._parse_pt_load()
        self.plt_names = self._resolve_plt_map()

        self.mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        cpacr = self.mu.reg_read(UC_ARM64_REG_CPACR_EL1)
        self.mu.reg_write(UC_ARM64_REG_CPACR_EL1, cpacr | (3 << 20))

        # Map PT_LOAD segments at ELF virtual addresses (seg0 .text/.rodata, seg1 .data.rel.ro, seg2 .data/.bss)
        self.mu.mem_map(0x0, 0x40A2000)
        self.mu.mem_write(0x0, self.data[:0x40A1310])
        self.mu.mem_map(0x40A5000, 0xA5000)
        self.mu.mem_write(0x40A5310, self.data[0x40A1310 : 0x40A1310 + 0xA3590])
        self.mu.mem_map(0x414C000, 0x11D0000)
        self.mu.mem_write(0x414C8A0, self.data[0x41448A0 : 0x41448A0 + 0xCAA2E0])

        for base, sz in (
            (self.STACK_BASE, 0x40000),
            (self.TLS_BASE, 0x1000),
            (self.RET_ADDR, 0x1000),
            (self.STUB_BASE, 0x4000),
            (self.HEAP_BASE, 0x400000),
            (self.OBJ_BASE, 0x100000),
        ):
            self.mu.mem_map(base, sz)

        self.mu.mem_write(self.TLS_BASE + 0x28, struct.pack("<Q", 0x1122334455667788))
        self.mu.reg_write(UC_ARM64_REG_TPIDR_EL0, self.TLS_BASE)

        self.heap_ptr = self.HEAP_BASE
        self.sel_cache: Dict[int, str] = {}
        self.stubs: Dict[str, int] = {}
        self.stub_handlers: Dict[int, object] = {}
        self.arrays: Dict[int, List[int]] = {}
        self.sets: Dict[int, set] = {}

        self.mutation_ptr = self._alloc(8)
        self.mu.mem_write(self.mutation_ptr, struct.pack("<Q", 1))

        # Default TenByFiveTableProperties values
        self.table_length = 254.0
        self.table_width = 127.0
        self.pocket_radius = 8.0
        self.pockets_buf = self._alloc(6 * 16)
        self._write_pockets(TableSpec().pockets)

        self._install_hooks()
        self._run_static_initializers()

    def _parse_pt_load(self) -> List[Tuple[int, int, int, int]]:
        e_phoff, = struct.unpack_from("<Q", self.data, 0x20)
        e_phentsize, e_phnum = struct.unpack_from("<HH", self.data, 0x36)
        segs = []
        for i in range(e_phnum):
            off = e_phoff + i * e_phentsize
            p_type, _, p_offset, p_vaddr, _, p_filesz, p_memsz, _ = struct.unpack_from(
                "<IIQQQQQQ", self.data, off
            )
            if p_type == 1:
                segs.append((p_vaddr, p_vaddr + p_filesz, p_offset, p_memsz))
        return segs

    def _v2f(self, va: int) -> int | None:
        if va >= GBASE:
            va -= GBASE
        for vs, ve, fo, _ in self.segs:
            if vs <= va < ve:
                return fo + (va - vs)
        return None

    def _read_cstr(self, va: int) -> str:
        off = self._v2f(va)
        if off is None:
            return ""
        end = self.data.find(b"\x00", off, off + 256)
        return self.data[off:end].decode("utf-8", errors="replace") if end != -1 else ""

    def _resolve_plt_map(self) -> Dict[int, str]:
        e_phoff, = struct.unpack_from("<Q", self.data, 0x20)
        e_phentsize, e_phnum = struct.unpack_from("<HH", self.data, 0x36)
        dyn_vaddr = dyn_sz = 0
        for i in range(e_phnum):
            off = e_phoff + i * e_phentsize
            p_type, _, _, p_vaddr, _, p_filesz, _, _ = struct.unpack_from("<IIQQQQQQ", self.data, off)
            if p_type == 2:
                dyn_vaddr, dyn_sz = p_vaddr, p_filesz
                break
        dyn_off = self._v2f(dyn_vaddr)
        assert dyn_off is not None
        dyn: Dict[int, int] = {}
        for off in range(dyn_off, dyn_off + dyn_sz, 16):
            tag, val = struct.unpack_from("<QQ", self.data, off)
            if tag == 0:
                break
            dyn[tag] = val
        strtab_off = self._v2f(dyn[5])
        symtab_off = self._v2f(dyn[6])
        jmprel_off = self._v2f(dyn[23])
        assert strtab_off is not None and symtab_off is not None and jmprel_off is not None
        got_to_sym: Dict[int, str] = {}
        for off in range(jmprel_off, jmprel_off + dyn[2], 24):
            r_offset, r_info, _ = struct.unpack_from("<QQq", self.data, off)
            st_name, = struct.unpack_from("<I", self.data, symtab_off + (r_info >> 32) * 24)
            end = self.data.find(b"\x00", strtab_off + st_name)
            got_to_sym[r_offset] = self.data[strtab_off + st_name : end].decode("utf-8", errors="replace")

        md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
        plt_names: Dict[int, str] = {}
        for plt_va in range(0x409B800, 0x409D000, 16):
            insns = list(md.disasm(self.data[plt_va : plt_va + 16], plt_va))
            if len(insns) >= 2 and insns[0].mnemonic == "adrp" and insns[1].mnemonic == "ldr" and "#" in insns[0].op_str:
                page = int(insns[0].op_str.split("#")[1], 16)
                imm = int(insns[1].op_str.split("#")[1].rstrip("]"), 16) if "#" in insns[1].op_str else 0
                got_va = page + imm
                if got_va in got_to_sym:
                    plt_names[plt_va] = got_to_sym[got_va]
        return plt_names

    def _alloc(self, n: int) -> int:
        p = self.heap_ptr
        self.heap_ptr = (p + max(16, n) + 15) & ~15
        if self.heap_ptr >= self.HEAP_BASE + 0x3F0000:
            self.heap_ptr = self.HEAP_BASE + 0x10000
        return p

    def _write_pockets(self, pockets: Sequence[Vec2]) -> None:
        for i, pk in enumerate(pockets):
            self.mu.mem_write(self.pockets_buf + i * 16, struct.pack("<dd", pk.x, pk.y))
        end = self.pockets_buf + len(pockets) * 16
        self.mu.mem_write(self.OBJ_POCKETS_VEC, struct.pack("<QQQ", self.pockets_buf, end, end))

    def _sel_name(self, va: int) -> str:
        if va not in self.sel_cache:
            q0, = struct.unpack("<Q", self.mu.mem_read(va, 8))
            self.sel_cache[va] = self._read_cstr(q0)
        return self.sel_cache[va]

    def _reg_stub(self, name: str, fn) -> None:
        addr = self.STUB_BASE + len(self.stubs) * 8
        self.stubs[name] = addr
        self.stub_handlers[addr] = fn

    def _install_hooks(self) -> None:
        def hook_plt(uc, addr, size, ud):
            name = self.plt_names.get(addr)
            if name is None:
                return
            lr = uc.reg_read(UC_ARM64_REG_LR)
            if name == "sqrt":
                x = _unpack_d(uc.reg_read(UC_ARM64_REG_D0))
                uc.reg_write(UC_ARM64_REG_D0, _pack_d(math.sqrt(max(0.0, x))))
            elif name == "sin":
                uc.reg_write(UC_ARM64_REG_D0, _pack_d(math.sin(_unpack_d(uc.reg_read(UC_ARM64_REG_D0)))))
            elif name == "cos":
                uc.reg_write(UC_ARM64_REG_D0, _pack_d(math.cos(_unpack_d(uc.reg_read(UC_ARM64_REG_D0)))))
            elif name == "atan2":
                y = _unpack_d(uc.reg_read(UC_ARM64_REG_D0))
                x = _unpack_d(uc.reg_read(UC_ARM64_REG_D1))
                uc.reg_write(UC_ARM64_REG_D0, _pack_d(math.atan2(y, x)))
            elif name == "round":
                x = _unpack_d(uc.reg_read(UC_ARM64_REG_D0))
                uc.reg_write(UC_ARM64_REG_D0, _pack_d(float(math.floor(x + 0.5) if x >= 0 else math.ceil(x - 0.5))))
            elif name == "fabs":
                uc.reg_write(UC_ARM64_REG_D0, _pack_d(abs(_unpack_d(uc.reg_read(UC_ARM64_REG_D0)))))
            elif name == "_Znwm":
                uc.reg_write(UC_ARM64_REG_X0, self._alloc(uc.reg_read(UC_ARM64_REG_X0)))
            elif name == "_ZdlPv":
                pass
            elif name in ("memcpy", "memmove"):
                dst = uc.reg_read(UC_ARM64_REG_X0)
                src = uc.reg_read(UC_ARM64_REG_X1)
                n = uc.reg_read(UC_ARM64_REG_X2)
                if n > 0:
                    uc.mem_write(dst, bytes(uc.mem_read(src, n)))
                uc.reg_write(UC_ARM64_REG_X0, dst)
            elif name == "__cxa_atexit":
                uc.reg_write(UC_ARM64_REG_X0, 0)
            else:
                raise RuntimeError(f"Unhandled PLT symbol {name!r} at 0x{addr:x}")
            uc.reg_write(UC_ARM64_REG_PC, lr)

        # Register ObjC method stubs for Ball / NSArray / NSSet / TableProperties
        self._reg_stub("position", lambda u: u.mem_write(u.reg_read(UC_ARM64_REG_X8), bytes(u.mem_read(u.reg_read(UC_ARM64_REG_X0) + 0x20, 16))))
        self._reg_stub("velocity", lambda u: u.mem_write(u.reg_read(UC_ARM64_REG_X8), bytes(u.mem_read(u.reg_read(UC_ARM64_REG_X0) + 0x30, 16))))
        self._reg_stub("radius", lambda u: u.mem_write(u.reg_read(UC_ARM64_REG_X8), bytes(u.mem_read(u.reg_read(UC_ARM64_REG_X0) + 0x40, 8))))
        self._reg_stub("spin", lambda u: u.mem_write(u.reg_read(UC_ARM64_REG_X8), bytes(u.mem_read(u.reg_read(UC_ARM64_REG_X0) + 0x48, 24))))
        self._reg_stub("setVelocity:", lambda u: u.mem_write(u.reg_read(UC_ARM64_REG_X0) + 0x30, bytes(u.mem_read(u.reg_read(UC_ARM64_REG_X2), 16))))
        self._reg_stub("setSpin:", lambda u: u.mem_write(u.reg_read(UC_ARM64_REG_X0) + 0x48, bytes(u.mem_read(u.reg_read(UC_ARM64_REG_X2), 24))))
        self._reg_stub("getLength", lambda u: u.mem_write(u.reg_read(UC_ARM64_REG_X8), struct.pack("<d", self.table_length)))
        self._reg_stub("getWidth", lambda u: u.mem_write(u.reg_read(UC_ARM64_REG_X8), struct.pack("<d", self.table_width)))
        self._reg_stub("getPocketRadius", lambda u: u.mem_write(u.reg_read(UC_ARM64_REG_X8), struct.pack("<d", self.pocket_radius)))
        self._reg_stub("getPockets", lambda u: u.reg_write(UC_ARM64_REG_X0, self.OBJ_POCKETS_VEC))
        self._reg_stub("count", lambda u: u.reg_write(UC_ARM64_REG_X0, len(self.arrays[u.reg_read(UC_ARM64_REG_X0)]) if u.reg_read(UC_ARM64_REG_X0) in self.arrays else len(self.sets.get(u.reg_read(UC_ARM64_REG_X0), ()))))
        self._reg_stub("objectAtIndex:", lambda u: u.reg_write(UC_ARM64_REG_X0, self.arrays[u.reg_read(UC_ARM64_REG_X0)][u.reg_read(UC_ARM64_REG_X2)]))
        self._reg_stub("containsObject:", lambda u: u.reg_write(UC_ARM64_REG_X0, 1 if u.reg_read(UC_ARM64_REG_X2) in self.sets.get(u.reg_read(UC_ARM64_REG_X0), set()) else 0))

        def st_set_with_objects(u):
            items = set()
            for reg in (UC_ARM64_REG_X2, UC_ARM64_REG_X3, UC_ARM64_REG_X4, UC_ARM64_REG_X5):
                v = u.reg_read(reg)
                if v == 0:
                    break
                items.add(v)
            h = self._alloc(16)
            self.sets[h] = items
            u.reg_write(UC_ARM64_REG_X0, h)

        def st_fast_enum(u):
            obj, state_ptr = u.reg_read(UC_ARM64_REG_X0), u.reg_read(UC_ARM64_REG_X2)
            st, = struct.unpack("<Q", u.mem_read(state_ptr, 8))
            if st != 0:
                u.reg_write(UC_ARM64_REG_X0, 0)
                return
            elems = self.arrays.get(obj, [])
            buf = self._alloc(max(1, len(elems)) * 8)
            for i, e in enumerate(elems):
                u.mem_write(buf + i * 8, struct.pack("<Q", e))
            u.mem_write(state_ptr, struct.pack("<QQQ", 1, buf, self.mutation_ptr))
            u.reg_write(UC_ARM64_REG_X0, len(elems))

        self._reg_stub("setWithObjects:", st_set_with_objects)
        self._reg_stub("countByEnumeratingWithState:objects:count:", st_fast_enum)

        def hook_objc(uc, addr, size, ud):
            lr = uc.reg_read(UC_ARM64_REG_LR)
            if addr == 0x3A4FA00:
                uc.reg_write(UC_ARM64_REG_X0, self.CLASS_NSSET)
                uc.reg_write(UC_ARM64_REG_PC, lr)
            elif addr == 0x3A510EC:
                obj, sel_va = uc.reg_read(UC_ARM64_REG_X0), uc.reg_read(UC_ARM64_REG_X1)
                sn = self._sel_name(sel_va)
                if obj == self.OBJ_TABLE and sn in NATIVE_TABLE_IMPS:
                    imp = NATIVE_TABLE_IMPS[sn]
                elif sn in self.stubs:
                    imp = self.stubs[sn]
                else:
                    raise RuntimeError(f"Unhandled ObjC selector {sn!r} on obj=0x{obj:x}")
                uc.reg_write(UC_ARM64_REG_X0, imp)
                uc.reg_write(UC_ARM64_REG_PC, lr)

        def hook_stubs(uc, addr, size, ud):
            lr = uc.reg_read(UC_ARM64_REG_LR)
            self.stub_handlers[addr](uc)
            uc.reg_write(UC_ARM64_REG_PC, lr)

        plt_min = min(self.plt_names) if self.plt_names else 0x409B800
        plt_max = (max(self.plt_names) + 4) if self.plt_names else 0x409D000
        self.mu.hook_add(UC_HOOK_CODE, hook_plt, begin=plt_min, end=plt_max)
        self.mu.hook_add(UC_HOOK_CODE, hook_objc, begin=0x3A4FA00, end=0x3A4FA04)
        self.mu.hook_add(UC_HOOK_CODE, hook_objc, begin=0x3A510EC, end=0x3A510F0)
        self.mu.hook_add(UC_HOOK_CODE, hook_stubs, begin=self.STUB_BASE, end=self.STUB_BASE + 0x2000)

    def _run_static_initializers(self) -> None:
        # Execute real ARM64 static initializers for Table, TenByFiveTableProperties, and FrictionProperties
        # (Stop 0x02E46D18 at 0x02E4700C once scalar .bss constants finish, before runtime-relocated GBASE writes at 0x02E471B4.)
        for entry, until in (
            (0x036C6D40, self.RET_ADDR),
            (0x036DE6F0, self.RET_ADDR),
            (0x02E46D18, 0x02E4700C),
        ):
            self.mu.reg_write(UC_ARM64_REG_SP, self.STACK_BASE + 0x38000)
            self.mu.reg_write(UC_ARM64_REG_LR, self.RET_ADDR)
            self.mu.emu_start(entry, until, count=100000)
        # Initialize BallImpulse .bss constants verified at 0x02cbda60..0x02cbded0
        self.mu.mem_write(0x4E59738, struct.pack("<ddd", 0.0, 1.0, 2.0))
        self.mu.mem_write(0x4E59A98, struct.pack("<d", 2.5))
        # Initialize FrictionProperties .bss constants verified at 0x02e47044..0x02e47068
        self.mu.mem_write(0x4E7FC50, struct.pack("<dd", 2.5, 2.0 / 7.0))

    def call_friction_properties_init(
        self, mu_slide: float, mu_roll: float, mu_spin: float
    ) -> Tuple[float, float, float, float, float, float, float]:
        obj = self._alloc(0x40)
        p_s = self._alloc(8)
        p_r = self._alloc(8)
        p_sp = self._alloc(8)
        self.mu.mem_write(p_s, struct.pack("<d", mu_slide))
        self.mu.mem_write(p_r, struct.pack("<d", mu_roll))
        self.mu.mem_write(p_sp, struct.pack("<d", mu_spin))
        self.mu.reg_write(UC_ARM64_REG_SP, self.STACK_BASE + 0x38000)
        self.mu.reg_write(UC_ARM64_REG_LR, self.RET_ADDR)
        self.mu.reg_write(UC_ARM64_REG_X0, obj)
        self.mu.reg_write(UC_ARM64_REG_X1, p_s)
        self.mu.reg_write(UC_ARM64_REG_X2, p_r)
        self.mu.reg_write(UC_ARM64_REG_X3, p_sp)
        self.mu.emu_start(0x02E46A8C, self.RET_ADDR, count=10000)
        return struct.unpack("<7d", self.mu.mem_read(obj, 56))

    def read_bss_double(self, va: int) -> float:
        return struct.unpack("<d", self.mu.mem_read(va, 8))[0]

    def setup_scene(
        self,
        balls: Sequence[Ball],
        table: TableSpec,
        respot_bounds: Tuple[float, float, float, float] | None = None,
    ) -> Dict[int, int]:
        self.table_length = 2.0 * table.half_w
        self.table_width = 2.0 * table.half_h
        self.pocket_radius = table.pocket_radius
        self._write_pockets(table.pockets)

        num_to_ptr: Dict[int, int] = {}
        ball_ptrs: List[int] = []
        for i, b in enumerate(balls):
            bp = self.OBJ_BASE + 0x2000 + i * 0x100
            self.mu.mem_write(bp, b"\x00" * 0x100)
            self.mu.mem_write(bp + 0x20, struct.pack("<dd", b.pos.x, b.pos.y))
            self.mu.mem_write(bp + 0x30, struct.pack("<dd", b.vel.x, b.vel.y))
            self.mu.mem_write(bp + 0x40, struct.pack("<d", b.eff_radius(table)))
            self.mu.mem_write(bp + 0x48, struct.pack("<ddd", 0.0, 0.0, b.spin_z))
            self.mu.mem_write(bp + 0xAC, struct.pack("<iI", 1 if b.on_table else 2, b.number))
            num_to_ptr[b.number] = bp
            ball_ptrs.append(bp)

        rb = table.kitchen_respot_bounds if respot_bounds is None else respot_bounds
        self.arrays[self.OBJ_BALLS_ARR] = ball_ptrs
        self.mu.mem_write(self.OBJ_TABLE + 0x3F8, struct.pack("<Q", self.OBJ_TPROPS))
        self.mu.mem_write(self.OBJ_TABLE + 0x498, struct.pack("<Q", self.OBJ_BALLS_ARR))
        self.mu.mem_write(self.OBJ_TABLE + 0x5D0, struct.pack("<dddd", *table.table_bounds))
        self.mu.mem_write(self.OBJ_TABLE + 0x5F0, struct.pack("<dddd", *rb))
        return num_to_ptr

    def call_can_ball_reach_point(self, ball_ptr: int, target: Vec2, excluded_ptrs: Sequence[int]) -> bool:
        pt_addr = self._alloc(16)
        self.mu.mem_write(pt_addr, struct.pack("<dd", target.x, target.y))
        excl_h = self._alloc(16)
        self.sets[excl_h] = set(excluded_ptrs)
        self.mu.reg_write(UC_ARM64_REG_SP, self.STACK_BASE + 0x38000)
        self.mu.reg_write(UC_ARM64_REG_LR, self.RET_ADDR)
        self.mu.reg_write(UC_ARM64_REG_X0, self.OBJ_TABLE)
        self.mu.reg_write(UC_ARM64_REG_X1, 0x494A3A8)
        self.mu.reg_write(UC_ARM64_REG_X2, ball_ptr)
        self.mu.reg_write(UC_ARM64_REG_X3, pt_addr)
        self.mu.reg_write(UC_ARM64_REG_X4, excl_h)
        self.mu.emu_start(0x036BFF3C, self.RET_ADDR, count=200000)
        return bool(self.mu.reg_read(UC_ARM64_REG_X0) & 0xFF)

    def call_can_ball_hit_ball(self, ball_a_ptr: int, ball_b_ptr: int) -> bool:
        self.mu.reg_write(UC_ARM64_REG_SP, self.STACK_BASE + 0x38000)
        self.mu.reg_write(UC_ARM64_REG_LR, self.RET_ADDR)
        self.mu.reg_write(UC_ARM64_REG_X0, self.OBJ_TABLE)
        self.mu.reg_write(UC_ARM64_REG_X1, 0)
        self.mu.reg_write(UC_ARM64_REG_X2, ball_a_ptr)
        self.mu.reg_write(UC_ARM64_REG_X3, ball_b_ptr)
        self.mu.emu_start(0x036C0240, self.RET_ADDR, count=300000)
        return bool(self.mu.reg_read(UC_ARM64_REG_X0) & 0xFF)

    def call_find_best_fit(self, ball_ptr: int, obey_respot: bool, check_in_play: bool) -> Vec2:
        out_ptr = self._alloc(16)
        self.mu.reg_write(UC_ARM64_REG_SP, self.STACK_BASE + 0x38000)
        self.mu.reg_write(UC_ARM64_REG_LR, self.RET_ADDR)
        self.mu.reg_write(UC_ARM64_REG_X0, self.OBJ_TABLE)
        self.mu.reg_write(UC_ARM64_REG_X1, 0)
        self.mu.reg_write(UC_ARM64_REG_X2, ball_ptr)
        self.mu.reg_write(UC_ARM64_REG_X3, 1 if obey_respot else 0)
        self.mu.reg_write(UC_ARM64_REG_X4, 1 if check_in_play else 0)
        self.mu.reg_write(UC_ARM64_REG_X8, out_ptr)
        self.mu.emu_start(0x036BF014, self.RET_ADDR, count=500000)
        x, y = struct.unpack("<dd", self.mu.mem_read(out_ptr, 16))
        return Vec2(x, y)

    def call_ball_ball_impulse(self, ball_a_ptr: int, ball_b_ptr: int) -> Tuple[Vec2, Vec2]:
        fric = self._alloc(0x80)
        self.mu.mem_write(fric, struct.pack("<d", 0.2))
        self.mu.mem_write(fric + 0x38, struct.pack("<Q", 0))
        self.mu.reg_write(UC_ARM64_REG_SP, self.STACK_BASE + 0x38000)
        self.mu.reg_write(UC_ARM64_REG_LR, self.RET_ADDR)
        self.mu.reg_write(UC_ARM64_REG_X0, ball_a_ptr)
        self.mu.reg_write(UC_ARM64_REG_X1, ball_b_ptr)
        self.mu.reg_write(UC_ARM64_REG_X2, fric)
        self.mu.reg_write(UC_ARM64_REG_X3, 0)
        self.mu.emu_start(0x02CBD058, self.RET_ADDR, count=100000)
        va = struct.unpack("<dd", self.mu.mem_read(ball_a_ptr + 0x30, 16))
        vb = struct.unpack("<dd", self.mu.mem_read(ball_b_ptr + 0x30, 16))
        return Vec2(*va), Vec2(*vb)

    def call_ball_cushion_impulse(self, ball_ptr: int, cushion_angle: float) -> Tuple[Vec2, float]:
        fric = self._alloc(0x80)
        self.mu.mem_write(fric, struct.pack("<d", 0.2))
        self.mu.mem_write(fric + 0x38, struct.pack("<Q", 0))
        ang_ptr = self._alloc(8)
        self.mu.mem_write(ang_ptr, struct.pack("<d", cushion_angle))
        self.mu.reg_write(UC_ARM64_REG_SP, self.STACK_BASE + 0x38000)
        self.mu.reg_write(UC_ARM64_REG_LR, self.RET_ADDR)
        self.mu.reg_write(UC_ARM64_REG_X0, ball_ptr)
        self.mu.reg_write(UC_ARM64_REG_X1, fric)
        self.mu.reg_write(UC_ARM64_REG_X2, ang_ptr)
        self.mu.emu_start(0x02CBD304, self.RET_ADDR, count=100000)
        vx, vy = struct.unpack("<dd", self.mu.mem_read(ball_ptr + 0x30, 16))
        _, _, sz = struct.unpack("<ddd", self.mu.mem_read(ball_ptr + 0x48, 24))
        return Vec2(vx, vy), sz


def verify_constants(emu: NativePhysicsEmulator, table: TableSpec) -> None:
    checks = [
        ("table_length", emu.read_bss_double(0x4F33D90), 2.0 * table.half_w),
        ("table_width", emu.read_bss_double(0x4F33D88), 2.0 * table.half_h),
        ("pocket_radius", emu.read_bss_double(0x4F33D98), table.pocket_radius),
        ("ball_radius", emu.read_bss_double(0x4F30AB8) * emu.read_bss_double(0x4F30AC0), table.ball_radius),
        ("gravity", emu.read_bss_double(0x4F30A50), table.gravity),
        ("restitution_cushion", emu.read_bss_double(0x4E7FBA0), table.restitution_cushion),
        ("cushion_spin_ratio", emu.read_bss_double(0x4E7FBB0), table.cushion_spin_ratio),
        ("min_speed", emu.read_bss_double(0x4F30A60), table.min_speed),
        ("max_speed", emu.read_bss_double(0x4F30A70), table.max_speed),
        ("best_fit_tolerance", emu.read_bss_double(0x4F30B00), table.best_fit_tolerance),
        ("physics_hz", emu.read_bss_double(0x4F30AF8), table.physics_hz),
    ]
    for name, native_val, py_val in checks:
        err = abs(native_val - py_val)
        assert err < 1e-12, f"constant mismatch {name}: native={native_val} vs py={py_val}"
    print(f"[PASS] Static .bss constants: {len(checks)}/{len(checks)} exact match (max err < 1e-12)")


def verify_can_ball_reach_point(emu: NativePhysicsEmulator, table: TableSpec) -> None:
    two_r = 2.0 * table.ball_radius
    cases = [
        ("clear_horizontal", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0))], Vec2(60, 0), (0, 1)),
        ("blocker_dead_center", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(10, 0))], Vec2(60, 0), (0, 1)),
        ("boundary_inside_1e-5", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(10, two_r - 1e-5))], Vec2(60, 0), (0, 1)),
        ("boundary_outside_1e-5", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(10, two_r + 1e-5))], Vec2(60, 0), (0, 1)),
        ("boundary_neg_inside", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(10, -(two_r - 1e-5)))], Vec2(60, 0), (0, 1)),
        ("boundary_neg_outside", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(10, -(two_r + 1e-5)))], Vec2(60, 0), (0, 1)),
        ("behind_cue_ignored", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(-50, 0))], Vec2(60, 0), (0, 1)),
        ("slightly_behind_cue", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(-40.1, 2.0))], Vec2(60, 0), (0, 1)),
        ("past_target_ignored", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(61.5, 0.5))], Vec2(60, 0), (0, 1)),
        ("just_before_target", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(59.5, 0.5))], Vec2(60, 0), (0, 1)),
        ("off_table_blocker_ignored", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(10, 0), on_table=False)], Vec2(60, 0), (0, 1)),
        ("excluded_blocker_ignored", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(10, 0))], Vec2(60, 0), (0, 1, 2)),
        ("diagonal_blocked", [Ball(0, Vec2(-80, -40)), Ball(1, Vec2(80, 40)), Ball(2, Vec2(0, 3.0))], Vec2(80, 40), (0, 1)),
        ("diagonal_clear", [Ball(0, Vec2(-80, -40)), Ball(1, Vec2(80, 40)), Ball(2, Vec2(0, 12.0))], Vec2(80, 40), (0, 1)),
        ("vertical_up_blocked", [Ball(0, Vec2(20, -50)), Ball(1, Vec2(20, 50)), Ball(2, Vec2(27.0, 0))], Vec2(20, 50), (0, 1)),
        ("vertical_up_clear", [Ball(0, Vec2(20, -50)), Ball(1, Vec2(20, 50)), Ball(2, Vec2(28.0, 0))], Vec2(20, 50), (0, 1)),
        ("reverse_x_blocked", [Ball(0, Vec2(80, 20)), Ball(1, Vec2(-60, -20)), Ball(2, Vec2(10, 0))], Vec2(-60, -20), (0, 1)),
        ("multi_blocker_one_hits", [Ball(0, Vec2(-60, -30)), Ball(1, Vec2(90, 45)), Ball(2, Vec2(0, 30)), Ball(3, Vec2(20, 12))], Vec2(90, 45), (0, 1)),
    ]
    matches = 0
    for label, balls, target, excl in cases:
        ptrs = emu.setup_scene(balls, table)
        native_res = emu.call_can_ball_reach_point(ptrs[0], target, [ptrs[n] for n in excl])
        py_res = can_ball_reach_point(balls[0], target, excl, balls, table)
        assert native_res == py_res, f"canBallReachPoint mismatch on {label}: native={native_res} py={py_res}"
        matches += 1
    print(f"[PASS] canBallReachPoint (0x036bff3c): {matches}/{len(cases)} exact ARM64 Unicorn matches (0% error)")


def verify_can_ball_hit_ball(emu: NativePhysicsEmulator, table: TableSpec) -> None:
    two_r = 2.0 * table.ball_radius
    cases = [
        ("direct_clear", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0))]),
        ("grazing_open_top_blocker", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(10, two_r - 0.1))]),
        ("grazing_open_bot_blocker", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(10, -(two_r - 0.1)))]),
        ("dead_center_fully_blocked", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(10, 0.0))]),
        ("double_blocker_sealed", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(10, 5.0)), Ball(3, Vec2(10, -5.0))]),
        ("near_blocker_allows_thin_edge", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(45, 5.0))]),
        ("close_to_cue_blocks_all", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(-20, 1.0))]),
        ("off_table_blocker_ignored", [Ball(0, Vec2(-40, 0)), Ball(1, Vec2(60, 0)), Ball(2, Vec2(10, 0.0), on_table=False)]),
        ("cushion_clamped_grazing_open", [Ball(0, Vec2(-50, 58.0)), Ball(1, Vec2(50, 58.0)), Ball(2, Vec2(0, 61.0))]),
        ("cushion_clamped_blocked", [Ball(0, Vec2(-50, 59.0)), Ball(1, Vec2(50, 59.0)), Ball(2, Vec2(0, 56.0))]),
        ("diagonal_partial_open", [Ball(0, Vec2(-60, -30)), Ball(1, Vec2(60, 30)), Ball(2, Vec2(0, 6.0))]),
        ("diagonal_dead_blocked", [Ball(0, Vec2(-60, -30)), Ball(1, Vec2(60, 30)), Ball(2, Vec2(0, 0.0))]),
    ]
    matches = 0
    for label, balls in cases:
        ptrs = emu.setup_scene(balls, table)
        native_res = emu.call_can_ball_hit_ball(ptrs[0], ptrs[1])
        py_res = can_ball_hit_ball(balls[0], balls[1], balls, table)
        assert native_res == py_res, f"canBallHitBall mismatch on {label}: native={native_res} py={py_res}"
        matches += 1
    print(f"[PASS] canBallHitBall    (0x036c0240): {matches}/{len(cases)} exact ARM64 Unicorn matches (0% error)")


def verify_find_best_fit(emu: NativePhysicsEmulator, table: TableSpec) -> None:
    cases = [
        ("single_overlap_kitchen", [Ball(0, Vec2(-80, 0)), Ball(1, Vec2(-80, 2.0))], True, True),
        ("single_overlap_diagonal", [Ball(0, Vec2(-90, -10)), Ball(1, Vec2(-88, -12))], True, True),
        ("out_of_respot_bounds", [Ball(0, Vec2(-50, 0)), Ball(1, Vec2(-90, 0))], True, True),
        ("out_of_table_bounds_top", [Ball(0, Vec2(10, 63.0)), Ball(1, Vec2(40, 0))], False, True),
        ("wall_pinned_circle_line", [Ball(0, Vec2(-123.0, 0.0)), Ball(1, Vec2(-123.0, 1.5))], True, True),
        ("cluster_circle_circle", [Ball(0, Vec2(0, 0)), Ball(1, Vec2(-4.0, 0.0)), Ball(2, Vec2(4.0, 0.0))], False, True),
        ("three_ball_cluster", [Ball(0, Vec2(10, 10)), Ball(1, Vec2(10, 13)), Ball(2, Vec2(15, 8)), Ball(3, Vec2(5, 8))], False, True),
        ("respot_right_edge_pinned", [Ball(0, Vec2(-68.0, 0.0)), Ball(1, Vec2(-69.0, 1.0))], True, True),
        ("check_in_play_true_ignores_offtable", [Ball(0, Vec2(0, 0)), Ball(1, Vec2(-4, 0)), Ball(2, Vec2(4, 0), on_table=False)], False, True),
        ("check_in_play_false_includes_offtable", [Ball(0, Vec2(0, 0)), Ball(1, Vec2(-4, 0)), Ball(2, Vec2(4, 0), on_table=False)], False, False),
    ]
    max_err = 0.0
    for label, balls, obey_respot, check_in_play in cases:
        ptrs = emu.setup_scene(balls, table)
        native_pt = emu.call_find_best_fit(ptrs[0], obey_respot=obey_respot, check_in_play=check_in_play)
        py_pt = find_best_fit(
            balls[0].pos,
            obey_respot_bounds=obey_respot,
            all_balls=balls,
            table=table,
            excluded_numbers=(0,),
            check_in_play=check_in_play,
            force_native_candidates_only=True,
        )
        err = (native_pt - py_pt).norm()
        max_err = max(max_err, err)
        assert err < 1e-9, f"findBestFit mismatch on {label}: native={native_pt} py={py_pt} err={err}"
    print(f"[PASS] findBestFit       (0x036bf014): {len(cases)}/{len(cases)} exact ARM64 Unicorn matches (max err = {max_err:.2e} cm)")


def verify_impulses(emu: NativePhysicsEmulator, table: TableSpec) -> None:
    r = table.ball_radius
    # BallBallImpulse cases
    bb_cases = [
        (Vec2(0, 0), Vec2(100, 0), Vec2(2 * r, 0), Vec2(0, 0)),
        (Vec2(0, 0), Vec2(150, 40), Vec2(2 * r, 0), Vec2(0, 0)),
        (Vec2(0, 0), Vec2(200, 0), Vec2(r * math.sqrt(3), r), Vec2(0, 0)),
        (Vec2(0, 0), Vec2(120, -60), Vec2(r * math.sqrt(2), r * math.sqrt(2)), Vec2(-30, 10)),
        (Vec2(10, -5), Vec2(-80, 90), Vec2(10 - r, -5 + r * math.sqrt(3)), Vec2(20, -15)),
    ]
    max_bb_err = 0.0
    for pa, va, pb, vb in bb_cases:
        balls = [Ball(0, pa, va), Ball(1, pb, vb)]
        ptrs = emu.setup_scene(balls, table)
        n_va, n_vb = emu.call_ball_ball_impulse(ptrs[0], ptrs[1])
        p_va, p_vb = ball_ball_impulse(pa, va, pb, vb, restitution=table.restitution_ball)
        err = max((n_va - p_va).norm(), (n_vb - p_vb).norm())
        max_bb_err = max(max_bb_err, err)
        assert err < 1e-11, f"BallBallImpulse mismatch: native=({n_va},{n_vb}) py=({p_va},{p_vb})"
    print(f"[PASS] BallBallImpulse   (0x02cbd058): {len(bb_cases)}/{len(bb_cases)} matches (e_ball=1.0, max err = {max_bb_err:.2e} cm/s)")

    # BallCushionImpulse cases
    bc_cases = [
        (Vec2(0.0, 100.0), 0.0, 0.0),
        (Vec2(100.0, 100.0), 0.0, 0.0),
        (Vec2(200.0, 50.0), 0.0, 0.0),
        (Vec2(50.0, 200.0), 0.0, 0.0),
        (Vec2(100.0, 100.0), 10.0, 0.0),
        (Vec2(120.0, -70.0), -5.0, math.pi * 0.5),
    ]
    max_bc_err = 0.0
    for vel, sz, ang in bc_cases:
        balls = [Ball(0, Vec2(0, 0), vel, spin_z=sz)]
        ptrs = emu.setup_scene(balls, table)
        n_v, n_sz = emu.call_ball_cushion_impulse(ptrs[0], ang)
        p_v, p_sz = ball_cushion_impulse(vel, sz, ang, r, table.restitution_cushion, table.mu_slide)
        err = max((n_v - p_v).norm(), abs(n_sz - p_sz))
        max_bc_err = max(max_bc_err, err)
        assert err < 1e-11, f"BallCushionImpulse mismatch: native=({n_v},{n_sz}) py=({p_v},{p_sz})"
    print(f"[PASS] BallCushionImpulse(0x02cbd304): {len(bc_cases)}/{len(bc_cases)} matches (e_cush=0.804, max err = {max_bc_err:.2e})")


def benchmark_aim_latency(table: TableSpec) -> None:
    # Realistic 16-ball mid-game layout (cue + 7 solids + 7 stripes + 8-ball)
    balls = [
        Ball(0, Vec2(-55.0, -10.0), classification=0),
        Ball(1, Vec2(65.0, 32.0), classification=1),
        Ball(2, Vec2(20.0, -40.0), classification=1),
        Ball(3, Vec2(-95.0, 38.0), classification=1),
        Ball(4, Vec2(85.0, -35.0), classification=1),
        Ball(5, Vec2(-15.0, 44.0), classification=1),
        Ball(6, Vec2(100.0, 12.0), classification=1),
        Ball(7, Vec2(-30.0, -42.0), classification=1),
        Ball(8, Vec2(5.0, 5.0), classification=3),
        Ball(9, Vec2(-80.0, -25.0), classification=2),
        Ball(10, Vec2(40.0, 18.0), classification=2),
        Ball(11, Vec2(55.0, -12.0), classification=2),
        Ball(12, Vec2(-20.0, 15.0), classification=2),
        Ball(13, Vec2(95.0, 45.0), classification=2),
        Ball(14, Vec2(-70.0, 20.0), classification=2),
        Ball(15, Vec2(35.0, -48.0), classification=2),
    ]
    times_ms: List[float] = []
    shots = []
    for _ in range(10):
        t0 = time.perf_counter()
        shots = plan_best_shots(balls, legal_targets=[1, 2, 3, 4, 5, 6, 7], table=table, include_banks=True, top_k=5)
        times_ms.append((time.perf_counter() - t0) * 1000.0)
    med = statistics.median(times_ms)
    p95 = max(times_ms)
    assert len(shots) >= 1, "expected at least one verified shot on 16-ball table"
    assert med < 50.0, f"aim planner too slow: median {med:.2f} ms (budget < 50 ms)"
    print(
        f"[PASS] Aim latency (16-ball table, 10 runs): median={med:.2f} ms, max={p95:.2f} ms, "
        f"found {len(shots)} shots (top: #{shots[0].target_ball} -> pocket {shots[0].pocket_index}, "
        f"power={shots[0].power_norm:.2f}, score={shots[0].score:.1f})"
    )


def verify_friction_and_3d_spin(emu: NativePhysicsEmulator, table: TableSpec) -> None:
    # 1. Differential check of native FrictionProperties init (0x02e46a8c)
    test_sets = [(0.2, 0.0111, 0.025), (0.12, 0.004, 0.015), (0.35, 0.03, 0.05)]
    max_err = 0.0
    for ms, mr, msp in test_sets:
        native = emu.call_friction_properties_init(ms, mr, msp)
        fs = FrictionSpec(mu_slide=ms, mu_roll=mr, mu_spin=msp, gravity=table.gravity)
        py_vals = (
            fs.mu_slide,
            fs.mu_roll,
            fs.mu_spin,
            fs.time_of_equilibrium_factor,
            fs.velocity_reduction_sliding,
            fs.velocity_reduction_rolling,
            fs.delta_spin_factor,
        )
        for nv, pv in zip(native, py_vals):
            err = abs(nv - pv)
            max_err = max(max_err, err)
            assert err < 1e-12, f"FrictionProperties mismatch: native={nv} py={pv}"
    print(f"[PASS] FrictionProperties(0x02e46a8c): {len(test_sets) * 7}/{len(test_sets) * 7} exact ARM64 Unicorn matches (max err = {max_err:.2e})")

    # 2. 3D spin behavior checks: stun vs topspin (follow) vs backspin (draw) vs elevated swerve
    head_on = [Ball(0, Vec2(-40.0, 0.0), classification=0), Ball(1, Vec2(0.0, 0.0), classification=1)]
    sim_stun = simulate_shot(head_on, 0.0, 0.16, table, spin_input=CueSpinInput(top_back=0.0), max_time=1.5)
    sim_top = simulate_shot(head_on, 0.0, 0.16, table, spin_input=CueSpinInput(top_back=0.85), max_time=1.5)
    sim_back = simulate_shot(head_on, 0.0, 0.16, table, spin_input=CueSpinInput(top_back=-0.85), max_time=1.5)
    x_stun = sim_stun.final_balls[0].pos.x
    x_top = sim_top.final_balls[0].pos.x
    x_back = sim_back.final_balls[0].pos.x
    assert x_top > x_stun + 10.0, f"expected topspin follow: top={x_top:.2f} vs stun={x_stun:.2f}"
    assert x_back < x_stun - 10.0, f"expected backspin draw: back={x_back:.2f} vs stun={x_stun:.2f}"

    solo = [Ball(0, Vec2(-80.0, 0.0), classification=0)]
    sim_swerve = simulate_shot(
        solo,
        0.0,
        0.25,
        table,
        spin_input=CueSpinInput(top_back=-0.2, side=1.0, elevation_rad=math.radians(35.0)),
    )
    y_swerve = sim_swerve.final_balls[0].pos.y
    assert abs(y_swerve) > 1.5, f"expected lateral swerve deflection, got y={y_swerve:.3f}"

    # 3. CustomPhysicsLoader rectangular & circular PhysicsArea overrides
    ice_table = CustomPhysicsLoader.from_dict(
        {
            "physics_areas": [
                {"name": "ice_strip", "shape": "rect", "x_min": -100, "x_max": 100, "y_min": -30, "y_max": 30, "mu_roll": 0.0025},
            ]
        },
        base=table,
    )
    mud_table = CustomPhysicsLoader.from_dict(
        {
            "physics_areas": [
                {"name": "mud_circle", "shape": "circle", "cx": -40, "cy": 0, "radius": 60, "mu_roll": 0.045},
            ]
        },
        base=table,
    )
    x_std = simulate_shot(solo, 0.0, 0.06, table, use_3d_spin=True).final_balls[0].pos.x
    x_ice = simulate_shot(solo, 0.0, 0.06, ice_table).final_balls[0].pos.x
    x_mud = simulate_shot(solo, 0.0, 0.06, mud_table).final_balls[0].pos.x
    assert x_ice > x_std + 10.0 and x_mud < x_std - 10.0, f"area friction failed: mud={x_mud:.1f} std={x_std:.1f} ice={x_ice:.1f}"
    print(
        f"[PASS] 3D spin & CustomPhysicsLoader: draw={x_back:.1f} < stun={x_stun:.1f} < follow={x_top:.1f} cm, "
        f"swerve_dy={y_swerve:+.2f} cm, area_roll mud={x_mud:.1f} < std={x_std:.1f} < ice={x_ice:.1f} cm"
    )


def verify_autoqueue_timings() -> None:
    sched = DiverseAutoQueueScheduler(AutoQueueProfile(tables_8ball_mask=63, max_table_8ball=3), seed=2026)
    outcomes = [True, False, True, True, False, False, False, True, True, True, True, False] * 17
    decisions = [sched.next_decision(coin_balance_millions=0.9, last_won=w) for w in outcomes[:200]]
    delays = [d.delay_sec for d in decisions]
    tiers = {d.selected_tier for d in decisions}
    mn, mx, mean_d, med_d = min(delays), max(delays), statistics.mean(delays), statistics.median(delays)
    assert mn >= 35.0 and mx <= 120.0, f"AutoQueue delay out of [35, 120]s: [{mn}, {mx}]"
    assert 45.0 <= mean_d <= 85.0, f"AutoQueue mean delay unexpected: {mean_d:.2f}s"
    assert len(tiers) >= 3, f"expected >= 3 distinct tiers, got {tiers}"
    print(
        f"[PASS] AutoQueue timing (200 matches): min={mn:.1f}s, median={med_d:.1f}s, mean={mean_d:.1f}s, "
        f"max={mx:.1f}s (strictly within 35-120s), tiers={sorted(tiers)}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Calibrate and verify smarter_aim physics via Unicorn ARM64.")
    parser.add_argument(
        "--so",
        type=Path,
        default=THIS_DIR.parent / "research" / "unpacked" / "lib" / "libgame_dump.so",
        help="Path to unpacked libgame_dump.so",
    )
    args = parser.parse_args()
    if not args.so.exists():
        print(f"[FAIL] Missing game binary: {args.so}", file=sys.stderr)
        return 1

    table = TableSpec()
    t0 = time.perf_counter()
    emu = NativePhysicsEmulator(args.so)
    init_ms = (time.perf_counter() - t0) * 1000.0
    print(f"[INFO] Loaded {args.so.name} into ARM64 Unicorn in {init_ms:.1f} ms")

    verify_constants(emu, table)
    verify_can_ball_reach_point(emu, table)
    verify_can_ball_hit_ball(emu, table)
    verify_find_best_fit(emu, table)
    verify_impulses(emu, table)
    verify_friction_and_3d_spin(emu, table)
    benchmark_aim_latency(table)
    verify_autoqueue_timings()
    print("ALL CALIBRATION & VERIFICATION CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
