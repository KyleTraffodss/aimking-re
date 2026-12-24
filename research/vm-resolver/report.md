# Resolver `0x127eec`: bounded cold-miss path and exact next dependency

## Result

Under an **explicit synthetic fresh-resolver-zero model**, cache field
`0x17b530` reads as zero and resolver `0x127eec` reaches its first external
boundary at `0x127f70`, through JNIEnv vtable offset `+0x30` (`FindClass` is a
standard ABI identification, not an observed Android call). The exact
file-derived argument is `java/lang/Integer`.

A second case supplies only a synthetic non-null class sentinel for that
FindClass boundary. Real target instructions then resolve method name
`valueOf` and type `(I)Ljava/lang/Integer;`, and stop **before** the call at
`0x128010`. For the accepted resolver input `w2=1`, the selected vtable offset
is **`+0x388`**, identified by the standard JNI ABI as `GetStaticMethodID`.
The `+0x108` (`GetMethodID`) instruction at `0x128000` is a statically present
but **unselected** alternative. No method ID, actual class reference, resolver
return, or live cache value was invented or observed.

The live cache remains the first upstream runtime UNKNOWN. Conditional on the
zero-cache model and synthetic non-null class result, the next unresolved data
dependency is the real `x0` return from the selected method-lookup call at
`0x128010`.

## Scope and hash-pinned provenance

This is a resolver-only proof for the accepted prefix, not an APK decryptor,
full-method analysis, original Dalvik recovery, or a generic bytecode semantic
assignment. No suffix units after accepted operands 5 and 6 were decoded.

Supplied current target identity (no new DEX registration mapping was claimed
or performed in this phase):

```text
Lcom/aimline/pro/client/core/mc/OOOOOo00;
I11Ll1Ll1IlI(ILjava/lang/String;)Ljava/lang/String;
wrapper RVA 0x10d47c; stream RVA 0x91d1a; 28 16-bit code units
```

Original inputs:

```text
APK: C:\Users\acera\Downloads\king-mc-3.6.8.apk
APK SHA-256:
e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd

ZIP member: lib/arm64-v8a/libcrashlytics-tranpoline.so
ELF length: 1,403,544 bytes
ELF SHA-256:
155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0
ZIP member CRC-32: 0x9f593794

56-byte stream SHA-256:
7a61a023876d6ee6ad2bf0ba9601c37b8bc911e9476f2121fe25ed03984c074c
```

Accepted prefix commit is `34b92ece0d157b726ed750d6004f66762865957e`.
These accepted artifacts were read and SHA-256 pinned, not modified:

| `research/vm-prefix/` artifact | SHA-256 |
|---|---|
| `REPORT.md` | `ae59918b704d9dcf9b8f9ac211a1e0d77f92d3e72e0db1e6d304293bb1307ce8` |
| `prefix-static.json` | `5afb5128c5066642be303e392d5b749732198da2c6c6041a1bf5b45e08c883ab` |
| `prefix-emulation.json` | `0abf5901e5b45a4562f81088596095c47c78b91c48c03daf4d63295d6b9c0ccb` |
| `analyze_prefix.py` | `b1ad44a1af6c3903b25e7fa0b9600412d438763a9907ced67ef95505fe11feb6` |
| `emulate_prefix.py` | `513ca1b482c7600a678c8119af49992439aec3236ed895da4c853b343fd3b94b` |

The accepted emulation event at resolver entry supplies `w1=0x06c5`, `w2=1`,
and return address `0x12c8a0`. It stopped at PC `0x127f1c` before reading the
cache. The original stream independently contains units 4–6 as
`0x109c, 0x06c5, 0x0003`.

An **RVA** is an ELF link-time virtual address. A **file offset** is an offset
in the uncompressed ZIP member and is independently mapped through `PT_LOAD`.
No runtime virtual address was observed. All code, metadata, table, and string
addresses resolved here are in the identity-mapped first `PT_LOAD`, so their
listed file offsets equal their RVAs. Resolver slot RVA `0x152ee0` is instead
at file offset `0x151ee0`; its raw file qword is zero and its
`R_AARCH64_RELATIVE` addend is `0x127eec`. RELA interpretation is static, not
Android-linker execution.

## Cache gate: runtime UNKNOWN versus the explicit model

Resolver `0x127eec` computes:

```text
cache entry = 0x1712a8 + 0x06c5 * 0x18 = 0x17b520
0x127f1c: ldr x8, [x24, #0x10]!   ; field RVA 0x17b530
0x127f20: cbnz x8, #0x12806c
```

