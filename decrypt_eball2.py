#!/usr/bin/env python3
"""Inspect the AimKing `eball_nativedata` 208-byte blob and dump the decoded
`BallOffsets` structure from `lib/libcrashlytics.so`.

Verified via ARM64 Unicorn emulation of the unpatched `0x6b7354` entry point:
  - `eball_nativedata` (376 ASCII chars -> 280 chars -> 208 raw bytes) is NOT
    decrypted locally by `libcrashlytics.so`.
  - Unpatched `0x6b7354` (inside the `.mytext` VM at `0x688c90`) stores `s2`
    verbatim at `[BallOffsets + 0x1858]` and builds an HTTPS POST request to
    `https://dashapi.vmpmia.com/main` with:
      a=<eball_nativedata>
      b=0_64bit
      d=368
      e=<24-hex prefix of derived SHA-256>
      n=<32-hex nonce>
    and spawns worker thread `0x1a4660` (`0x78d1f0`) to fetch the 6 KB
    `BallOffsets` payload from the server.
  - Because `eball_nativedata` is a server-side opaque token (`a=`), there is
    no client-side decryption key/algorithm for its inner 208 bytes.
  - The `AimKing-3.6.8-r372` build patches `0x6b7350` (`b #0x87e100`) to skip
    the network call and copy the already-decoded `BallOffsets` structure
    (6,114 bytes) from `0x87f040` (`0x308` bytes -> `[obj+0x40]`) and
    `0x87f378` (`0x14da` bytes -> `[obj+0x378]`).

Usage:
  python decrypt_eball2.py --default                  # inspect bundled 208-byte blob
  python decrypt_eball2.py --default --dump-offsets   # also dump decoded BallOffsets
  python decrypt_eball2.py --dump-offsets             # dump decoded BallOffsets only
  python decrypt_eball2.py --string <b64>             # inspect custom double-Base64 string
  python decrypt_eball2.py --file <path>              # inspect raw 208-byte file
  python decrypt_eball2.py --hex <hex>                # inspect raw 208-byte hex
"""
import argparse
import base64
import hashlib
import math
import os
import re
import struct
import sys

SMALI_CANDIDATES = [
    "smali/WelcomeActivity.smali",
    "v5work/smali2/com/hj/assistpro/activity/WelcomeActivity.smali",
]
DEFAULT_SO = "lib/libcrashlytics.so"

OFFSETS_PART1_VA = 0x87F040
OFFSETS_PART1_SIZE = 0x308  # copied to [BallOffsets + 0x40]
OFFSETS_PART2_VA = 0x87F378
OFFSETS_PART2_SIZE = 0x14DA  # copied to [BallOffsets + 0x378]


def bundled_default():
    path = next((p for p in SMALI_CANDIDATES if os.path.isfile(p)), None)
    if path is None:
        sys.exit(f"WelcomeActivity.smali not found in {SMALI_CANDIDATES}")
    lines = open(path, encoding="utf-8").read().splitlines()
    for i, raw in enumerate(lines):
        if 'const-string v0, "eball_nativedata"' in raw:
            for nxt in lines[i : i + 25]:
                s = nxt.strip()
                if s.startswith('const-string v1, "') and s.endswith('"') and len(s) > 100:
                    return s[len('const-string v1, "') : -1]
    sys.exit(f"eball_nativedata bundled literal not found in {path}")


def shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = [0] * 256
    for b in data:
        counts[b] += 1
    n = len(data)
    return -sum((c / n) * math.log2(c / n) for c in counts if c)


def decode_double_b64(s: str):
    b1 = base64.b64decode(s, validate=True)
    b2 = base64.b64decode(b1, validate=True)
    return b1, b2


