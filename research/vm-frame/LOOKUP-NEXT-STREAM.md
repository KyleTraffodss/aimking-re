# Nested resolver lookup and next protected stream

This document records two bounded pieces of work against the original APK. It
is not a complete devirtualizer, not a reconstructed method body, and not an
Android/game runtime observation.

## Input provenance and starting point

The original APK is SHA-256
`e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`.
The original trampoline ELF is `lib/arm64-v8a/libcrashlytics-tranpoline.so`,
SHA-256 `155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0`.
The target stream and argument layout come directly from these bytes. The
original root DEX member `classes.dex`, not a generated helper DEX, is used for
declaration checks.

Earlier experiments retained strict baseline `74` original instruction records,
with two literal instructions (`const/4 v4,#0` and `const/4 v5,#0`), stopping
before `NewLocalRef`. A separate local-reference-only input model retained `198`
records and stopped before `FindClass`. All counts are execution records including
repeated common prefixes, not unique functions or Java statements.

## Conditional method lookup, name and signature

`probe_nested.py --model-class-lookup` explicitly enables two narrow model
returns:
* the same four opaque identity aliases for already-measured `NewLocalRef` calls;
* a class-sentinel at an unambiguous marked address, only when the actual original
  metadata argument to `FindClass` is `com/core/loadering/guest/IliL1`.

Neither simulates Android class loading or initialization. These opaque values
are not Android class handles or known object lifetimes. No other callback is
provided a successful return. An earlier harness bug stopped on a FindClass
boundary even in class-sentinel mode; it was corrected, not tolerated as proof.
The normal no-return cases retain their fail-closed behavior.

Under this explicitly conditional input, the original code executed for **226**
instruction records and reached pending `GetMethodID` at `0x128010` (+`0x108`).
It did **not** execute `GetMethodID`, obtain a real method ID, call Java, or run
an Android function. The measured `w22 & 1` selection took instance lookup,
not static lookup. The raw branch and load (`tbz`, `ldr [x8,#0x108]`) are checked.

The actual metadata read at the boundary is:

```
owner:   com/core/loadering/guest/IliL1
name:    ooo0oOoo0OO
sig:     (Ljava/lang/String;Ljava/lang/String;Ljava/util/List;Ljava/lang/String;Lorg/json/JSONObject;)V
lookup:  GetMethodID (+0x108), not called
```

`verify_nested_lookup.py` independently compares all `226` original instruction
byte/assembly records, the four local-opaque models, exactly one explicit class
sentinel, and the unexecuted method lookup. It also parses the raw root-DEX class
definition and verifies exactly one declaration with method id `31207`, access
flags `0x102` (private native instance), and `code_off=0`.

The original native relocation at `0x1510d8 + 8` points to wrapper **`0x115b28`**.
This establishes a matching native declaration/binding consistent with the
conditional resolver output. It does not prove that a real Android call to this
method succeeded or what the method's business behavior is.

## New target wrapper and stream: actual static facts

`analyze_next_stream.py` verifies the raw instructions at `0x115b28` directly.
The wrapper preserves six incoming native arguments into this frame:

| Frame index | Original input | Reference flag |
|---|---|---|
| r20 | x1 | 1 |
| r21 | x2 | 1 |
| r22 | x3 | 1 |
| r23 | x4 | 1 |
| r24 | x5 | 1 |
| r25 | x6 | 1 |

The flag pointer is computed as returned `x0 + 0xd0`. This is `26 * 8`; the
six arguments occupy offsets `0xa0..0xc8`. `w0=0x1a` and `w1=9` precede the
frame factory/helper call. These arithmetic facts do**not** identify its return
behavior or allocator function. The symbols at the corresponding import stubs
are named `strlen` and `__strncpy_chk`, but their selected dynamic implementations
are not established here. Don't turn these names into an unconditional native
allocator identity.

The wrapper passes a **471-code-unit / 942-byte** stream to `vmInterpret`, at RVA
**`0xad0e6`**. The static analyzer verifies its file backing, byte length, byte
content and SHA-256:
`4cd9032a2c7d9c18edaa747f1f67e3c0229231e6c825e8201c4b19743483c393`.
See `next-stream-evidence.json` for the inspected first code units and
exact instruction proof. The number of VM units is not asserted to be a Java
instruction count or executable method body.

## Checks genuinely performed

```
python -m py_compile research/vm-frame/probe_nested.py research/vm-frame/verify_nested.py research/vm-frame/verify_nested_model.py research/vm-frame/verify_nested_lookup.py research/vm-frame/analyze_next_stream.py
python -X utf8 research/vm-frame/verify_nested_lookup.py
python -X utf8 research/vm-frame/analyze_next_stream.py
python -X utf8 research/vm-frame/verify_nested_lookup.py
```

Parenthesis/arithmetic-format diagnostic mistakes in temporary helper checks were
fixed before recording this phase. Independent verification of original bytes,
raw DEX declaration and relocation finished with exit 0. No emulator JNI callback
No emulator JNI callback is treated as application behavior. This didn't compile a modified native
binary, build an APK, or change production Java or a GitHub Release.

## Required boundary

**Full original Java/Dalvik body recovery remains 0/1412.** Neither `GetMethodID`
nor method invocation nor the external dynamic-linker choice nor a genuine
classloader/object lifecycle was observed. Incoming argument objects are not
classified as known live SDK or game objects. No network/Miniclip/anti-ban claim
follows from the strings `String`, `List`, or `JSONObject`, class ownership, or
obfuscated method names.

Next useful work is to analyze the newly identified stream while preserving its
26-register frame, or to perform a properly authorized runtime observation of
real JNI behavior if such runtime access is separately available. It would be
incorrect to fill method semantics or unresolved call results by guessing.
