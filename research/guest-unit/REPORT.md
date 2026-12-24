# Bounded guest VM-unit proof — native entry and locking boundary

## Result

This phase validates only a bounded prefix of the original guest VM stream
`0xad494`, associated with registered native replacement
`Lcom/core/loadering/guest/IliL1;->II()V` at wrapper RVA `0x115c08`.

Under the documented local model, **43 actual AArch64 target instructions**
are executed from the hash-pinned original trampoline, including dispatch of
raw unit `0x003b` to handler `0x128844`. The model then reaches the call to
`pthread_mutex_lock` through PLT `0x14c230` and stops before executing that
external call.

**The unit `0x003b` is not completed.** The model does not establish that it
reaches `0x0107`, stores a resolved `B` into a VM register, or advances to
unit `0x409a`. Separate accepted bridge evidence proves only a **static**
resolver-table lookup `resolve0(0) = "B"` from file bytes; this does not prove
a completed unit-0 store on the modeled path.

There is no identification of a Miniclip network operation or anti-ban effect,
and no reconstruction of the pre-transform Java/Dalvik method. The original
NMM body census remains unchanged at **0/1,412**.

## Input and runtime-state provenance

Input APK:
`C:\Users\acera\Downloads\king-mc-3.6.8.apk`
SHA-256 `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`.

Trampoline member `lib/arm64-v8a/libcrashlytics-tranpoline.so`, SHA-256
`155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0`,
1,403,544 bytes. Native code addresses are ELF RVAs; this model uses load base
zero, not observed runtime addresses.

The initial wrapper state uses the actual guest-wrapper field construction:

- stream `0xad494`, counted as 7 little-endian units (14 bytes);
- `regs[0]` initially zero;
- `regs[0]` and `regs[1]` are zero; `regs[2]` receives incoming native `x1`;
- that `x1` is represented by an explicitly artificial opaque stand-in, not a
  recovered real caller argument or Java object. The later frame proof of
  `stp xzr,x1,[fp-0x18]` corrects an earlier r1/r2 initialization mistake;
- `flags[0]=0`, `flags[1]=0`, while `flags[2]=1`;
- the caller-context pointer layout follows the wrapper offsets rather than
  the previous, different method's stack layout.

The model contains a post-prologue stack/TLS setup, synthetic stack/return
sentinels, load-base-zero PT_LOAD contents, modeled R_AARCH64_RELATIVE
addends, and the independently implemented internal `getJNIWrapper` target
at `0x12f754`. That exported local helper returns an address; it is not a
pretend Android implementation.

The cache entry and JNIEnv/native-input handles used by the local model are
explicitly synthetic. Fresh file/BSS state is not an observed initialized-game
state. No real Android linker, ART, JNI function, Java allocator, server,
Miniclip process, or ADB connection was used.

## Actual stopping boundary

The imported call's ELF JUMP_SLOT resolves to `pthread_mutex_lock`. The model
stops **before** its PLT execution; it does not assign the external function an
arbitrary return value and does not claim to unlock a cache or obtain a JNI
class/method reference. The final recorded PC is `0x14c230`; the last executed
target instruction is `0x1280dc: bl #0x14c230`.

The exact next requirement is the relevant initialized native cache/context
state and the entry/return semantics of that runtime locking/cached-class path.
Additional paths need separately labelled models rather than assuming the
real class reference or cache hit/miss branch from an uninitialized file view.

## Checks actually executed

From the workspace root:

```text
python research/guest-unit/emulate_guest_unit.py
# exit 0

python research/guest-unit/validate.py
# exit 0
```

`validate.py` re-runs the emulator, checks the exact boundary and reported
`UNKNOWN`s, then compares all **43** recorded target-instruction instances
against the original ELF via PT_LOAD mappings. It also verifies the import
symbol that stopped the model, the independent static `B` metadata lookup,
and the emulator source hash.

The initial development path attempted to go too far, reached an unmodeled
native import, and was reduced fail-closed to the verified boundary. An
intermediate numeric-versus-string PC guard also incorrectly failed despite
reaching the correct lock boundary; it was fixed before the recorded passing
runs. None of those intermediate states is reported as successful completion.

These are Python native-byte/emulation checks, not an APK build, Android unit
test, game execution, or anti-ban assessment. No application behavior or
released APK changed during this research phase.