def print_blob_info(b2: bytes):
    print("=== eball_nativedata (208-byte server token `a=`) ===")
    print(f"  raw bytes : {len(b2)} (16*{len(b2)//16}+{len(b2)%16})")
    print(f"  sha256    : {hashlib.sha256(b2).hexdigest()}")
    print(f"  entropy   : {shannon_entropy(b2):.4f} bits/byte")
    print(f"  role      : opaque POST token (`a=...`) sent verbatim to https://dashapi.vmpmia.com/main")
    print(f"  inner     : server-side only (not decrypted by libcrashlytics.so)")
    print("  16B blocks:")
    for off in range(0, len(b2), 16):
        print(f"    +{off:03x}: {b2[off:off+16].hex()}")


def dump_ball_offsets(so_path: str):
    if not os.path.isfile(so_path):
        sys.exit(f"Shared library not found: {so_path}")
    raw = open(so_path, "rb").read()
    part1 = raw[OFFSETS_PART1_VA : OFFSETS_PART1_VA + OFFSETS_PART1_SIZE]
    part2 = raw[OFFSETS_PART2_VA : OFFSETS_PART2_VA + OFFSETS_PART2_SIZE]

    print(f"\n=== Decoded BallOffsets from {so_path} (patch 0x87e100) ===")
    print(f"  Part 1: file {OFFSETS_PART1_VA:#x}..{OFFSETS_PART1_VA+OFFSETS_PART1_SIZE:#x} ({len(part1)} B -> [obj+0x040..+0x348])")
    nz_qwords = []
    for off in range(0, len(part1), 8):
        val = struct.unpack_from("<Q", part1, off)[0]
        if val != 0:
            nz_qwords.append((0x40 + off, val))
    print(f"  Non-zero 64-bit entries: {len(nz_qwords)} / {len(part1)//8}")
    for obj_off, val in nz_qwords:
        print(f"    +0x{obj_off:03x}: 0x{val:016x}")

    print(f"\n  Part 2: file {OFFSETS_PART2_VA:#x}..{OFFSETS_PART2_VA+OFFSETS_PART2_SIZE:#x} ({len(part2)} B -> [obj+0x378..+0x1852])")
    print("  Embedded strings (referenced by 0x87e100 into [obj+0x348/+0x358/+0x368]):")
    for m in re.finditer(rb"[\x20-\x7e]{4,}", part2):
        obj_off = 0x378 + m.start()
        print(f"    +0x{obj_off:04x}: {m.group().decode()!r}")


def main():
    ap = argparse.ArgumentParser(description="Inspect eball_nativedata and dump decoded BallOffsets")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--default", action="store_true", help="Decode bundled double-Base64 literal from WelcomeActivity.smali")
    g.add_argument("--string", help="Decode a double-Base64 SharedPreferences value")
    g.add_argument("--file", help="Inspect a raw 208-byte file")
    g.add_argument("--hex", help="Inspect raw 208-byte hex")
    ap.add_argument("--dump-offsets", action="store_true", help="Dump pre-decoded BallOffsets from lib/libcrashlytics.so")
    ap.add_argument("--so", default=DEFAULT_SO, help=f"Path to unpacked libcrashlytics.so (default: {DEFAULT_SO})")
    a = ap.parse_args()

    if not any([a.default, a.string, a.file, a.hex, a.dump_offsets]):
        ap.error("specify one of --default/--string/--file/--hex and/or --dump-offsets")

    if a.default:
        s = bundled_default()
        b1, b2 = decode_double_b64(s)
        print(f"double-b64 len: {len(s)} -> single-b64 len: {len(b1)}")
        print_blob_info(b2)
    elif a.string:
        b1, b2 = decode_double_b64(a.string)
        print(f"double-b64 len: {len(a.string)} -> single-b64 len: {len(b1)}")
        print_blob_info(b2)
    elif a.file:
        print_blob_info(open(a.file, "rb").read())
    elif a.hex:
        print_blob_info(bytes.fromhex(a.hex))

    if a.dump_offsets:
        dump_ball_offsets(a.so)


if __name__ == "__main__":
    main()
