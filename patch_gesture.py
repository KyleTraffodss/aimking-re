#!/usr/bin/env python3
"""Patch the AimKing gesture claim window (libcrashlytics.so).

nativeRealGestureReport (0x2a12a4) stores `now_seconds + 0.25` into the
gesture object at offset +0x98 (instruction at 0x2a10d4: `fmov d1, #0.25`).
nativeRealGestureClaim (0x2a16fc) then accepts the claim only while
`now_seconds <= [obj+0x98]` (i.e. within 0.25 s after the report).

This script copies libcrashlytics.so and replaces the 0.25 constant with a
larger window (default 1.0 s) so slower devices still pass the check.

Usage: python patch_gesture.py [--window 1.0] [--in PATH] [--out PATH]
"""
import argparse
import struct
import sys

# fmov d1, #imm8 encodings (0x1e601000 | imm8<<13 | 1)
WINDOWS = {
    0.25: 0x1e6a1001,
    0.375: 0x1e6b1001,
    0.5: 0x1e6c1001,
    0.75: 0x1e6d1001,
    1.0: 0x1e6e1001,
    1.5: 0x1e6f1001,
    2.0: 0x1e601001,
    3.0: 0x1e611001,
    4.0: 0x1e621001,
}
PATCH_OFF = 0x2a10d4
ORIG = 0x1e6a1001  # fmov d1, #0.25


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", type=float, default=1.0, choices=sorted(WINDOWS))
    ap.add_argument("--in", dest="src", default="ak/lib/arm64-v8a/libcrashlytics.so")
    ap.add_argument("--out", dest="dst", default="ak/lib/arm64-v8a/libcrashlytics_patched.so")
    a = ap.parse_args()

    data = bytearray(open(a.src, "rb").read())
    cur = struct.unpack_from("<I", data, PATCH_OFF)[0]
    if cur != ORIG:
        sys.exit(f"unexpected bytes at {PATCH_OFF:#x}: {cur:#010x} (expected {ORIG:#010x})")
    new = WINDOWS[a.window]
    struct.pack_into("<I", data, PATCH_OFF, new)
    open(a.dst, "wb").write(data)
    print(f"file offset : {PATCH_OFF:#x}")
    print(f"original    : {ORIG:#010x}  (fmov d1, #0.25)")
    print(f"new         : {new:#010x}  (fmov d1, #{a.window})")
    print(f"written     : {a.dst}")


if __name__ == "__main__":
    main()
