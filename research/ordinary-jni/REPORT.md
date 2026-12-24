# Bounded ordinary-JNI provenance — original ARM64 input

## Result

This phase verifies two original DEX library-loading call sites and bounds the
ordinary-JNI investigation at a target that is not file-backed in the retained
partial native reconstruction. **No ordinary native registration or original
native/Java method body is newly reconstructed.** The existing original NMM body
census remains **0/1,412**; this is not a Miniclip or anti-ban recovery claim.

The prior `ordinary_jni_map.csv` remains a declaration inventory, not 41
recovered implementations. Its 24 `ProNEngine` native declarations are not
being confused with reconstructed bodies here.

## Inputs and provenance

- Original APK: `C:\Users\acera\Downloads\king-mc-3.6.8.apk`, SHA-256
  `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`.
- Library `lib/arm64-v8a/libcrashlytics.so`: 5,786,904 bytes, SHA-256
  `120fac9911afb143fbe3f3e6be76892a48d8e502c3b27891a356e28ad054ac82`.
- Retained **partial** reconstruction:
  `research/native-loader/libcrashlytics.decoded.sections.elf`, SHA-256
  `3eb3a4e154774683e67613e8196c7661ceea8331ed499dbeedb226da36dcdfc8`.
  The source and limitations of this reconstruction are preserved in
  `research/native-loader/README.md`; it is not represented as a real relocated
  Android image.
- Analyzer package versions in the output: `androguard 4.1.4`,
  `capstone 5.0.9`, `pyelftools 0.33`.

Every non-Java value below was decoded or computed from those hash-pinned
inputs. Addresses are RVAs for this artifact, not observed process addresses.
The original APK was only read.

## Verified DEX calls

Both calls resolve global DEX method ID `58641` to
`Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V` and have raw bytes
`71 10 11 e5 00 00`:

| Owner | `<clinit>` method ID | Code-unit offset | Byte offset | String candidates in the containing method |
|---|---:|---:|---:|---|
| `Lcom/aimline/pro/client/ProNEngine;` | 24772 | 8 | 16 | `crashlytics`, `crashlytics32` |
| `Lcom/nmmedit/protect/NativeUtil;` | 58066 | 2 | 4 | `crashlytics-tranpoline` |

The near-string typo in the original member name, `tranpoline`, is retained
exactly. Both `crashlytics` and `crashlytics32` are available in the `ProNEngine`
clinit. Their runtime condition/selected branch is **not** established by this
static probe. It is not inferred that its ordinary methods are implemented in
`libcrashlytics-tranpoline.so` merely because the latter is also a native
library. The retained ARM64 primary reconstruction gives a bounded place to
inspect; it does not establish `RegisterNatives` ownership for each declaration.

The validator independently reads DEX headers, string/type/method tables,
`class_data_item`, ULEB128-encoded method metadata, and code-item headers. It
then checks both target opcodes and method references against raw DEX bytes. It
is not a semantic evaluation of Android's library loader.

## Partial native findings

A bounded scan of recovered `.rodata` found five substring occurrences in two
families:

- `nativeMark` at `0xc0e99`, `0xcb61d`, `0xcb6e3`.
- `jni_nativeMark` at `0xcb619`, `0xcb6df`.

These are raw literals, not five methods or five registration entries. No direct
ADRP+ADD address materialization was found for those literal addresses under the
implemented linear-register scan. That scan invalidates state across control
transfers and when a tracked x-register's w-register alias is overwritten.
Indirect tables, relocations and dynamically selected callbacks were not
interpreted. This result does **not** prove that registration code or methods
are absent, nor that these strings are network operations.

The primary `.dynsym` name `JNI_OnLoad` resolves to symbol RVA `0x16be70`, size
`0x45d8`. In the retained partial reconstruction, its first retained `.text`
instruction is:

```text
0x16be70: 44001814   b #0x76bf80
```

The signed immediate was independently computed from those four bytes, not
inferred from pretty assembly text. The target `0x76bf80` is **outside**
recovered `.text` (`0x164000–0x57ff7c`).

It falls in a PT_LOAD with these exact properties of this partial ELF:

- RVA range `0x604000..0x86cdb6`, flags `5` (R_X).
- File offset `0x604000`, only `0x8000` file-backed bytes.
- Target delta `0x167f80` within the load, beyond that file-backed part.
- Target section type `SHT_NOBITS`.

Accordingly `probe-evidence.json` deliberately stores
`branch_target_bytes: null`, an empty target-instruction array and
`branch_target_in_recovered_text: false`. These are explicit unknown/not-backed
states, not zero-filled fake instructions. No target function was called,
emulated or considered a real Android/JNI crash.

## What remains UNKNOWN

- Actual runtime initialization of an Android library and the target bytes at
  `0x76bf80`.
- Concrete `FindClass`/`RegisterNatives` targets, method function pointers and
  JNI arguments for the ordinary declarations.
- Whether the `nativeMark` strings participate in those registrations.
- Any corresponding Java/Dalvik body, native implementation, server behavior or
  Miniclip-specific authentication/anti-ban result.

The shortest next verification, if authorized runtime data becomes available,
is a quiesced, matching-library capture that actually materializes the
`0x76bf80` target region and observes the relevant registration call with real
arguments. No ADB or application execution was performed or implied here.

## Actual checks

1. **Files:** `analyze.py`, `validate.py`, `probe-evidence.json`,
   `validation.json`, and this report.
2. **Build:** research Python only; no native/APK rebuild was needed.
   `python -m py_compile research/ordinary-jni/analyze.py research/ordinary-jni/validate.py`
   returned **0**.
3. **Isolated checks:** `python research/ordinary-jni/validate.py` returned
   **0**. It re-ran the analyzer and independently validated both raw DEX call
   sites, DEX checksums, literal addresses, binary symbol, the branch encoding
   and its unbacked target. No temporary parser issue is counted as success.
4. **Real game:** not verified in-game. No ADB, device or Miniclip traffic was
   used. The production source and released outcome-hardening APK were not
   changed by this research batch.

The development process also corrected parser/API mistakes instead of treating
partial results as evidence: method-ID operands can be numeric, operand arrays
can have three fields, `code_off` is ULEB128, Androguard's returned instruction
lengths are bytes rather than code units, and the branch target really is
outside recovered text despite an earlier incorrect visual address comparison.
These corrections are encoded in the final validator.
