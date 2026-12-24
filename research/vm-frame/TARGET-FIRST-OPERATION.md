# First operation of the 471-unit target stream

Target declaration is the native private instance method
`IliL1.ooo0oOoo0OO(String,String,List,String,JSONObject)void`, root DEX method
31207, native wrapper `0x115b28`. Its verified stream begins at `0xad0e6` and
has 471 16-bit VM units and 26 register slots in the native caller layout.
The raw stream is SHA-256
`4cd9032a2c7d9c18edaa747f1f67e3c0229231e6c825e8201c4b19743483c393`.

## What is now proven

Actual native dispatch uses the low byte `0x87` of the first payload `0x0c87`.
The ELF-relative dispatch slot identifies actual handler **`0x128534`**. Its real
instructions read the next code unit, compute `x21 = first_payload >> 8 = 12`,
load a source register by that next code unit, call the `getJNIWrapper +0x2e0`
helper route, preserve return in x24, and store it in that destination register.
The original source unit **`0x0014` selects register 20**. The native flags logic
can optionally call another helper if an old object reference exists. A primitive
zero in the tentative model takes the simple route without that optional call.

The real post-store code sets `flags[12]` to one. The shared continuation
`ldrh w23,[x27,#4]!` proves the stream pointer advances **two 16-bit code units**.
The payload following this operation is **`0xc0a0`** at `0xad0ea`; it has not
been decoded or executed by this bounded fragment.

## Two separate measured configurations

`probe_nested.py --target-frame` uses the source-proven register-group values:
opaque JNI-like inputs are assigned to indices 20..25, their flags set to one, and
flags pointer equals modeled register base +26*8. Other locals are zero **only
as explicitly selected modeled initial data**. No allocator/factory helper is
called or redefined. A frame is built at the original `vmInterpret` ABI; this is
not observation of the unknown dynamic factory helper.

The **strict** case has an empty JNI table and retains **50 original instruction
records**, stopping at the actual `NewLocalRef` boundary without returning a
reference. The destination remains zero under this model; no real class or JNI
function was observed.

The **conditional local-reference** case
(`--target-frame --model-local-refs`) explicitly returns the same opaque value
for the measured `NewLocalRef` input. It retains **59 original instruction
records**, and reaches real store/flag logic: `r12` gets that opaque alias from
r20 and `flags[12]` becomes one. Execution stops before the next stream payload
fetch. The opaque alias is not a real Android object, initialized class, or
actual method implementation.

## Independent checks

```
python -X utf8 research/vm-frame/verify_target_prefix.py
```

This actually executes and returns exit 0. It validates every instruction record
of both configurations against the original ELF's raw bytes and disassembly; the
source and destination indices, full 26-element register/flag state, callback
boundary, real handler dispatch, non-execution of the next payload, and no
callback result in strict mode. It also re-runs `verify_nested_lookup.py`, so the
earlier 74, 198, and 226-record cases remain passing. `target-prefix-validation.json`
contains the structured result and constraints.

No original method ID, successful JNI invocation, full Java/Dalvik body, or
allocation/helper behavior has been synthesized. `vmInterpret` + selected native
helpers are original code; JNI objects and external return behavior are not
observed Android runtime. "Copy/reference operation" here describes the actual
native handler's dataflow, not an unverified Java mnemonic or complete source.
Original full-body recovery remains **0/1412**.

No root DEX, production Java, APK, native library or signed release was changed.
All research here is offline analysis against the original hash-pinned artifacts;
there is no ADB/game verification.
