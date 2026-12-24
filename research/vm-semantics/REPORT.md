[EPHS]
# One NMM method stream and one terminal-side semantic proof

## Result

For the sampled declaration `Lcom/aimline/pro/client/core/mc/OOOOOo00;` →
`I11Ll1Ll1IlI (ILjava/lang/String;)Ljava/lang/String;` (DEX method index
25077), the official APK's ARM64 ELF yields:

1. A concrete 56-byte VM stream, **RVA/file offset `[0x91d1a, 0x91d52)`**,
   initialized by the candidate wrapper with a length of 28 little-endian
   16-bit code units. The next independently initialized wrapper stream begins
   at the first exclusive-end address, `0x91d52`.
2. The wrapper's concrete register/argument initialization, register flags,
   null exception-table pointer, and relocation-resolved call to `vmInterpret`.
3. One target-side opcode behavior: the terminal code unit **`0x03b3`** selects
   the handler at **RVA/file offset `0x12836c`** through relocated dispatch
   index `0xb3`. Its normal return path copies all 64 bits of `regs[3]` into
   `x0` and does not fetch another VM instruction. Two isolated Unicorn tests
   confirm that propagation for two 64-bit input patterns.

This is not recovery of the original Java/Dalvik implementation, not decoding
of the other 27 units, and not a claim that the terminal unit is necessarily
reachable from every stream entry or runtime input. The unchanged independent
Androguard census still reports **zero original Java/Dalvik bodies recovered**.

## Inputs and provenance

- APK, read-only: `C:\Users\acera\Downloads\king-mc-3.6.8.apk`
- APK SHA-256: `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`
- ZIP member: `lib/arm64-v8a/libcrashlytics-tranpoline.so`, distinct from
  `libcrashlytics.so`.
- That ELF's SHA-256: `155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0`
- ELF uncompressed length: 1,403,544 bytes. The validator independently checks
  both hashes and AArch64 ELF identity before reading addresses.
- Public reference, not target-source proof:
  `https://github.com/maoabc/nmmp`, commit
  `c750a945ade66f85550bb233a832fa000295ef6f`. Downloaded archive:
  `https://github.com/maoabc/nmmp/archive/c750a945ade66f85550bb233a832fa000295ef6f.zip`
- Downloaded archive SHA-256:
  `4be3b65355f03dee2f8308371f89e2f386850314e1ed2d230ead1d2cfc86db63`
- In that pinned archive,
  `nmmvm/nmmvm/src/main/cpp/vm/include/vm.h:27-60` provides names and standard
  offsets for `vmCode`-like fields. Those names are only an ABI/layout
  cross-reference, never evidence for the target's custom opcode names or its
  source-code identity.

No ADB, Android process, Android linker, real game, or old `aim` directory was
used. No assembly was taken from the primary crashlytics loader trace.

## Address convention

`RVA` means the ELF's link-time virtual address. `file offset` means the byte
offset in the **uncompressed above ZIP member**, not its offset inside the
compressed APK container. The exception is the DEX `code_off`, which belongs
to `classes.dex`. The PT_LOAD mapper is applied separately to each range;
no file-offset == RVA assumption is made. No runtime base was observed. On an
ELF loaded normally, a runtime address would be `load_base + RVA`.

| Object | ELF RVA | File offset |
|---|---:|---:|
| Candidate wrapper | `0x10d47c` (decimal `1102972`) | `0x10d47c` |
| Method record named by prior exact map | `0x1502d8` (decimal `1376984`) | `0x14f2d8` (decimal `1372888`) |
| `R_AARCH64_RELATIVE` whose addend reaches wrapper | `0x1502e0` | `0x14f2e0` |
| `vmInterpret`, size `0x5c74` | `0x1282e8` | `0x1282e8` |
| Code stream inclusive start | `0x91d1a` | `0x91d1a` |
| Code stream exclusive end | `0x91d52` | `0x91d52` |
| Terminal `0x03b3` unit | `0x91d50` | `0x91d50` |
| Resolver pointer supplied to `vmInterpret` | `0x152ec8` | `0x151ec8` |
| 256-entry dispatch table | `0x152ef8` | `0x151ef8` |
| Dispatch slot `0xb3` | `0x153490` | `0x152490` |
| Relocated terminal handler | `0x12836c` | `0x12836c` |
| Normal handler epilogue | `0x12dc34` | `0x12dc34` |

The table's raw bytes at slot `0xb3` are zero in the ELF file. The meaningful
unrelocated value is its RELA addend, `0x12836c`. This is an ELF relocation
proof, not an observed Android loader write.

## Declaration and registration association

An independent Androguard DEX read found exactly one matching declaration:
method index `25077`, access flags `0x101` (public, static, native), and DEX
`code_off = 0`. The CSV row names registration `classesInit0`, method record
RVA `0x1502d8` / file offset `0x14f2d8`, and wrapper RVA `0x10d47c`. The ELF has
one matching wrapper addend in the following eight-byte record field at
`0x1502e0` / file offset `0x14f2e0`.

