# VM entry path: bounded verified checkpoint

## Result

The actual entry unit `0x2007` dispatches by its **low byte `0x07`** to RVA
`0x1286d4`. On the validated initial entry it writes the full 64-bit value `2`
to `regs[0]`, clears `reg_flags[0]`, and advances the VM byte pointer by two.
The next encoded unit is `0x0072`, not a generic Dalvik mnemonic.

The following real handler at RVA `0x128bf0` reads the new `regs[0] == 2`,
consumes stream unit 2 (`0x0285`) as a **16-bit operand rather than a dispatched
instruction**, and statically resolves operand `0x0285` to
`[Ljava/lang/Object;`. Character `L` at descriptor byte 1 selects the class
resolution edge at RVA `0x128c40`. Actual class lookup and allocation returns
remain unknown because they depend on cache/JNI state not present in the ELF.

With explicitly synthetic non-null class and allocation returns, target
instructions store the full allocation result in `regs[0]`, set
`reg_flags[0] = 1`, advance four bytes from unit 1, and fetch unit 3
(`0x0107`). This is an emulator branch proof, **not observed Android/JNI/game
behavior**. No Dalvik opcode names, complete method body, or all-stream parse
is claimed.

## Exact entry facts

All RVAs below are ELF link-time virtual addresses. File offsets are offsets in
the uncompressed ZIP member and were mapped independently through `PT_LOAD`.
No runtime virtual address was observed.

The exact 56-byte stream is:

```text
07207200850207019c10c5060300d203b50300010713b5040003b1038e009a30c3013200d203503426026c04050032032602bf020703b303
```

It starts at RVA/file offset `0x91d1a`. Units 0, 1, and 2 are `07 20`, `72 00`,
and `85 02` in raw little-endian order. The dispatch table begins at RVA
`0x152ef8`, file offset `0x151ef8`; its on-disk pointer slots contain zero. Its
meaningful values are `R_AARCH64_RELATIVE` addends:

| Encoded unit | Selector | Slot RVA / file offset | Relocation addend = handler RVA |
|---|---:|---|---:|
| `0x2007` | low byte `0x07` | `0x152f30` / `0x151f30` | `0x1286d4` |
| `0x0072` | low byte `0x72` | `0x153288` / `0x152288` | `0x128bf0` |

The interpreter uses `x27` as a byte pointer, `ldrh` for units, `x28` for
8-byte vector registers, and `x20` for one-byte per-register flags. Dispatch
indexes the table with `encoded & 0xff`.

### First unit, actual initial path

Raw handler and shared continuation (`RVA: bytes instruction`):

```text
0x1286d4: f52e48d3  ubfx x21, x23, #8, #4
0x1286d8: 886a7538  ldrb w8, [x20, x21]
0x1286dc: a8000034  cbz w8, #0x1286f0
0x1286e0: 480340f9  ldr x8, [x26]          # nonzero-flag alternative only
0x1286e4: 817b75f8  ldr x1, [x28, x21, lsl #3]
0x1286e8: e00313aa  mov x0, x19
0x1286ec: 00013fd6  blr x8
0x1286f0: e83e0c13  sbfx w8, w23, #0xc, #4
0x1286f4: e803082a  mov w8, w8             # 32-bit zero-extension into x8
0x1286f8: 5effff17  b #0x128470
0x128470: 887b35f8  str x8, [x28, x21, lsl #3]
0x128474: 9f6a3538  strb wzr, [x20, x21]
0x128478: 772f4078  ldrh w23, [x27, #2]!
0x12847c: e81e4092  and x8, x23, #0xff
0x128480: 087b68f8  ldr x8, [x24, x8, lsl #3]
0x128484: 00011fd6  br x8
```

For `0x2007`, bits 11:8 select register/flag index 0 and `sbfx` extracts the
signed four-bit value `2`. The subsequent 32-bit move zero-extends it, and the
8-byte store writes exactly `0x0000000000000002`. The wrapper initialized
`regs[0] = 0` and `reg_flags[0] = 0`; therefore the optional old-register
callback at `0x1286e0..0x1286ec` is not taken. No existing `regs[2..4]` value
is consumed on this path. The PC becomes `0x91d1c`, where the next `ldrh`
loads `0x0072`.

The signed field extraction matters for alternative encodings: values with
the high nibble 8 through 15 would produce a zero-extended negative 32-bit
result, not an asserted positive immediate. Only the concrete `0x2007` case is
claimed here.

## One bounded reachable edge

The raw next handler establishes unit 2 as operand data:

