#!/usr/bin/env python3
"""Read file-backed target stream bytes, without interpreting runtime/JNI values."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import struct
import zipfile
from elftools.elf.elffile import ELFFile

APK = Path('C:/Users/acera/Downloads/king-mc-3.6.8.apk')
assert sha256(APK.read_bytes()).hexdigest() == 'e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd'
with zipfile.ZipFile(APK) as z:
    raw = z.read('lib/arm64-v8a/libcrashlytics-tranpoline.so')
assert sha256(raw).hexdigest() == '155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0'
elf = ELFFile(BytesIO(raw))
segments = [p for p in elf.iter_segments() if p.header.p_type == 'PT_LOAD']
offset = next(p.header.p_offset + 0xAD0E6 - p.header.p_vaddr
              for p in segments if p.header.p_vaddr <= 0xAD0E6 and
              0xAD0E6 + 942 <= p.header.p_vaddr + p.header.p_filesz)
stream = raw[offset:offset+942]
values = struct.unpack('<471H', stream)
for index in range(0, 20, 2):
    print(f'code_units[{index:3d}] payload=0x{values[index]:04x}; following=0x{values[index+1]:04x}')
print('STREAM_HASH', sha256(stream).hexdigest())
