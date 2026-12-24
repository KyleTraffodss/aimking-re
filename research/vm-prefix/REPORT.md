# Bounded NMM prefix: unit 3 and resolver-3 cache boundary

## Result

Conditioned on the accepted predecessor model with explicitly synthetic
non-null class and allocation results, stream unit 3 (`0x0107`) dispatches to
RVA `0x1286d4`. It writes the full 64-bit value zero to `regs[1]`, clears
`reg_flags[1]`, does not invoke the old-register release path because the old
flag is zero, and advances the VM byte pointer from RVA `0x91d20` to `0x91d22`.

Unit 4 (`0x109c`) then dispatches to RVA `0x12c880`. Before changing VM
registers, its target instructions consume units 5 and 6 as operand data:

- unit 5 at RVA/file offset `0x91d24` is `0x06c5` and becomes `w1`;
- unit 6 at RVA/file offset `0x91d26` is `0x0003` and becomes `w22`;
- the handler sets `w2 = 1` and passes `x0 = x19` to resolver slot
  `0x152ee0`, filed at offset `0x151ee0`, whose `R_AARCH64_RELATIVE` addend is
  resolver RVA `0x127eec`.

The deterministic execution stops **before** the resolver's first unavailable
runtime-state read at RVA `0x127f1c`:

```text
0x127f08: adrp   x25, #0x171000
0x127f0c: add    x25, x25, #0x2a8
0x127f10: mov    w8, #0x18
0x127f14: umaddl x20, w1, w8, x25
0x127f18: mov    x24, x20
0x127f1c: ldr    x8, [x24, #0x10]!    # not executed
0x127f20: cbnz   x8, #0x12806c         # not executed
```

With `w1 = 0x06c5`, the cache entry base is
`0x1712a8 + 0x06c5 * 0x18 = 0x17b520`, and the eight-byte field at `+0x10` is
RVA `0x17b530`. That field lies in a `PT_LOAD` segment's `p_memsz - p_filesz`
zero-fill region, beyond file-backed data. Its live value is therefore
**UNKNOWN**, not an inferred zero. Neither cache-hit nor cache-miss behavior is
claimed as a runtime fact.

This is a small verified prefix, not an original Dalvik body recovery, generic
opcode assignment, complete unit-4 proof, or full-stream devirtualizer.

## Address and input provenance

An **RVA** here is the ELF link-time virtual address. A **file offset** is an
offset in the uncompressed `lib/arm64-v8a/libcrashlytics-tranpoline.so` ZIP
member, independently mapped through `PT_LOAD`. No runtime virtual address was
observed. Unicorn uses a modeled load base of zero. Relocated entries below are
static RELA addend proofs; the Android linker was not executed.

The code and stream in this checkpoint are in the first load segment, whose
file offset and RVA are both zero-based, so their listed file offsets equal
their RVAs. Dispatch and resolver slots in the second load segment do not share
that identity. For example, unit 4's dispatch slot is RVA `0x1533d8`, file
offset `0x1523d8`, not `0x1533d8` in the ELF file.

Verified inputs and accepted predecessor evidence:

```text
APK path:
C:\Users\acera\Downloads\king-mc-3.6.8.apk
APK SHA-256:
e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd

ZIP member:
lib/arm64-v8a/libcrashlytics-tranpoline.so
ELF length: 1403544 bytes
ELF SHA-256:
155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0
ZIP member CRC-32: 0x9f593794

56-byte stream: RVA/file offset 0x91d1a through [0x91d1a,0x91d52)
Stream SHA-256:
7a61a023876d6ee6ad2bf0ba9601c37b8bc911e9476f2121fe25ed03984c074c
Stream bytes:
07207200850207019c10c5060300d203b50300010713b5040003b1038e009a30c3013200d203503426026c04050032032602bf020703b303

Accepted parent checkpoint:
d4626e55ee1cee393e6cdc2a65321105a0f74457
accepted research/vm-entry-path/entry-static.json SHA-256:
fa100117d650bb4623646da5a58a1876850fbdd8b5f33ed8a792c65a53fce4d4
accepted research/vm-entry-path/entry-emulation.json SHA-256:
9e54b7e2ca78352a352e2b809c7e4bda3394187bddb067550e3f9034b1da3fbc
```

`analyze_prefix.py` checks those accepted hashes and independently matches the
accepted unit-3 prediction against this APK extraction. The allocation pointer
used below is always an explicit emulator sentinel, never a claimed ART/JNI
allocation.

## Unit 3: actual handler effects on the modeled-success path

Low byte `0x07` selects dispatch slot RVA `0x152f30`, file offset `0x151f30`.
Its raw file qword is zero; its `R_AARCH64_RELATIVE` addend is handler RVA
`0x1286d4`, also file offset `0x1286d4`.