```text
0x128bf0: e87e4cd3  ubfx x8, x23, #0xc, #0x14
0x128bf4: 985b68f8  ldr x24, [x28, w8, uxtw #3]
0x128bf8: d804f837  tbnz w24, #0x1f, #0x128c90
0x128c00: 61074079  ldrh w1, [x27, #2]    # reads operand 0x0285
0x128c04: e00313aa  mov x0, x19
0x128c08: 080140f9  ldr x8, [x8]
0x128c0c: 00013fd6  blr x8
```

Bits 12 upward of `0x0072` select source register 0. The first unit made its
value 2, so the bit-31 alternative is not selected. The indirect resolver at
RVA `0x127bd8` ignores its native `x0` argument in its own instructions and
uses `w1 = 0x0285` for these exact table lookups:

1. 32-bit entry at RVA/file offset `0x85418` is `0x3bc`.
2. Table address `0x81088 + 0x3bc * 4 = 0x81f78`; its 32-bit entry is `0x57f5`.
3. Result is `0x6c6f4 + 0x57f5 = 0x71ee9` (also the file offset there).
4. Bytes at `0x71ee9` are the NUL-terminated ASCII `[Ljava/lang/Object;`.
   Raw first 32 bytes:
   `5b4c6a6176612f6c616e672f4f626a6563743b005b4c6a6176612f6c616e672f`.

At `0x128c18..0x128c3c`, byte 1 is `L` (`0x4c`), yielding jump index 10. The
actual jump table is RVA/file offset `0xdbe06`, raw 26 bytes:

```text
181b1e212721212a2421002121212121212d2121212121213000
```

Entry 10 is `0x21`; the selected target is `0x128c40`. That edge passes the
original pointer plus one, RVA `0x71eea`, containing `Ljava/lang/Object;`, to
class resolver RVA `0x127da4` through resolver slot RVA `0x152ed8`.

The class resolver's target instructions first attempt a cache lookup. For
this `L` descriptor, a cache miss derives the NUL-terminated name
`java/lang/Object` and reaches the native JNIEnv vtable slot `+0x30`. A cached
nonzero result instead reaches vtable slot `+0xc8`. Cache contents, actual
JNIEnv function targets, and the class result are external state.

After a non-null class result, the target's wrapper at RVA `0x12f8b0` reaches
JNIEnv vtable offset `+0x560` (standard JNI ABI identification:
`NewObjectArray`, not an observed invocation) with:

```text
x0 = native JNIEnv pointer
w1 = 2 (the low 32 bits of the value produced by the first unit)
x2 = class resolver result
x3 = 0
```

The target then calls vtable slot `+0xb8` (standard ABI identification:
`DeleteLocalRef`) for class cleanup. A zero class result branches at
`0x128c50` to common block RVA `0x12acec`; a zero allocation result branches
at `0x128d18` to the same block. The common block was not reconstructed.

The non-null success continuation is exact:

```text
0x12856c: 28008052  mov w8, #1
0x128570: 987b35f8  str x24, [x28, x21, lsl #3]
0x128574: 886a3538  strb w8, [x20, x21]
0x129330: 774f4078  ldrh w23, [x27, #4]!
```

Because unit 1 started at `0x91d1c`, this advances to `0x91d20`, stream unit 3
(`0x0107`). Unit 2 was consumed by `[x27,#2]` and is not separately dispatched.
Its low byte `0x85` would select a different handler if reached independently,
but that is a different, unclaimed path. Unit 3 execution is outside this
checkpoint.

## Bounded emulation and validation

`emulate_entry.py` executes target bytes at zero load base after the actual
interpreter prologue, starting at RVA `0x128324`. Saved prologue/TLS state is
set separately. It applies ELF relative relocations and resolves only the
defined internal `getJNIWrapper` PLT relocation. It does not execute the
Android linker. Initial registers/flags match the wrapper; synthetic stand-ins
for native argument slots `regs[2..4]` were never read before the class
boundary, which the memory trace asserts.

| Case | Executed target instructions before boundary | Proven boundary/state |
|---|---:|---|
| Fail closed at class resolver | 71 | PC `0x127da4`, VM pointer `0x91d1c`, `regs[0]=2`, `reg_flags[0]=0`; no resolver return fabricated |
| Synthetic non-null class/allocation | 105 | Full result stored, flag 0 set to 1, VM pointer `0x91d20`, next unit `0x0107`; stops before its handler |
| Synthetic null class | 72 | Stops before common block `0x12acec`; block behavior unknown |
| Synthetic null allocation | 91 | Stops before common block `0x12acec`; block behavior unknown |

Every synthetic class, allocation, and cleanup return is explicitly marked
`runtime_observation: false`. The real resolver `0x127bd8`, handler bodies,
internal wrapper thunk, and continuation instructions execute; only the named
external results are intercepted. The null cases test branch selection, not
real failure behavior.