The eight-byte cache field is in memory-backed zero-fill space in the third
`PT_LOAD`, beyond its file-backed bytes. It has **no original file offset**.
Fresh ELF zero-fill is not proof of a live initialized cache value. Therefore,
this investigation does not select a real hit or miss.

Only to demarcate the cold-miss path, each Unicorn case explicitly writes 24
zero bytes at `0x17b520..0x17b538`. This write is setup, not target execution.
The continued case then records target-created changes to that synthetic
entry separately.

## Exact metadata decoding through target lookups

The miss-only metadata formula is:

```text
metadata = 0x87f64 + 0x06c5 * 0x10 = 0x8ebb4
file bytes at RVA/file offset 0x8ebb4:
1a0200003a0600006600000085000000
```

The target instructions consume those bytes as follows:

| Entry field | Value | Target-derived use |
|---|---:|---|
| `+0x0` `u16` | `0x021a` | Class/owner lookup index |
| `+0x2` `u16` | `0` | Not consumed by this bounded path; semantics UNKNOWN |
| `+0x4` `u32` | `0x063a` | Method-name string-table index |
| `+0x8` `u32` | `0x0066` | Auxiliary string-table index for the pointer stored at cache `+8` |
| `+0xc` `u32` | `0x0085` | Method-type redirection index |

Every lookup below follows actual target address arithmetic and reads original
ELF bytes:

1. **Owner / FindClass argument**
   `u32[0x83f9c + 0x21a*4] = 0x85c`, then
   `u32[0x81088 + 0x85c*4] = 0xcac5`, yielding
   `0x6c6f4 + 0xcac5 = 0x791b9` and NUL-terminated ASCII
   **`java/lang/Integer`**. This is the exact JNI internal class name passed to
   FindClass; a different `L...;` string is not substituted as the observed
   argument.
2. **Method name**
   `u32[0x81088 + 0x63a*4] = 0x783e`, yielding string RVA
   `0x73f32` and **`valueOf`**.
3. **Method type**
   `u32[0x8fb44 + 0x85*4] = 0x960`, then
   `u32[0x81088 + 0x960*4] = 0xef23`, yielding string RVA
   `0x7b617` and **`(I)Ljava/lang/Integer;`**.
4. **Auxiliary cache token**
   `u32[0x81088 + 0x66*4] = 0x2fc`, yielding string RVA
   `0x6c9f0` and **`LI`**. The exact target use is to store this pointer at
   cache entry `+8`. The token's deeper encoding or any generic Dalvik type
   attribution remains UNKNOWN; no type is guessed from its spelling.

These are file-observed Native/JNI method-resolution metadata. They are not
evidence of a vendor or SDK declaration, Miniclip network traffic, packet
interception, or an observed Android invocation.

## Demarcated control flow and simulated returns

### Case 1: zero-cache model, stop before FindClass

`cold_miss_stop_before_findclass` executes 33 original target instructions:

```text
0x127eec..0x127f18   resolver prologue and cache-entry calculation
0x127f1c             cache read; zero only under explicit setup model
0x127f20             nonzero branch not taken under that model
0x127f24..0x127f6c  metadata lookup and argument preparation
0x127f70             stop before blr x9
```

At the boundary, `x1=0x791b9`, whose exact file-backed string is
`java/lang/Integer`, and `x9` is the synthetic function pointer loaded from the
synthetic JNIEnv vtable at `+0x30`. The FindClass call and its return are not
performed in this case. Runtime return data remains UNKNOWN.

### Case 2: one synthetic non-null class result, stop before static-method lookup

`cold_miss_synthetic_nonnull_class_stop_before_static_lookup` repeats the same
model, executes the target `blr` at `0x127f70` into a scratch sentinel, and
then explicitly simulates only this external result:

```text
synthetic class sentinel x0 = 0x336000
modeled return PC = 0x127f74
real class reference = UNKNOWN
```

This is not an Android/JNI observation. The real target resumes at `0x127f74`,
takes the non-null edge solely because of the sentinel, and reaches `0x128010`
after 62 executed target-instruction instances. The external scratch sentinel
is not counted as a target instruction.

Relevant real target instructions after the simulated return include:

```text
0x127fb0: str x9, [x11, #8]  ; cache+8 = 0x6c9f0 -> "LI"
0x127fb4: strh w26, [x20]    ; cache+0 = 0x021a
0x127fcc: tbz w22, #0, #0x128000
0x127fd0: ldr x8, [x8, #0x388]
0x127fd4: b #0x128004
0x128004: mov x0, x19
0x128008: mov x1, x21
0x12800c: mov x2, x23
0x128010: stop before blr x8
```

