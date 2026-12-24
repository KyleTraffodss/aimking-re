# Target 471-unit stream — object-field lookup and declaration

This is a bounded native-VM and DEX analysis, not a recovered Java method and not
an Android/game observation.

## Verified input and target

Original APK SHA-256 is `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`.
The trampoline ELF is SHA-256
`155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0`.
Target native stream starts `0xad0e6`, with 471 VM units / 942 bytes. Wrapper
`0x115b28` preserves six incoming native arguments at indices 20..25.
The frame used by this probe has those fields but is explicitly a model, not a
call to the unknown frame factory. Other local registers are zero only as a
conditional initially chosen state, not an observation of runtime memory.

## Object field operation, proven from original code

The second native payload is `0xc0a0`, followed by resolver operand `0x0105`.
The real dispatch relocation (`0x152ef8 + 0xa0*8`) identifies native handler
`0x129a14`. Original instructions:
* select source index 12 from the payload and load `r12` into x24;
* take a distinct null-receiver branch when that value is zero;
* read `w1 = unit-at-[stream+2] = 0x0105` and pass zero in the next kind register;
* select output index zero (`x23`'s bits 8..11), rather than an assumed Java local.

The receiver r12 is itself established by the already validated reference helper
operation from r20, under the same explicit opaque-alias model.

The field resolver at `0x127c84` uses `FindClass (+0x30)`. Two known FindClass
call sites are now gated by their original instructions (`0x127c84` and
`0x127f70`), not by a guess of one resolver address. This path requests
**`com/core/loadering/guest/IliL1`** at original string-pointer `0x747f6`.
The strict `target-findclass-boundary` case has 106 original instruction records
and stops before that callback, without a class return.

The separate `target-id-boundary` case supplies only one opaque class sentinel
after verifying this exact metadata owner. With that explicit non-Android
condition, the original resolver continues to **135** instruction records and
then stops **before `GetFieldID` at `0x127d28`**. It selects the instance API
at **`+0x2f0`**, not the static-field API at `+0x480`. The public OpenJDK
`JNINativeInterface_` declaration verifies these ABI offsets; it is not a claim
about a currently installed Android VM or a completed lookup.

Actual values read by the native instruction before pending GetFieldID:

| Property | Original metadata |
|---|---|
| owner | `com/core/loadering/guest/IliL1` |
| name | `liI1lll11` |
| type | `Lcom/core/loadering/guest/Oo0OOo$IIi1i;` |

The helper route selected after resolution is independently identified:
`getJNIWrapper +0xc0` -> descriptor slot `0x1537b8` -> original `0x12f880`,
whose three instructions load `GetObjectField` at JNI **`+0x2f8`** and branch
to it. This establishes the **object-field-get structure** (receiver r12,
destination r0) through actual original bytes. It does not establish that this
helper has been invoked here, nor a field value, actual object class, or returned
object lifetime.

## Independent root-DEX declaration proof

`verify_target_field.py` reads `field_id` and `class_data/encoded_field` from
the original root `classes.dex`, rather than inferring a DEX index from the VM
operand. It verifies exactly one field_owner/name/type match and exactly one
encoded declaration:

| DEX field ID | Access flags | Encoded group |
|---|---|---|
| **30712** | **`0x2` (private)** | **instance** |

The operand **`0x0105` = 261** is separately the input to the native resolver;
it must not be silently relabelled as DEX field ID 30712. The native resolver metadata and DEX declaration agree on owner/name/type and the instance role,
but these are different indices/data domains.

## Checks actually performed

```
python -X utf8 research/vm-frame/verify_target_field.py
```

Exited **0**. Every instruction record in the new 106-record and 135-record paths
was compared with raw original ELF bytes and disassembly. The analyzer also
checks the exact native helper ABI, selected branch, first-operation state and
full 26-register/flags state. It independently parses root DEX file members and
the field declaration list. It re-runs `verify_target_prefix.py`, so older
74/198/226 and 50/59-record models remain passing; records include overlapping
common paths and are not a new distinct-instruction total.

**Neither FindClass nor GetFieldID is carried out in Android by this proof.**
The conditional run explicitly models one NewLocalRef opaque identity alias and
one FindClass class-sentinel only after matching the actual owner string. It
never returns a fabricated field ID. There is no actual GetFieldID, GetObjectField,
Java invocation, field value, or classloader initialization observation. `_work`
or old intermediate probe files remain unaccepted.

Original full Java/Dalvik body reconstruction remains **0/1412**. Slot/handler
metadata and root DEX facts don't prove network/Miniclip/SDK/anti-ban behavior;
`Lcom/core/loadering/guest/Oo0OOo$IIi1i;` is a guest internal descriptor in the
metadata, not a supplied live object from a game. No original APK, production
Java, native library, or release APK was modified, and no ADB/game was accessed.