That registration-plus-record association and the wrapper's actual data-flow
support this stream association. It is not an assertion based on the obfuscated
class or method name, and it does not assert that `classesInit0` was executed in
a device during this investigation.

## What the target wrapper actually constructs

The disassembly is preserved verbatim in `target-wrapper-aarch64.txt`.
At `0x10d4a4` + `0x10d4a8`, it computes `0x91000 + 0xd1a = 0x91d1a`; at
`0x10d4b0`, it puts `0x1c` in `w9`. The following initialized stack context
matches the reference field layout:

- `[sp+0]`: stream pointer `0x91d1a` as an RVA.
- `[sp+8]`: four-byte value `0x1c`, the 28-unit count. This is the generated
  logical stream count, not a claimed runtime bounds check. The high dword
  and padding are not claimed to be initialized.
- `[sp+0x10]`: register array pointer `sp+0x30`.
- `[sp+0x18]`: register-flags pointer `sp+0x28`.
- `[sp+0x20]`: zero exception-table/resolver-state pointer in the code context.
- Contiguous initial register storage: `regs[0] = 0`, `regs[1] = 0`,
  `regs[2] = native x1`, `regs[3] = sign_extend_64(native w2)`, and
  `regs[4] = native x3`. The statically native declaration gives the native
  arguments `JNIEnv* x0`, `jclass x1`, `jint w2`, `jstring x3`.
- Five contiguous flag bytes are initialized as `[0, 0, 1, 0, 1]`. This does
  **not** establish a total logical register count: no separate register-count
  field was recovered here.

`x0` is forwarded unchanged; `x1 = sp`; `x2 = 0x152ec8`. The third parameter
is a **resolver pointer**, not the opcode table. At `0x10d4e8`, `bl 0x14c1e0`
traverses a statically resolved PLT entry: GOT relocation `0x156f78` names
`vmInterpret`, exported at `0x1282e8`, size `0x5c74`. This ABI matches the
pinned reference function parameter order. It does not show that the target
was compiled from that exact source revision.

The interpreter at `0x128348`/`0x12834c` independently computes the actual
256-entry table base `0x152ef8`; `result.json` records and validates each
`R_AARCH64_RELATIVE` table addend against the interpreter's exported bounds.
Associating this export with generic upstream behavior would not be sufficient;
therefore the semantic below comes from the target's own instructions.

## Recovered stream: exact bytes, not a Dalvik decode

SHA-256 of the 56-byte file `target-method-stream.bin`:

```
7a61a023876d6ee6ad2bf0ba9601c37b8bc911e9476f2121fe25ed03984c074c
```

The 28 little-endian `u2` values, indices 0 through 27, are:

```
0:  0x2007   1:  0x0072   2:  0x0285   3:  0x0107
4:  0x109c   5:  0x06c5   6:  0x0003   7:  0x03d2
8:  0x03b5   9:  0x0100   10: 0x1307   11: 0x04b5
12: 0x0300   13: 0x03b1   14: 0x008e   15: 0x309a
16: 0x01c3   17: 0x0032   18: 0x03d2   19: 0x3450
20: 0x0226   21: 0x046c   22: 0x0005   23: 0x0332
24: 0x0226   25: 0x02bf   26: 0x0307   27: 0x03b3
```

At next-wrapper RVA `0x10d510`, actual instructions independently point to
`0x91d52` and supply a fresh count of `0x17` (23) units. The beginning of that
next stream exactly equals this stream's exclusive end. This is a boundary
corroboration for these actual bytes, not a proposed universal boundary
heuristic.

## Target-side opcode semantic proof

The target's generic dispatch reads a little-endian `u2`, masks the low byte
with `0xff`, reads an eight-byte table entry at `table + low_byte * 8`, and
branches to it. For last unit `0x03b3`:

- The index is `0xb3`, the encoded high byte is `0x03`.
- Slot `0x152ef8 + 0xb3*8 = 0x153490` has RELA addend `0x12836c`.
- `ubfx x8, x23, #8, #0x18` extracts `AA = 3`.
- The next two instructions compute `regs + AA*8` and read the low and high
  32-bit halves of `regs[3]`.
- `stp x8, x9, [sp,#0x18]` saves them in swapped order; target epilogue
  instructions read `x8 = high32`, `x9 = low32`, `mov w0, w9`, then
  `bfi x0, x8, #32, #32` reconstruct the full original 64 bits.
- The matched stack-canary path returns at `0x12dc74`; this opcode handler does
  not advance the instruction pointer or fetch a subsequent unit.