```text
0x1286d4: ubfx x21, x23, #8, #4
0x1286d8: ldrb w8, [x20, x21]
0x1286dc: cbz  w8, #0x1286f0
0x1286f0: sbfx w8, w23, #0xc, #4
0x1286f4: mov  w8, w8
0x128470: str  x8, [x28, x21, lsl #3]
0x128474: strb wzr, [x20, x21]
0x128478: ldrh w23, [x27, #2]!
```

For `0x0107`, bits 11:8 select index 1 and the signed four-bit high field is 0.
The wrapper's initial `regs[1]` and `reg_flags[1]` are zero, no earlier prefix
unit changes them, and the non-zero-flag release path at `0x1286e0..0x1286ec`
is not entered. `mov w8,w8` leaves the full stored `x8` equal to zero. The
shared `ldrh [x27,#2]!` advances exactly two bytes and fetches unit 4.

At entry to unit 3 in the modeled-success case, `regs[0]` is the synthetic
array sentinel and `reg_flags[0] = 1`. Unit 3 preserves those values and all
other VM registers/flags. At its completion:

```text
x27 = 0x91d22
w23 = 0x109c
regs[1] = 0x0000000000000000
reg_flags[1] = 0
```

The evidence files call this `unit3_completed` only in the explicitly synthetic
success case. The fail-closed and null predecessor cases do not reach unit 3.

## Unit 4 through the exact external-state boundary

Unit 4 low byte `0x9c` selects dispatch slot RVA `0x1533d8`, file offset
`0x1523d8`, with raw qword zero and `R_AARCH64_RELATIVE` addend `0x12c880`.
The real target prologue is:

```text
0x12c880: str  wzr, [sp, #0x3c]
0x12c884: ldr  x8, [sp, #0x48]
0x12c888: ldrh w1, [x27, #2]
0x12c88c: ldrh w22, [x27, #4]
0x12c890: mov  w2, #1
0x12c894: ldr  x8, [x8, #0x18]
0x12c898: mov  x0, x19
0x12c89c: blr  x8
```

At entry to resolver RVA `0x127eec`, `x27` still denotes unit 4 at `0x91d22`,
`w1 = 0x06c5`, `w2 = 1`, `w22 = 3`, and the link register is `0x12c8a0`.
Unit 4 does not set `x3`; it is not presented as a resolver argument.

The cache at `0x17b530` lies in the third `PT_LOAD` segment:

```text
segment file offset = 0x156198
segment RVA         = 0x158198
p_filesz            = 0x60
p_memsz             = 0x25858
file-backed end RVA = 0x1581f8
memory end RVA      = 0x17d9f0
```

Thus the cache has a memory mapping but **no file offset**. Fresh-image zero
fill is not proof of the live value after initialization or earlier resolver
calls. The emulator stops before the read, and its memory trace independently
confirms that no read of this field occurred.

Statically, a non-zero field would select RVA `0x12806c`; a zero field would
continue at RVA `0x127f24`. Neither alternative is selected by this checkpoint.
The miss-only metadata address would be `0x8ebb4`, with file-backed bytes
`1a0200003a0600006600000085000000`. The first miss-path external call is at
`0x127f70` through native JNIEnv vtable offset `+0x30` (standard ABI name
`FindClass`, identification only). That path was neither chosen nor emulated.

Consequently, resolver return, post-return array-signature content, unit-4 PC
advance, and the next dispatched unit remain unknown. The null test at
`0x12c8a0` and non-null `[x0+8]` load at `0x12c8a4` did not execute. Array
content was not fabricated.

## Four-case execution evidence

All cases begin with the accepted real target entry path. Only the named class,
allocation, and cleanup returns are synthetic. Resolver 3's cache and return
are never modeled.

| Case | Executed target instructions | Exact boundary |
|---|---:|---|
| `stop_at_class_resolution` | 71 | Fail closed at `0x127da4`; VM pointer `0x91d1c`; no unit 3 |
| `synthetic_success` | 137 | Unit 3 completed; stop at PC `0x127f1c` before cache load; VM pointer `0x91d22`, `w23=0x109c`, `regs[1]=0`, flag 1 clear |
| `synthetic_null_class` | 72 | Stop before common block `0x12acec`; no unit 3 |
| `synthetic_null_allocation` | 91 | Stop before common block `0x12acec`; no unit 3 |

The success case's final `regs[0] = 0x317000` is only `ARRAY_SENTINEL` in the
scratch address space. `regs[2..4]` remain their labeled synthetic stand-ins
and were not read. The boundary instruction `0x127f1c` is deliberately absent
from `control_flow_trace`, which records executed target instructions only;
its address and pre-execution state are in the explicit stop event and
`final_state`.

## Unresolved raw suffix

Units 7 through 27 were not dispatched or otherwise consumed by this proof.
The following values are raw stream records only, not opcode semantics. For
each row, file offset equals RVA.

