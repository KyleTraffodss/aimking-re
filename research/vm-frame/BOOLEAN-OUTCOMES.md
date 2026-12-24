# Two Boolean input projections, original native store/cleanup proof

## Scope

This is a conditional native-dataflow experiment, **not** an observation of the
app's Boolean field, an actual Android `GetBooleanField`, or a recovered full
Java method. Two separate CLI choices, `--target-boolean-result 0` and
`--target-boolean-result 1`, were compared without assuming either is the runtime
value.

Both probes execute **290 original ARM64 instructions**. Every recorded
instruction is extracted from the pinned original trampoline ELF and independently
checked against its bytes and AArch64 disassembly.

## Conditional inputs and guarded cleanup

The shared prefix already established only these model inputs: an opaque native
input alias, exact-owner class sentinels, exact-field opaque ID tokens, and a
hypothetical object-field result `0x375000`. Actual field/object identity, type,
lifetime and contents on Android remain UNKNOWN.

A separately declared model for `GetBooleanField` then permits **exactly** the
second field token `0x372200` and object token `0x375000`. It returns only the
chosen hypothetical 0 or 1. It doesn't call Android or prove that any actual JNI
field can be fetched.

Before the following numeric store, original native code sees the prior reference
flag and invokes cleanup on the object placeholder. Original descriptor
**`0x1537f0 → 0x12f8d4`** loads **`DeleteLocalRef (+0xb8)`**. The model allows
that no-op only for `0x375000` (or previously gated class sentinels). Events
label this input role as `hypothetical_first_object_result`; no native object
memory is released, and no real reference lifecycle is inferred.

## Verified differences

For both inputs the native code:

1. saves the hypothetical get-result;
2. runs the bounded cleanup helper on the selected object placeholder;
3. applies `and x8, x24, #0xff`;
4. writes the value through `str x8,[x28,x21,lsl #3]` at `0x129acc`;
5. clears the destination reference flag at `0x129ad0`.

The **case-0** trace ends with `r0=0`, and **case-1** with `r0=1`, each with
reference flag `0`. The probe stops before original branch `0x129ad4`, so no
further stream operation is claimed to have executed. These are effects of the
original native code on explicitly selected model inputs, not recovered app data.

Each trace contains 12 gated events: the previously checked ten callbacks/cache
paths, one `GetBooleanField` model event with the chosen value, and the guarded
object-token cleanup. All events explicitly record `actual_android_jni_executed=false`.

## Next VM unit, static-only decoding

The still-unfetched code unit is `0x2107`. Its normalized opcode dispatches to
`0x1286d4`, with:

- destination `ubfx x21,x23,#8,#4`, selecting register **1**;
- literal `sbfx w8,w23,#0xc,#4`, giving **2**;
- subsequent native store and flag clear at `0x128470/0x128474`;
- one-unit advance `ldrh w23,[x27,#2]!` at `0x128478`.

This independently establishes **`const/4 v1,#2`** as a statically decoded
future stream operation. That payload and handler are deliberately **not executed**
in this phase. Earlier unaccepted speculation about literal 6 was not retained.
No branch following that constant is inferred here.

## Checks and non-completion

- `python -m py_compile research/vm-frame/probe_nested.py research/vm-frame/verify_boolean_outcomes.py` exit **0**.
- `python -X utf8 research/vm-frame/verify_boolean_outcomes.py` exit **0**.
  It first reruns `verify_target_primitive.py`, preserving every previous
  original-byte and raw-DEX check, then independently checks both 290-record
  traces, their 12 events, guarded cleanup, output register/flags, terminal
  branch, original JNI ABI helper and static next-unit decoder.

Files: `verify_boolean_outcomes.py`, `target-boolean-0.json`,
`target-boolean-1.json`, `boolean-outcome-validation.json`, and this report.
The two prefixes overlap the prior 276-record prefix and must not be counted
as uniquely recovered native instructions or original Java bodies.

Full original NMM Java/Dalvik bodies remain **0/1412**. No production source,
APK, released artifact, live process, network action or game state was changed
or observed. No SDK/Miniclip/anti-ban/business meaning is inferred.