Therefore: **for the normal terminal dispatch proven here,
`return_x0 = bits[63:0](regs[3])`.** The proof does not name a standard
Dalvik opcode, assign it a generic Dalvik mnemonic, claim `return-object`, or
infer a wider Java behavior from a descriptor. The terminal path in the test
does not use the register-flags array. The canary-failure path is not the
claimed normal return behavior.

## Isolated emulator observations, not game observations

Unicorn 2.1.4 executed target bytes beginning at `0x128324`, after the real
prologue, with the instruction pointer explicitly placed at the terminal unit
`0x91d50` rather than executing from the stream entry. The model supplies:

- A separate caller context and interpreter frame matching the real
  `0x130`-byte stack adjustment.
- TLS canary storage, initial saved frame fields, a return sentinel, and the
  initial `regs[3]` test value.
- Modeled `R_AARCH64_RELATIVE` values at the 256 table entries with model
  load base zero.
- One synthetic PLT call at `0x14c260`, skipped to return a synthetic resolver
  state. That resolver body is not asserted to have been recovered or executed.

Both cases used the actual relocated terminal handler and target epilogue, were
capped at 128 instructions, and took 40 instructions in the stored trace:

| Synthetic input `regs[3]` | Returned `x0` | Result |
|---|---|---|
| `0x1122334455667788` | `0x1122334455667788` | Passed |
| `0xfedcba9876543210` | `0xfedcba9876543210` | Passed |

The full control flow and memory accesses, including both 32-bit reads of
`regs[3]`, are in `terminal-emulation.json`. The table's selected slot in that
model reads as `0x12836c`. These observations do not prove entry-to-terminal
reachability, method-wide behavior, an Android runtime result, JNI handling,
or anti-ban equivalence.

## Validation commands and measured results

Run from this standalone root:

```
C:\Users\acera\Downloads\Projects\aim-aim
```

Active analysis dependencies: Python 3.14.7, Capstone 5.0.7, pyelftools 0.33,
Androguard 4.1.4, Unicorn 2.1.4. `validation-record.json` records the actual
subprocess calls, stdout, stderr, and integer exit codes for the final reruns.
The collected evidence SHA-256 list is `SHA256SUMS.txt`.

| Command | Measured exit code | Result |
|---|---|---|
| `python research/vm-semantics/verify_method_stream.py` | 0 | Exact DEX declaration, ELF hashes, PT_LOAD mappings, wrapper args, record relocation, 256 handlers, stream boundary, and terminal-handler instructions all asserted; `result.json` recovered. |
| `python research/vm-semantics/emulate_terminal.py` | 0 | Both synthetic terminal cases passed; neither is whole-stream execution. |
| `python research/vm-semantics/rerun_androguard_validation.py` | 0 | Prior validator source executed unchanged by `runpy`; schema-specific output interception redirected only its generated result into this directory. `all_assertions_passed = true`. |
| `python research/vm-semantics/verify_evidence.py` | 0 | Rehashes evidence and recorded `result.json` inputs; checks subprocess exit codes and expected finite outputs. |

This is not a native-program build and no APK was built or installed. Earlier
validator development failures corrected a pyelftools symbol-index API use,
instruction-address selection, the emulator's exclusive sentinel behavior,
and synthetic TLS/caller-frame setup. These were fixture or tool API errors,
not recovered target changes. They are not counted as passing runs; only the
collected final exit codes above are.

## Unresolved range and concrete next proof

The *byte representation* of `0x03b3` and its target handler are resolved. The
semantics of units 0–26 in RVAs/file offsets `[0x91d1a, 0x91d50)` remain
unrecovered. The original pre-transform Java/Dalvik body, object/lifetime
semantics, and register value provenance for `regs[3]` at a real invocation
remain unknown. Null exception-table initialization alone does not prove all
runtime exception behavior. This study does not assert a complete opcode-name
or width map merely because all 256 handler addresses are statically present.

The next narrowly verifiable step is entry-path symbolic disassembly using the
target handlers, not Dalvik/text names: trace the first unit's actual handler,
its instruction-pointer advance and operand consumption, then its resolver
callbacks and the following bounded control-flow edges. Establish whether the
entry path reaches `0x91d50`, what produces the final 64-bit value, and which
encoded units are operands rather than instructions. Only after a full path
has been decoded and its APK/ELF invariants tested should any resulting Java
expression be described as a devirtualization candidate.

## Scope ledger

- One raw NMM method-stream representation: recovered.
- One target-specific terminal-handler behavior: statically proven and tested
  in a separately bounded emulator model.
- All original Java/Dalvik bodies: still **0 recovered** in the independently
  rerun 1,412-declaration census. This new raw stream does not alter that
  original-body metric.
- Existing production sources, old external recovery directories, APK,
  configuration, Git state, and release artifacts: unchanged by this work.
- New artifacts: confined to this `research/vm-semantics/` directory.
- Runtime/game validation: not performed.
