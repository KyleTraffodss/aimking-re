# Conditional target prefix up to, but not through, GetBooleanField

## Measured result

`python -X utf8 research/vm-frame/verify_target_primitive.py` exited **0**. It
confirmed **276 original ARM64 instructions**, byte-for-byte against the pinned
King MC trampoline, and stopped **before `GetBooleanField`** at native wrapper
`0x12f784`, indirect branch `0x12f78c`.

This is an explicitly conditional input projection, not actual Android execution
or a recovered original Java method. The preceding independent 162-record boundary
stops before `GetObjectField`; this separate mode extends past it only after a
modeled hypothetical object-field result.

## Native operations reached

1. One opaque `NewLocalRef` alias establishes r12 from r20. The original handler
   performs that storage and sets reference flag 12.
2. Native field lookup for pool index 261 identifies the already root-DEX-proved
   private instance field `IliL1.liI1lll11` with type `Oo0OOo$IIi1i`.
3. An exact-metadata `GetFieldID` model supplies opaque token `0x372100`; the
   original resolver stores it in native cache slot **`0x16e960`**, deletes its
   class-local reference via the model no-op, and returns the token. The real
   native handler reaches `GetObjectField` with r12 as receiver.
4. Only in this new mode, that field-read model supplies `0x375000` as an opaque,
   **hypothetical** prior object-field result. It does not prove the value exists
   on Android or has the declared Java type. No real object was created or read.
5. Original next payload `0x0028` with pool index 411 selects second field metadata
   at `0x86770`. Two independent static/raw DEX checks establish owner
   `Oo0OOo$IIi1i`, field `IIi1i`, type `Z`, public-final instance declaration,
   root DEX field ID 35580.
6. A separate class sentinel (`0x366000`) and a separate opaque field-ID token
   (`0x372200`) follow only that verified second declaration. Native field cache
   slot **`0x16f2c0`** receives the second token.
7. Original call site `0x129aa8` reaches helper `0x12f784` with the opaque r0 and
   second token as inputs. The wrapper's `ldr x3,[x8,#0x300]` identifies
   **`GetBooleanField`**. Actual OpenJDK declarations establish `+0x300`, while
   `GetByteField` is a distinct `+0x308`.

The probe terminates before its indirect branch into `GetBooleanField`. No
boolean-return model, boolean result or post-return store is supplied. `r0` stays
the opaque placeholder, not the actual Java field or a boolean observation.

## Event/state verification

The accepted trace contains exactly ten events in order:

- one original-input `NewLocalRef` alias;
- two exact-owner `FindClass` sentinel inputs;
- two exact-declaration `GetFieldID` tokens;
- two no-op `DeleteLocalRef` events restricted to those class sentinels;
- two native cache-store paths to the separately measured slots above;
- one hypothetical `GetObjectField` opaque result.

Both cache addresses are recomputed from real `adrp/add/uxtw` instructions, not
only trusted from JSON. Every recorded native instruction is independently
re-disassembled from the original pinned `libcrashlytics-tranpoline.so`.
The reported terminal PC, payload `0x0028`, stream pointer `0xad0ee`, opaque r0,
receiver r12 and all source reference flags are checked.

The 0x12f888 branch is now correctly traced through operand **x3**, while the
corresponding 0x12f78c is **not executed**. A prior tracer limitation treating
`x3` as an unmapped target was fixed. Apparent zero in an early rejected diagnostic
was a Python sentinel for a not-yet-supported branch operand, not an observed
empty JNI vtable or Android failure. No native instruction bytes were overwritten
to make this transition succeed.

The Boolean result, actual field object, actual runtime class/type, JNI reference
lifetime, callbacks/failures on Android and later native branch remain UNKNOWN.

## Check and boundary

- `python -m py_compile research/vm-frame/probe_nested.py research/vm-frame/analyze_next_field.py research/vm-frame/verify_target_primitive.py` exit **0**.
- `python -X utf8 research/vm-frame/verify_target_primitive.py` exit **0**. It
  invokes all previous 162-record checks and static next-field analysis first,
  then independently revalidates this 276-record path.

Files added: `verify_target_primitive.py`, `target-primitive-boundary.json`,
`target-primitive-boundary-validation.json`, and this report. `probe_nested.py`
has a separately opted-in `--target-primitive-boundary` mode. Earlier modes
remain explicitly tested: 74/198/226, 50/59, 106/135, and 162 native records.
These are overlapping conditional prefixes, not a sum of reconstructed methods.

Full original Java/Dalvik method recovery remains **0/1412**. No production Java,
original APK, native library, release APK, server behavior or game state was
modified or observed. No `adb`, Android or in-game test was performed. Nothing in
this metadata/projection establishes SDK, Miniclip, network, or anti-ban meaning.
