# Bounded JniHook JNI evaluation

## Status

**Four ordinary-native declarations and two direct Java invoke-static calls are verified. No native registration or original Java/Dalvik method body is recovered.** This is a static root-DEX/library census, not a full dump.
`registration_status` remains **UNKNOWN**.

## Inputs and scope

Original `king-mc-3.6.8.apk`: SHA-256 `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`.
Its root DEX members are exactly `classes.dex` and `classes2.dex`, both read and hash-checked. `classes3.dex` in AimKing build artifacts is a helper DEX, not a root DEX of this original APK.
Its two ARM64 ZIP members are `libcrashlytics.so` and `libcrashlytics-tranpoline.so`. There is no root member named `libmm.so` or `libmcore.so`; those guessed names yielded no library evidence. A later/dynamically shipped module remains UNKNOWN.

## Verified declarations

`classes.dex` defines `Lcom/aimline/pro/jnihooklib/JniHook;` once in the root-DEX census. It has one Java constructor with code and these four zero-`code_off` native declarations:

| Root method id | Method | Prototype | Original Dalvik code |
|---|---|---|---|
| 25726 | `nativeOffset` | `()V` | `code_off=0` |
| 25727 | `nativeOffset2` | `()V` | `code_off=0` |
| 25728 | `setAccessible` | `(Ljava/lang/Class;Ljava/lang/reflect/Field;)V` | `code_off=0` |
| 25729 | `setAccessible` | `(Ljava/lang/Class;Ljava/lang/reflect/Method;)V` | `code_off=0` |

Method IDs are local to that DEX. They are addresses neither of a native function nor of a JNI registration table.

## Verified direct calls

Both calls occur in `ReflectCore.set(Class)`:

| Target id | Method offset | Raw instruction |
|---|---|---|
| 25729 | code unit **41**, byte **82** | `712081644500` |
| 25728 | code unit **57**, byte **114** | `712080644500` |

Both byte sequences are DEX `invoke-static`, two arguments, with the cited target method ID little-endian in instruction bytes 2–3. The caller's encoded `code_off != 0` was read before locating them.

The adjacent reflection source traverses declared methods, fields and nested classes. These declarations indicate static Java-side usage, not what the native implementations do nor whether they execute at runtime.

`classes2.dex` does not define the target owner in this census and has no direct invokes to the four selected root method IDs. The generator counts two calls in total; the independent byte validator confirms those two. No third DEX was assumed or invented.

### Parser correction

An earlier exploratory scan incorrectly used `DEX.get_methods()` as if it returned every executable `EncodedMethod`. On this installed Androguard, that method returns `MethodIdItem`, which has no `get_code_off()`. Skipping items would have caused an incorrect zero-caller result.

`evaluate.py` now obtains instructions from each `ClassDefItem.get_methods()` for a method with nonzero `code_off`. `get_instructions_idx()` supplies byte positions in that method's bytecode; the artifact separately stores `dex_code_byte_offset` and `dex_code_unit = byte_offset / 2`. The independent validator reads the encoded code item again directly and resolves ULEB128 `code_off` in the existing `DexBytes` implementation. The misleading zero-call conclusion was discarded.

## Native/library limits

Neither original ARM64 library contains exact byte strings `com/aimline/pro/jnihooklib/JniHook`, `nativeOffset` or `nativeOffset2`. This is only a literal-presence check, not a proof of runtime nonexistence or a native registration.

The primary ELF/import metadata has not produced a `FindClass`/`RegisterNatives` argument sequence and function pointer binding for these four methods. In particular, no default owner library is inferred from the library-name family or from the existence of `setAccessible` in shared reflection-name lists.

The previously validated `JNI_OnLoad` branch to `0x76bf80` remains limited by a `PT_LOAD` region that is not file-backed in the retained partial reconstruction. That does not supply code for these four methods.

## Execution of validator

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -X utf8 research/jni-hook/verify.py
```

Observed exit code: **0** for generator, Python compilation, and independent validator.
`validation.json` records direct invoke count **2**, four native declarations, zero new native/Dalvik bodies and no runtime/JNI implementation proof.
The validator uses the encoded code offset plus six-byte raw invoke and compares opcode, two-argument encoding, callee ID, owners, prototypes, byte/code-unit positions, input hashes, both DEX inputs and both original library inputs.

## What this does not prove

It does not prove code was registered, taken by reflection, generated later, or absent from a dynamically loaded module. It does not identify native method addresses, registrations, difference from upstream code, Miniclip behavior, anti-ban protection, networking, or Android execution. No ADB, APK or game launch was used, and the released AimKing APK was not modified.

The next concrete static step is comparison of the public NMM VM source with retained native handler/dispatcher bytes, with build-specific opcode permutations kept UNKNOWN until proven. A successful public-source comparison cannot replace need for compatible handler bytes, registration metadata, or an authorized runtime capture.