At `0x127fcc`, `w22` is the accepted `w2` value `1`. Bit zero is therefore not
zero: the `0x128000` `+0x108` path is not taken. Instead, the target loads its
function pointer from `+0x388`, skips `0x128000`, and prepares:

| Register | Exact model-boundary value |
|---|---|
| `x0` | Synthetic JNIEnv stand-in `0x330000` |
| `x1` | Synthetic non-null class sentinel `0x336000`; real reference UNKNOWN |
| `x2` | File-backed string RVA `0x73f32`: `valueOf` |
| `x3` | File-backed string RVA `0x7b617`: `(I)Ljava/lang/Integer;` |
| `x8` | Synthetic lookup sentinel `0x335000`, loaded from synthetic vtable `+0x388` |

The lookup call at `0x128010` is not executed. The null FindClass route at
`0x127fd8`, the `+0x108` alternative, later cleanup, later resolver code, and
common block `0x12acec` were not executed or semantically interpreted.

## Exact cache content at the second model boundary

Immediately before `0x128010`, the selected 24-byte model cache entry is:

```text
RVA 0x17b520:
1a02000000000000 f0c9060000000000 0000000000000000
| cache+0         | cache+8          | cache+0x10
```

Only two low bytes at cache `+0` are target-written, with the other six bytes
left from the explicit zero setup. Cache `+8` contains the pointer to `LI`.
The method-ID field at cache `+0x10` remains zero because the lookup has not
run and the later store was not reached. This is neither a null-method result
nor a live cache observation.

Under this explicitly conditioned model, the exact next data dependency is
the real `x0` return from the JNI `+0x388` lookup. The subsequent static code
uses the pointer left in `x24` after the cache pre-index, so a non-null value
would be stored at `x24 = 0x17b530` (cache entry base `0x17b520` plus `+0x10`),
not at cache entry `+0`. This later store was not executed; the lookup return,
null case, cleanup, and runtime cache remain unknown.

## Evidence and independently rerun checks

Primary evidence files:

- `resolver-static.json`: pinned inputs, PT_LOAD and RELA mappings, exact
  metadata/table dataflow, CFG branch selection, runtime/model limits, and 64
  decoded static target instructions in the two bounded code ranges.
- `resolver-emulation.json`: two cases with 33 and 62 target instructions,
  complete target traces and memory accesses, labelled synthetic returns,
  boundary registers, and model cache bytes.
- `resolver-aarch64.txt`: byte-, file-offset-, and RVA-labelled static code.
- `independent-validation.json`: direct assertions from a separately written
  stdlib-only ELF64 parser. It does not import or copy parent validators. It
  manually parses program/section headers and RELA entries, re-derives all
  metadata strings, checks 38 critical original instruction words, and matches
  all 64 static and 95 emulated target-instruction instances to original bytes.
- `validation-record.json` and `validation.log`: actual aggregate command
  results and evidence hashes.
- `SHA256SUMS`: final hashes for source, report, evidence, logs, and record.

From workspace root `C:\Users\acera\Downloads\Projects\aim-aim`:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python research/vm-resolver/analyze_resolver.py
python research/vm-resolver/emulate_resolver.py
python research/vm-resolver/verify_independent.py
python research/vm-resolver/validate_all.py
```

The aggregate actually reruns the static analyzer and bounded emulator, then
runs the independent validator. It fails unless all three commands return exit
code 0 and emit their success markers. Tool versions are Python 3.14.7,
Capstone 5.0.7, pyelftools 0.33, and Unicorn 2.1.4.

## Deliverable status

1. **Files written or changed:** only this bounded output directory,
   `research/vm-resolver/`: static analyzer, emulator, independent validator,
   aggregate validator, this report, static/emulation/independent JSON
   evidence, disassembly, validation record/log, and `SHA256SUMS`. No
   production source, APK, accepted prefix file, project configuration,
   `NOTES.md`, `MEMORY.md`, `HANDOFF.md`, Git history, or release artifact was
   changed.
2. **Build:** not built; these are Python analysis tools. The exact execution
   commands are above. Final process exit codes and success markers are in
   `validation-record.json` and `validation.log`, not inferred from file
   creation.
3. **Isolated checks:** two bounded Unicorn cases and independent original-byte
   assertions check the cold-miss gate, metadata values, exact branch and
   boundary, synthetic/non-synthetic distinctions, cache state, and every
   recorded target instruction. There is no method-ID or resolver-return
   simulation.
4. **Behavior on the real game build:** **not verified in-game or under
   Android/JNI**. No ADB, game, device, Android linker, or real JNIEnv was
   used. The live cache and all real external returns remain UNKNOWN. No
   original Java/Dalvik body was recovered and no generic bytecode semantics
   were assigned.
