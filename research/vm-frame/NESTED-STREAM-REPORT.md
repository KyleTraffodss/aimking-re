# Nested private native stream — bounded original-code experiment

## Scope

Target is a single measured protected declaration:
`IliL1.OoOOoOooo(String,String,List)void`, non-static native flags `0x102`,
native wrapper `0x115590`. Its original VM stream is at `0xacb68` with 10
code units. No Android process, ADB connection, game server, or SDK was accessed.
The immutable input is the original APK, SHA-256
`e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`, member
`lib/arm64-v8a/libcrashlytics-tranpoline.so`, SHA-256
`155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0`.

`vmInterpret` is not assumed to be an undefined import merely because a caller
uses a PLT stub. In this exact ELF it is a defined dynamic symbol at `0x1282e8`,
size `0x5c74`; `getJNIWrapper` is a defined dynamic symbol at `0x12f754`. Their
program-header file mappings, symbol records, and executed bytes are checked.
This does not establish how the Android dynamic linker selects these symbols.

## Proven register/argument arrangement

The wrapper preserves x1 through x4 and writes them into registers 6..9,
sets reference flags 6..9 to 1, and points the interpreter to the ten-unit
stream. The native values, actual classes of those four JNI arguments, and
lifecycle/ownership remain UNKNOWN. The model uses opaque non-null addresses
only as placeholders, not observations.

The two original calls `0x14c1f0` and `0x14c1c0` resolve to `strlen` and
`__strncpy_chk`, respectively. They must not be named calloc/free just because
that would be convenient. No such allocator behavior was fabricated.

## Default fail-closed case

Command: `python research/vm-frame/probe_nested.py`.

This defines a completely zero JNI function table, and real original `vmInterpret`
plus `getJNIWrapper` code. It reaches a JNI function call and stops before the
actual indirect branch target zero. `NewLocalRef` is identified by its observed
wrapper using `(*env)->function_table[+0xc8]`, not an invented application method.
The model does not create a local reference, Android runtime, or object.

The executed prefix entered real `vmInterpret`, and decoded:
* `0x0407` as `const/4 v4,#0`, through the proved handler `0x1286d4` and its
  shared write/clear-reference-flag operations;
* `0x0507` as `const/4 v5,#0` by the same instruction/callback-free path.

The terminal callback is the real nested `GetJNIWrapper` + `+0x2e0` helper path
leading to `0x12fbb0` and then `0x12fbb8`: `ldr x2,[function_table,#0xc8]; br x2`.
It supplied the actual operand register `r6`, but Android object/class/lifecycle
information is still unknown. This discovery doesn't prove the conclusion of
`NewLocalRef`, any static factory return, or a Java exception.

## Separate explicitly conditional local-reference model

`--model-local-refs` changes only `+0xc8` from a fail-closed null entry to a
model sentinel. It returns the exact same opaque input value, only for the
four measured known opaque argument handles, records every such simulated
return, and leaves every other JNI callback unavailable. A potential different
argument or another callback stops/fails rather than inventing identity.

In that model, the four guarded returns correspond to real original calls on
r6, r7, r8 and r9. Flags r0..r3 become reference-set, identical to the measured
native execution; r4 and r5 remain primitive zero literals. The experiment then
reaches **before** a `FindClass` (`+0x30`) at `0x127f70`, whose actual original
ELF metadata argument reads `com/core/loadering/guest/IliL1`.

That FindClass call is **not executed** by this phase. There is no synthetic class
handle in the received output, no method ID, no class-initialization behavior,
and no real application/body result. Remaining object type/lifetime/cache state
and Android dynamic-linker behavior remain UNKNOWN.

## Independent validation

Commands:
```
python research/vm-frame/verify_nested.py
python research/vm-frame/verify_nested_model.py
```

The two executions are byte-checked separately. The JSON validators enumerate
those records; neither count implies a distinct-instruction sum nor an Android
instruction trace. Python-bytecode `.pyc` compilation caches and `_work` are not
accepted research evidence.

The evidence artifacts (`nested-prefix.json`, `nested-localrefs.json`, and their
validation reports) and commit result supply the exact checked counts. Until
their validation command actually passes, do not call this phase validated.

## Strict limits

No re-created full Java/Dalvik body, no claim of a complete NMM decoder, no claim
of game/network/miniclip/anti-ban semantics. Original full Java/Dalvik body
recovery remains 0/1412. The literal constants and conditional four-reference
movement are bounded pieces of the nested original-code experiment, not a fake
reconstruction of the full declaration. The measured 74-record default prefix
and its stop-before-NewLocalRef output are retained as a separate baseline.
No APK, release artifact, Java production source, or device was changed.