```text
index  RVA/file offset  raw LE bytes  encoded
7      0x91d28          d203          0x03d2
8      0x91d2a          b503          0x03b5
9      0x91d2c          0001          0x0100
10     0x91d2e          0713          0x1307
11     0x91d30          b504          0x04b5
12     0x91d32          0003          0x0300
13     0x91d34          b103          0x03b1
14     0x91d36          8e00          0x008e
15     0x91d38          9a30          0x309a
16     0x91d3a          c301          0x01c3
17     0x91d3c          3200          0x0032
18     0x91d3e          d203          0x03d2
19     0x91d40          5034          0x3450
20     0x91d42          2602          0x0226
21     0x91d44          6c04          0x046c
22     0x91d46          0500          0x0005
23     0x91d48          3203          0x0332
24     0x91d4a          2602          0x0226
25     0x91d4c          bf02          0x02bf
26     0x91d4e          0703          0x0307
27     0x91d50          b303          0x03b3
```

Unit 27 is not claimed reached or executed as the previously characterized
terminal. Unit 4 itself is incomplete.

## Exact next technical boundary

The first missing datum is the actual eight-byte value that instruction
`0x127f1c` would load from cache field RVA `0x17b530` for index `0x06c5`. If it
is non-zero, the referenced entry content is also needed to follow the
post-return consumer; if it is zero, the miss path reaches the static metadata
lookup and external call at `0x127f70`. The official ELF contains no file bytes
for this cache field, so an APK-only proof cannot select either branch. No
resolver-3 return is supplied, and no statement about real array/method/signature
contents follows from this checkpoint.

## Evidence paths, commands, and exits

From workspace root `C:\Users\acera\Downloads\Projects\aim-aim`:

```text
$env:PYTHONDONTWRITEBYTECODE='1'
python research/vm-prefix/analyze_prefix.py
# exit 0; PREFIX_STATIC_ASSERTIONS_PASSED True

python research/vm-prefix/emulate_prefix.py
# exit 0; PREFIX_EMULATION_ASSERTIONS_PASSED True

python research/vm-prefix/validate_evidence.py
# exit 0; PREFIX_EVIDENCE_VALIDATION_PASSED True
```

The aggregate validator actually reran the analyzer and emulator and recorded
both exit codes in `research/vm-prefix/validation-record.json`. Final checks:

- 164 statically decoded instruction instances matched original APK ELF bytes;
- 371 emulated target-instruction instances across four cases matched bytes;
- all three new dispatch/resolver relocation slots and target mappings matched;
- all three `PT_LOAD` mappings and the cache's file-unbacked status matched;
- all 21 unresolved raw suffix positions and values matched;
- no cache read, resolver-3 return, or post-return consumer executed;
- every external class/allocation/cleanup result remained fail-closed or
  explicitly synthetic.

JSON records and their important positions:

- `research/vm-prefix/prefix-static.json`: `unit3`;
  `unit4_to_boundary.first_missing_runtime_state`; `relocation_checks`;
  `pt_load_segments`; `subsequent_raw_units_unresolved[]`; `decoded_ranges[]`.
- `research/vm-prefix/prefix-emulation.json`: `cases[].final_state`;
  `cases[].events`; `cases[].control_flow_trace`; `cases[].memory_reads`;
  explicit per-case model flags.
- `research/vm-prefix/validation-record.json`: actual child `commands`,
  `checks`, `tool_versions`, `artifact_sha256`, and JSON evidence paths.

Additional disassembly is in `prefix-handlers-aarch64.txt`; command output is in
`validation.log`; final file hashes are in `SHA256SUMS.txt`. Tool versions are
Python 3.14.7, Capstone 5.0.7, pyelftools 0.33, and Unicorn 2.1.4. An initial
emulator-recorder run returned exit 1 for a duplicate `pc_rva` event keyword;
that Python recorder bug was fixed before the successful final runs above. No
target instruction or claimed boundary changed during that fix.

## Status

1. **Files written or changed:** only child artifacts under
   `research/vm-prefix/`: `analyze_prefix.py`, `emulate_prefix.py`,
   `validate_evidence.py`, `REPORT.md`, the two prefix JSON files, AArch64 text,
   validation log/record, and `SHA256SUMS.txt`. No production, APK, `NOTES.md`,
   `MEMORY.md`, accepted entry artifact, Git, or release file was changed.
   The parent-added `verify_parent.py` was not modified or counted as child
   validation.
2. **Build:** not built; these are Python analysis tools. Exact execution
   commands and exits are above.
3. **Isolated checks:** four bounded Unicorn cases and the aggregate static,
   relocation, mapping, byte, record-position, and model-boundary validator
   passed as recorded above.
4. **Real game build:** not verified in-game or under Android/JNI. No ADB,
   device, application, or game was used. The synthetic predecessor is not a
   runtime observation, and original Java/Dalvik recovery remains unclaimed.
