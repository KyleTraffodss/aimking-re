# Native field-resolver metadata — one proven pool entry

This is a direct static decoder for **one measured native field operand**. It does
not emulate Android, instantiate a class, demand a field ID, or read a Java
field value. It cannot be generalized to every pool index by assuming a global
pool count or DEX numbering rule.

## Input

The original APK and library hashes are checked before decoding:
* APK SHA-256: `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`.
* `libcrashlytics-tranpoline.so` SHA-256:
  `155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0`.

The input selector is the measured VM-resolver operand `0x0105` (261), from the
target stream at `0xad0e6`. Actual native instructions specify a 12-byte metadata
entry stride and class selector, field-name selector and type/signature selector.
The memory layout read here is original native file data, not runtime-computed
heap values. The table bases and lookup instructions are all checked in
`analyze_field_meta.py`.

**Correction:** an earlier temporary hand calculation used too many hex zeroes
and caused a file-backing error. The intended base follows the actual
`adrp 0x85000` plus `add #0x42c`, i.e. **`0x8542c`**. The corrected selector 261
entry is **`0x86068`**, matching the x28 snapshot in the original native resolver
trace. `0x851068`, an intermediate bad arithmetic/candidate address, must not be
used as a claimed metadata entry.

## Proven entry results

The entry's raw twelve bytes are **`14010000170500002a010000`**.

| Native lookup | Selector then intermediate | Raw resolved field |
|---|---|---|
| Class | 276 → 1666 | `com/core/loadering/guest/IliL1` |
| Field name | 1303 | `liI1lll11` |
| Field signature | 298 → 435 | `Lcom/core/loadering/guest/Oo0OOo$IIi1i;` |

The scheme follows the actual instructions:
* field base `0x8542c`, entry stride 12;
* class indirection at `0x83f9c`, then common string-offset lookup `0x81088` and
  string base `0x6c6f4`;
* type/signature indirection at `0x84a04`, followed by the same offset lookup
  and string base. Field names use the original direct offset lookup.

Decoded literal addresses are not guessed labels:
owner at `0x747f6`, field name at `0x730a9`, and signature at `0x6f2aa`.
Lookup buffers are bounded and UTF-8-decoded while respecting actual native
null terminators; invalid/high-level structural assumptions stop the analyzer.

The raw resolved owner/name/type agree with:
1. the original `target-id-boundary` resolver execution before pending
   `GetFieldID`;
2. the independently parsed root DEX field table and class-data declaration:
   `field_id=30712`, private access `0x2`, encoded group `instance`.

The resolved native operand is **261**, while the independently determined DEX
field ID is **30712**. These are distinct domains; the names and declaration are
establishment criteria, not a fabricated index conversion.

## Actual checks and hard boundary

```
python -X utf8 research/vm-frame/verify_target_field.py
python -X utf8 research/vm-frame/analyze_field_meta.py
```

Both commands exit 0. The first revalidates independently the prior baseline
native paths, actual callback inputs and root-DEX declaration. The second proves
this single static table entry's raw bytes, selector chains and agreement with
those independently measured facts. Script and script inputs are hashed by the
normal artifact manifest; wrong intermediate arithmetic is not hidden.

Neither this decoder nor its input performs the Android `GetFieldID` or
`GetObjectField`. Those callback names are identified from original native
instructions and the public JNI ABI; actual JVM class/field resolution, real
jfieldID, receiver identity, field value and exception outcomes remain UNKNOWN.
The `0x365000` class used by a separate conditional model is an opaque sentinel,
not evidence that Android initialized a live `IliL1` object.

There is no change to the original APK, original DEX, production Java, native
library, or release asset. Full original Java/Dalvik body reconstruction remains
**0/1412**. This result improves symbol/reference recovery without pretending
that class initialization, field value contents, SDK/network purposes, or game
behavior have been observed.