Commands from workspace root `C:\Users\acera\Downloads\Projects\aim-aim`:

```text
$env:PYTHONDONTWRITEBYTECODE='1'
python research/vm-entry-path/analyze_entry.py
# exit code 0; ENTRY_STATIC_ASSERTIONS_PASSED True

python research/vm-entry-path/emulate_entry.py
# exit code 0; ENTRY_EMULATION_ASSERTIONS_PASSED True

python research/vm-entry-path/validate_evidence.py
# exit code 0; FINAL_EVIDENCE_VALIDATION_PASSED True
```

The aggregate validator reran the first two commands (both recorded exit 0),
verified all four cases, matched **240 statically decoded instructions** and
**339 emulated target-instruction instances** byte-for-byte against the original
APK ELF, and checked both dispatch-slot file-offset/RVA pairs and relocations.
Parent review corrected one prose-only file-offset typo (`0x152288`, not
`0x151288`); no original target bytes or claim were changed. Tool versions: Python 3.14.7, Capstone 5.0.7, pyelftools 0.33, Unicorn
2.1.4. No compiler was needed for these Python analysis tools.

Development history is not a passing-test claim: an early inline decoder
returned exit 1 because pyelftools iteration supplied three fields; it was
replaced. The first run of the aggregate validator returned exit 1 because it
incorrectly compared the allocation call's class argument to its allocation
result. That assertion was corrected to compare against the explicit synthetic
class return; target outputs were unchanged, and the final validator passed as
reported above.

Input and tool SHA-256 values:

```text
APK:             e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd
ELF:             155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0
56-byte stream:  7a61a023876d6ee6ad2bf0ba9601c37b8bc911e9476f2121fe25ed03984c074c
analyze_entry.py:e49b7eeb2d4fa5b8b53727283097df54ed0266442477ff11e2a6406f6cacb486
emulate_entry.py:5efc8051f9ced76bdfbad62cac398b16bb6a8282f183919252fdb1d1deb1054f
validate_evidence.py:a2a74851ec67342d4f2a2e705ebd34ff522810d9b13b9d4bae20375ce13041be
```

`SHA256SUMS.txt` additionally covers the report, raw disassembly, JSON outputs,
and validation logs/record.

## Exact remaining boundary and shortest next proof

The first unavailable proof is the **actual return at `0x128c50`** from class
resolver `0x127da4` for `Ljava/lang/Object;`. Required state is the real
JNIEnv/vtable targets plus the cache lookup result at resolver call
`0x127dcc`; on an `L` miss, the derived offline input is exactly
`java/lang/Object`. After a concrete class result, the second unavailable proof
is the **actual allocation return at `0x128c74`** from the target at vtable
`+0x560` with arguments `(JNIEnv, 2, class, 0)`.

The shortest offline validation is a read-only register/memory capture at
`0x127da4`, `0x128c4c`, `0x128c50`, `0x128c70`, and `0x128c74`, including the
mapped pointer graph for the cache/JNIEnv tables, paired with recorded concrete
call returns. Replaying those captured values in the supplied harness would
validate the selected native edges for that specific invocation. It would not
generalize the result to other runtime states or prove Java behavior; an actual
Android/JNI observation is required for that. The ELF alone does not contain
the external class-cache or allocation outcomes, which is why the next
unconditional proof stops here.

## Files and behavior scope

New files are exclusively under `research/vm-entry-path/`:

- `REPORT.md`: this bounded report.
- `analyze_entry.py`: independent static extraction/assertions.
- `emulate_entry.py`: bounded fail-closed and explicitly synthetic execution.
- `validate_evidence.py`: command runner and byte-for-byte evidence validator.
- `entry-handlers-aarch64.txt`: raw bytes and disassembly for all relevant ranges.
- `entry-static.json`: handler, relocation, width, operand, and descriptor facts.
- `entry-emulation.json`: full instruction traces, reads/writes, and branch states.
- `validation-record.json`, `validation.log`: commands, actual exits, checks, versions, hashes.
- `SHA256SUMS.txt`: final artifact hashes.

1. **Files written or changed:** only the new files listed above; no existing
   source, APK, or production file was changed.
2. **Build:** not built; this is Python static/emulation analysis. Exact commands
   and exit codes are above and preserved in the validation record.
3. **Isolated checks:** static assertions, four bounded emulation cases, and
   byte-for-byte final validation passed as measured above.
4. **Real game build:** not verified in-game or under Android/JNI. No ADB,
   device, or game launch occurred. No original Dalvik body was reconstructed.
