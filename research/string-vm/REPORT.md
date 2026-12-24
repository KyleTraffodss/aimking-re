# String-cache VM prefix: two decoded operations

## Result

Two operations of one seven-unit guest stream are decoded with two explicitly conditioned native execution models. **No full Java or Dalvik method body was recovered.** Remaining VM operations and actual Android/JNI cache state are UNKNOWN.

The stream was bound to original-APK class `Lcom/core/loadering/guest/IliL1;->II()V`, not a Miniclip function:

```
003b 0000 0107 409a 0390 1102 0052
```

### 1. `003b 0000`: `const-string v0, index 0` -> raw literal `""`

For both modeled cache states, the original handler resolves the operand, stores a non-null synthetic jobject in `regs[0]`, and sets `flags[0]=1` to represent an object reference. The empty string payload comes from the original native metadata, not a fabricated Java string operation.

The relevant native metadata chain for index zero is:
- `gStringConstantIds[0]` -> string id `0` (the table accessed at `0x90778` for this operand);
- `gStringIds[0].off` -> offset `0` (`0x81088`);
- `gBaseStrPtr` at `0x6c6f4` -> NUL immediately, i.e. a valid empty modified-UTF string.

The previously recovered type lookup at another table yields `B` at `0x6c75e`. **That is a separate lookup, not the literal loaded by this first operation.** It does not override the `NewStringUTF` argument actually observed in this local model.

### 2. `0107`: `const/4 v1, #0`

The actual instructions include `ubfx x21, x23, #8, #4` and `sbfx w8, w23, #0xc, #4`. Independent decoding produces destination register one and immediate zero. Subsequent instructions store `regs[1]=0` and clear `flags[1]=0`.

The next native handler is `0x12c764`; it was not executed. At the stop, the engine selector is `0x409a` and `x27=0xad49a`. This exact engine state does not authorize an interpretation of a third operation or a whole Java method.

## Evidence matrix

Both paths include the dispatcher, helper, handler, and handler transitions from the **original ELF**, not an emulated Dalvik interpreter written from public source. Construction of the frame and Android-facing objects is necessarily a model and remains explicitly conditional.

| Mode | Real instruction records | Calls modeled | Result before third handler |
|---|---:|---|---|
| Cold cache pointer = 0 | **109** | mutex lock/unlock returns 0; `NewStringUTF` returns local string handle; `NewGlobalRef` returns cached handle | cached global handle, local reference in register 0, `v1=0` |
| Warm cache pointer = global handle | **75** | `NewLocalRef` returns local string handle | same register and flag prefix, cache unchanged |

The independent validator checked **184 executed native instruction records** against file-backed `PT_LOAD` bytes. This is not a claim of 184 distinct functions or unique opcodes: the initial interpreter portion is common to both paths.

Single-op native semantics are exact in these conditions: a non-null string return model, no observed Android exception, and the specified cache condition. No unknown JNI return is replaced by a claim about Android. Fault, concurrent-thread, JNI-error, null-string and second-thread races are not validated.

## What was verified about the resolver

The executed solver at `0x12808c` uses a double-checked object cache. At index zero the cache address is `0x17cca0`.

- The warm branch uses **JNI +0xc8 = `NewLocalRef`**.
- The cold branch obtains pinned-ELF static data through its tables, invokes **+0x538 = `NewStringUTF`**, then **+0xa8 = `NewGlobalRef`**, and saves the returned global handle in the cache. It then unlocks and returns the local string handle in this model.

This is the functional behavior of the public generator's `dvmConstantString`, not merely an identical method-name guess. It identifies a native helper pattern, not an implementation of an ordinary JNI method registered to `JniHook`. Native registration of the four JniHook methods remains UNKNOWN.

## Public-reference boundary

Public [`maoabc/nmmp`](https://github.com/maoabc/nmmp/tree/7a5802081a97900955dca78689443436e1d694a1) was cloned successfully in an isolated temporary directory, **clone exit 0**. Its commit HEAD was rechecked as **`7a5802081a97900955dca78689443436e1d694a1`**.

Read-only comparisons used:
- `nmm-protect/apkprotect/src/main/java/com/nmmedit/apkprotect/dex2c/converter/ResolverCodeGenerator.java`, especially its generated `dvmConstantString` caching/JNI sequence;
- `nmmvm/nmmvm/src/main/cpp/vm/InterpC-portable.cpp`, the public const-string and const/4 handlers;
- `nmmvm/nmmvm/src/main/cpp/vm/include/vm.h` and `GlobalCache.cpp`;
- `RandomInstructionRewriter.java`, which constructs `opcodeList` and uses `new Random().nextInt(...)`, so a generic opcode table cannot be presumed to be King MC's table.

`SOURCE-REFERENCE.json` records the public commit, actual SHA-256 of each selected source file, and license file identification. License headers are GNU GPLv3 in `nmm-protect/LICENSE` and Apache 2.0 in `nmmvm/LICENSE`; those files' identifiers are not confused by the repository API's absent top-level license label. This analysis does not redistribute the upstream project or claim its complete source generated King MC's exact build.

**Reference compatibility is not byte-for-byte source identity.** The observed King MC helper behavior and layout must still come from its pinned ELF. The public source differs in other resolver/layout details and does not by itself decode opcodes, registrations, exception behavior, or app methods.

## Inputs

- Original APK SHA-256 `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`.
- Original `lib/arm64-v8a/libcrashlytics-tranpoline.so`, **1,403,544 bytes**, SHA-256 `155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0`.
- `PT_LOAD`-backed bytes and pinned relative addends, plus the existing measured wrapper's `stream`, `count`, register array and flag array setup.

The wrapper frame, TLS/canaries, return sentinel, native caller X1 arg, JNIEnv vtable, local/global jobject references, cache contents and mutex/JNI results are **model inputs**. No real Android Java heap, garbage collection, class loader, ART/JNIEnv, Miniclip object, thread scheduler, ELF loader or network stack was present. The original native control flow does execute locally in Unicorn through the two stated operations.

## Reproduction

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m py_compile research/string-vm/emulate.py research/string-vm/verify.py
python -X utf8 research/string-vm/verify.py
```

The validator compiles and runs the generator, independently recomputes original `PT_LOAD` byte mappings, raw operand/nibble values, metadata tables, literal bytes, callback orders, register/flag values and the next-handler boundary.

## Status separation

1. **Files**: `emulate.py`, `verify.py`, `emulated.json`, `validation.json`, `SOURCE-REFERENCE.json`, this report, and `SHA256SUMS.txt`.
2. **Build**: Python `py_compile` and native Unicorn execution under the validator; **exit 0** at the final validator run. No production APK was built or modified.
3. **Isolated checks**: generator and independent validator both **exit 0**. **109 cold + 75 warm = 184** original instruction records checked; all state, callback and stream assertions passed. This is a **two-operation** result, not the entire seven-unit stream.
4. **Real game**: **not verified in-game**. No ADB/app launch was performed; no Android execution, full original NativeUtil/JniHook registration, original Java body, Miniclip networking or anti-ban equivalence is established. NMM full-method recovery remains **0/1412**.

`emulated.json` intentionally separates raw synthetic-model records from `validation.json`'s independent `PASS` result. It is not an Android conformance report.
