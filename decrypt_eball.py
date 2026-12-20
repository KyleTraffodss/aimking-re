#!/usr/bin/env python3
"""Decode the AimKing `eball_nativedata` preference blob.

The value stored in SharedPreferences is a double-Base64 string:
  376 ASCII chars -> 280 ASCII chars -> 208 raw bytes (13 x 16-byte blocks).

Verified static trace:
  - I1IiI1l/lI1I1I1->OOO00oo00oO(String,String)V (IMP 0x106cfc, bc 0x647e4)
    and LiLl1LILl(String,String)String (IMP 0x106f28, bc 0x648b0) in
    lib/libcrashlytics-tranpoline.so are pure SharedPreferences wrappers
    with no encryption.
  - BallDataNative.setUnuseData(Context,String,String)I (0x166590 in
    lib/libcrashlytics.so) calls 0x6b7350, which in this build is patched
    (b #0x87e100) to bypass decoding and memcpy pre-decoded offsets from
    0x87f040. The original unpatched decoder at 0x6b7354 enters a custom
    native VM at 0x688c90 (bytecode at 0x6b73c0).
  - Inner cipher/key for the 208-byte payload is therefore STILL UNKNOWN
    statically (gated behind the 0x688c90 native VM). This script decodes
    the two verified Base64 layers and inspects the 208-byte payload.

Usage:
  python decrypt_eball.py --default            # bundled default from smali
  python decrypt_eball.py --string <b64>       # a value from SharedPreferences
  python decrypt_eball.py --file <path>        # raw 208-byte file
  python decrypt_eball.py --hex <hex>          # raw 208-byte hex
"""
import argparse
import base64
import hashlib
import math
import os
import sys

SMALI_CANDIDATES = [
    "smali/WelcomeActivity.smali",
    "v5work/smali2/com/hj/assistpro/activity/WelcomeActivity.smali",
]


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


def shannon_entropy(data):
    if not data:
        return 0.0
    counts = [0] * 256
    for b in data:
        counts[b] += 1
    n = len(data)
    return -sum((c / n) * math.log2(c / n) for c in counts if c)


def decode_string(s):
    b1 = base64.b64decode(s, validate=True)
    b2 = base64.b64decode(b1, validate=True)
    return b1, b2


def print_payload(b2):
    print(f"raw bytes  : {len(b2)} (16*{len(b2)//16}+{len(b2)%16})")
    print(f"sha256     : {hashlib.sha256(b2).hexdigest()}")
    print(f"entropy    : {shannon_entropy(b2):.4f} bits/byte")
    print(f"hex        : {b2.hex()}")
    print("16B blocks :")
    for off in range(0, len(b2), 16):
        print(f"  +{off:03x}: {b2[off:off+16].hex()}")
    print("inner      : UNKNOWN (original decoder at libcrashlytics.so 0x6b7354 -> VMP 0x688c90)")


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--default", action="store_true")
    g.add_argument("--string")
    g.add_argument("--file")
    g.add_argument("--hex")
    a = ap.parse_args()

    if a.default:
        s = bundled_default()
        b1, b2 = decode_string(s)
        print(f"string len : {len(s)}")
        print(f"layer 1    : {len(b1)} chars")
        print_payload(b2)
    elif a.string:
        b1, b2 = decode_string(a.string)
        print(f"layer 1    : {len(b1)} chars")
        print_payload(b2)
    elif a.file:
        b2 = open(a.file, "rb").read()
        print_payload(b2)
    else:
        b2 = bytes.fromhex(a.hex)
        print_payload(b2)


if __name__ == "__main__":
    main()
