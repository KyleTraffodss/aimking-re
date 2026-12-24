# Engineering Notes & Change Log (`NOTES.md`)

## Conditional native dataflow to pre-GetBooleanField, with old baselines retained

- Added separate `--target-primitive-boundary` mode to `research/vm-frame/probe_nested.py`, plus `verify_target_primitive.py`, `target-primitive-boundary.json`, `target-primitive-boundary-validation.json` and `TARGET-PRIMITIVE-BOUNDARY.md`. It runs original native code through 276 measured ARM64 instructions and stops before `GetBooleanField` at `0x12f78c` (+0x300). **This is conditional-on-a-modeled-prior-field-object, not Android behavior.**
- First exact field lookup ID 30712/native pool261 uses modelID token0x372100 and native cache slot `0x16e960`; second field ID 35580/native pool411 uses token0x372200 and cache slot `0x16f2c0`, after the exact nested class sentinel. Both slot bases are recomputed from direct resolver instructions and compared with actual register-derived positions. No field IDs are claimed to exist for runtime.
- New hypothetical object field result is explicitly `0x375000`, not a discovered object/value. Two distinct class tokens, two ID models, strict `GetObjectField` receiver/token checks and cleanup only for returned classes gate the projection. The getter for Boolean is never provided or called and no boolean result is stored; r0 remains the hypothetical object as visible evidence of no primitive result.
- **Exactly10 modeled/native events recorded** (one NewLocalRef alias, two FindClass, twoID, two class-local deletes, two native cache stores, one GetObjectField model). No unplanned NewLocalRefalias was added after the first objectgetter. Termination at0x12f784/+300 and call site0x129aa8 match previously static-proved next field, DEXflags0x11 public final instance. No GetByte/GetBoolean label mistake remains: published JNIheader hash is verified before use.
- Caught and corrected real harness errors from prior local draft: fieldId assignment moved into `nonlocal` needed for old162 stop and newfield map; actual original `br x3` is now inspected with X3 not omitted. Early apparent zero branch target was Python '-1 -> max0' for unsupported branch operand, not actual empty JNI vtable or failed app. Added explicit primitive-terminal assertion eliminates silently accepting wrong generic stops.
- **Validation:** relevant Python compilation exit0; `python -X utf8 research/vm-frame/verify_target_primitive.py` **exit0**. It independently byte-checks all276 native instructions and invokes old162 validation (including74/198/226,50/59,106,135) and the statically raw-DEx-proved next field before accepting this projection. These overlap; not additive body recovery.
- Full original Java/Dalvik bodies remain **0/1412**. No production app, game payload, APK, signed/release asset or Android runtime has changed. Actual object/boolean values, runtime types, field getter and callback exception behavior remain UNKNOWN. New phase is research-only and needs its own verified commit/push, not merely an emulator success.


## Static next-field mapping: native pool 411 and boolean-field ABI

- Added `research/vm-frame/analyze_next_field.py`, `next-field-evidence.json` and `NEXT-FIELD.md`. It resolves target payload `0x0028`, selector `0x019b=411` through actual native metadata entry **0x86770**. Raw bytes `2a0100003900000079020000`, checked for exact string-table paths, not filled with synthetic Java values.
- Native/dex proof establishes owner `Lcom/core/loadering/guest/Oo0OOo$IIi1i;`, field **`IIi1i:Z`**, independent root DEX **field ID 35580**, flags **0x11 public final**, encoded **instance**. Native selector411 remains a separate domain from DEX35580. Handler0x129a68 reads source/dest r0; previous object-get result remains UNKNOWN.
- Descriptor `0x153710→0x12f784` was independently matched to JNI **`GetBooleanField +0x300`**, not `GetByteField +0x308`. Initial draft's GetByteField label at+300 was rejected by the downloaded reference and corrected. OpenJDK JNI header commit2c90cf519f15c4e118f7f76c27f95e04032eaf49, SHA`42330664d1cccf2e4aa7b46e38674a1598f57a9822923aabdeb45649cb25842b` is recorded; field declaration Z also matches the real native slot.
- **Checks**: `python -m py_compile research/vm-frame/analyze_next_field.py research/vm-frame/analyze_field_meta.py` exit0; `python -X utf8 research/vm-frame/analyze_next_field.py` exit0. Independent bounded selector-string, DEX class_data and original raw-instruction/header assertions passed. No getter was executed and no field value/class hypothetically introduced for this static batch.
- No APK, production Java, native trampoline or release bytes modified. This identifies declaration structure and original JNI helper only. It does not prove object validity, a runtime boolean, a next-program branch or game/SDK/network meaning. Original protected Java/Dalvik bodies still **0/1412**.


## Native stop before object field access, with no fabricated field value

- Added the opt-in `--target-getter-boundary` mode to `research/vm-frame/probe_nested.py`. It preserves the actual original `vmInterpret` and `getJNIWrapper` code. Four explicitly conditional inputs are used: measured NewLocalRef alias, exact-owner class sentinel, exact-declaration opaque field-ID token, and a no-op DeleteLocalRef limited to that sentinel. **There is no actual Android JNI or classloader invocation, no real `jfieldID`, and no field value model.**
- The newly executed path reaches **162 original ARM64 instructions** and stops before `GetObjectField` at helper `0x12f880`, branch `0x12f888` (+0x2f8). The measured native call site for this operation is **`0x129a54`**, not the neighboring candidate `0x129aa8`. The model token `0x372100` is distinct from root DEX field ID **30712**. Native `0x127d48` writes the token to the resolver cache slot; return and helper lookup then proceed in actual native code. r0 stays zero with ref flag zero, but this is not a read null field or recovered value.
- New `verify_target_get_boundary.py` and its `target-get-boundary-validation.json` cover all 162 raw instruction bytes/disassembly, JNI offsets, callback model inputs, cache store, frame state, endpoint, and root declaration. It reruns `verify_target_field.py`, so older 74/198/226, 50/59, 106 and 135 record paths stay regressions instead of an unchecked emulator rewrite.
- Initial custom validator mistakes were corrected against actual existing traces: neighbor getter call site was wrong; `0x12fbb8` belongs to the **earlier** NewLocalRef helper (its continuation is `0x128550`), not a later field getter. Both stricter assertions now use observed real execution. This was not a native failure and must not be presented as recovered Android field behavior.
- `TARGET-GET-BOUNDARY.md` states exactly what is conditional and what is native. The small `read_target_units.py` raw reader confirmed next stream payload **0x0028**, following unit **0x019b**. Their native operation semantics are not yet known; no fixed-width Dalvik interpretation has been assumed.
- **Build/check status:** Python compilation of all three scripts and `python -X utf8 research/vm-frame/verify_target_get_boundary.py` exited **0**. This is isolated original-byte emulation with explicit model inputs, not an APK build or in-game test. Full original Java/Dalvik bodies remain **0/1412**. No application/production/release bytes changed.

## One native field-resolver entry decoded statically

- Added `research/vm-frame/analyze_field_meta.py` and `FIELD-METADATA.md`. This decodes one proven native selector (`0x0105=261`) through the exact original instructions and file-backed tables; no Android callback or object is required for these declaration strings.
- **Arithmetic correction**: temporary base `0x85042c` was wrong; do not use it. Original instructions specify `0x85000 + 0x42c = 0x8542c`, producing actual field entry `0x86068` for selector261. An earlier candidate address `0x851068` was not a recovery result. Existing trace x28 independently corroborates `0x86068`.
- **Measured entry**: bytes `14010000170500002a010000`; class selector276→1666 yields owner `com/core/loadering/guest/IliL1`; field selector1303 yields `liI1lll11`; type selector298→435 yields `Lcom/core/loadering/guest/Oo0OOo$IIi1i;`. String tables and pointer arithmetic are checked by actual/native assembly and UTF-8 terminators.
- **Independent consistency**: literal values match pending GetFieldID arguments and root DEX declaration `field_id=30712`, private `0x2`, instance. It doesn't imply native261 == DEX30712. Raw decoded names remain metadata, not observed live class, field value, or Java object. `field-meta-evidence.json` retains all fields.
- **Validation**: `verify_target_field.py` was rerun successfully before the new decoder; `analyze_field_meta.py` exits **0**, and independently hashes original APK/trampoline before parsing this single entry. No invented global pool count, JNI field ID, GetObjectField result or Android classloader state.
- **Deliverable boundary**: no original Java/Dalvik body, protected APK, production app or release binary changed. Research-only text/JSON analysis; no device or in-game verification. Full original body recovery remains **0/1412**. Snapshot for field layer includes original owner/name/type and DEX flags, not behavior.

## Target object-field lookup, real DEX field identity, and ABI helper

- **Native continuation**: added separate bounded target FindClass and class-sentinel field-metadata paths. First unit plus all old modes remain validated. This next resolver has FindClass at `0x127c84` (+0x30), distinct from the older `0x127f70`; both are recognized. Target field path requests `com/core/loadering/guest/IliL1`; callback remains stopped in strict mode.
- **Object-get proof**: `getJNIWrapper +0xc0`, slot `0x1537b8`, and native helper `0x12f880` prove **GetObjectField +0x2f8**, with receiver index 12 and destination index 0. It identifies native object-field structure, not a completed field read or network/SDK meaning.
- **Conditional metadata**: one measured NewLocalRef opaque alias and one `FindClass` sentinel after exact owner match bring the interpreter to **135 original records** before `GetFieldID` at `0x127d28`. Instance lookup is `+0x2f0`; static-field alternative is `+0x480`. Captured name is **`liI1lll11`**, type **`Lcom/core/loadering/guest/Oo0OOo$IIi1i;`**.
- **Independent DEX proof**: `verify_target_field.py` exit **0**. Root `classes.dex` header fields plus class_data prove **`field_id=30712`**, access **`0x2` private**, encoded group **instance**. Native operand 0x0105=261 is a separate pool selector, **not** DEX field id30712. Root DEX owner and type match the metadata.
- **Validation boundary**: per-record bytes/disassembly are compared for 106-record no-class-return and 135-record conditional paths. `verify_target_prefix.py` is rerun and keeps older 74/198/226 and 50/59 paths. Native-Java invocation, real field ID/value and initialized Android classes remain unobserved. JNI ABI reference is the public OpenJDK JNINativeInterface declaration at commit `2c90cf519f15c4e118f7f76c27f95e04032eaf49`.
- **Release/build boundary**: no GetFieldID/GetObjectField was actually invoked by the probe, no fabricated field ID/value or class declaration. Instead, native object-get structure and the root DEX field declaration are established. Full original Dalvik body count remains **0/1412**; no production Java, APK, device or release bytes changed.

## First reference operation of the 471-unit target stream

- **Target frame**: `probe_nested.py` now has an explicit `target_frame` configuration from the verified wrapper, with 26 zero-modeled slots, six opaque incoming values at r20..r25 and matching ref flags. It enters the original `vmInterpret` and explicitly **does not call the frame factory/helper** or infer allocator behavior. Indices represent the measured native copy layout, not observed Android objects.
- **Strict case**: `python -X utf8 research/vm-frame/probe_nested.py --target-frame` retains **50** original instruction records, stops before `NewLocalRef`, leaves destination r12 zero, and proves no callback success or real JNI object.
- **Conditional case**: `--target-frame --model-local-refs` retains **59** original instruction records and one opaque `NewLocalRef` return from r20. Native `0x0c87` and second code unit `0x0014` select destination **r12** and source **r20**. Real handler `0x128534` stores the returned alias, sets `flags[12]=1`, and the continuation `ldrh [x27,#4]!` proves two 16-bit units are consumed. Execution stops before dispatch of the next payload **0xc0a0** at0xad0ea.
- **Independent verification**: `python -X utf8 research/vm-frame/verify_target_prefix.py` exit **0**. All new byte and assembly records, relocated handler mapping, literal operands, 26 register/flag slots, and terminal PC are compared with the pinned ELF. It also reruns both nested baselines and lookup sequence (74/198/226 records); all remain valid.
- **Model boundary**: local-register zeros are explicit hypothetical initial values, not observed native allocations. The known wrapper flags/argument writes are distinguished from opaque object identity. No real class, JNI function result, full Java/Dalvik body, allocator property, SDK/network behavior or runtime anti-ban conclusion is recovered.
- **Release/build status**: no original APK, production Java, native library, or signed APK was modified. Work is offline Python/original-ELF proof with Python compilation passing; there is no device/game run. Full original body reconstruction remains **0/1412**.

## Nested method metadata and the targeted 471-unit native stream

- **Conditional resolver input**: `--model-class-lookup` enables only the four previously measured opaque local-reference aliases and one explicitly non-Android `FindClass` sentinel for metadata owner `com/core/loadering/guest/IliL1`. This resolves class-loader behavior neither in Android nor at runtime. A harness gate erroneously stopped this mode before FindClass; the gate is fixed and both older configurations pass again.
- **Measured lookup**: original execution reaches **226 records** before `GetMethodID` at `0x128010` (`+0x108`), with `method=ooo0oOoo0OO` and signature `(Ljava/lang/String;Ljava/lang/String;Ljava/util/List;Ljava/lang/String;Lorg/json/JSONObject;)V`. The branch/load path selects instance-not-static lookup. GetMethodID is not executed, no method ID is returned, and no Java method is invoked.
- **Independent DEX/binding proof**: `verify_nested_lookup.py` rechecks all trace bytes, branch instructions, five model events and two baseline validators. Raw root DEX establishes method ID **31207**, access flags `0x102`, code_off=0; the native relocation `0x1510d8 + 8` binds to wrapper **0x115b28**. This is a native declaration/binding, not a recovered body.
- **Next stream**: `analyze_next_stream.py` directly validates the native wrapper. The target stream is **0xad0e6**, **471 units / 942 bytes**, SHA256 `4cd9032a2c7d9c18edaa747f1f67e3c0229231e6c825e8201c4b19743483c393`. x1..x6 are preserved into indexed frames r20..r25, reference flags=1, flag pointer x0+0xd0. `w0=26`, `w1=9` before a helper call does not prove helper function allocation semantics.
- **Import behavior**: the import-symbol labels `strlen` / `__strncpy_chk` are not treated as runtime function-body identity. Factory, dynamic-linker-selected behavior, real cache/object lifetime and JNI object values remain UNKNOWN. No calloc/free or successful native method call was fabricated.
- **Build and tests**: Python compilation of probe, nested validators and `analyze_next_stream.py` exited 0. `verify_nested_lookup.py` passed, including both prior modes; `analyze_next_stream.py` passed. Byte-level native analyses only: no APK rebuild, production Java change or device-game verification. Original full Dalvik body count remains **0/1412**, no network/SDK/anti-ban inference.

## Continuation — nested vmInterpret, two literals, and four conditional reference copies

- **Original function location**: `vmInterpret` is a defined ELF dynamic symbol at **`0x1282e8`**, size `0x5c74`; `getJNIWrapper` is defined at `0x12f754`. New `research/vm-frame/probe_nested.py` executes the actual entry, not an assumed import or a hand-written Java replacement. The proven incoming private frame supplies `r6..r9` from native x1..x4 with reference flags, while their object identity/lifetime remain explicitly synthetic.
- **Default result**: real-original-code trace reaches **74 instruction records** and stops before a null `NewLocalRef` callback at `0x12fbb8` (`+0xc8`), with actual argument r6. The first nested units decode **`const/4 v4,#0`** and **`const/4 v5,#0`** from actual native handler `0x1286d4`, writes, and cleared flags. No callback object was created.
- **Explicit conditional input continuation**: separate `--model-local-refs` mode uses only opaque identity returns for four measured `NewLocalRef` calls. The next **198 original instruction records** include the shared prefix and reach pending `FindClass` at `0x127f70`, whose original metadata points to `com/core/loadering/guest/IliL1`. All four aliases, r0..r3 reference flags and original input handles are recorded. The find-class callback was not executed and no real class/loader/lifecycle is inferred.
- **Input provenance**: stream `0xacb68` retains 10 code units and method `IliL1.OoOOoOooo(String,String,List)void`. The mapped imports remain `strlen` and `__strncpy_chk`; there is no changed allocator model. Contents of the continuation are conditional on synthetic cache/input/ENV and do not prove native Java or Android object behavior.
- **Checks**: `python -m py_compile research/vm-frame/probe_nested.py research/vm-frame/verify_nested.py research/vm-frame/verify_nested_model.py` exit **0**; `python -X utf8 research/vm-frame/verify_nested_model.py` exit **0**, executes the strict baseline validator and the conditional-input validator. Both independently repeat per-instruction byte comparisons with the original pinned ELF. Step validator reports are `nested-validation.json` and `nested-model-validation.json`.
- **Limits**: these are two declarative fragments/conditional movements inside one private native stream, not an instant NMM-to-Java decoder. Full original Java/Dalvik body reconstruction remains **0/1412**. No full declaration, FindClass success, method call success, SDK identification, Miniclip/network claim or anti-ban result is established. No APK or production Java files changed, and there was no in-game verification.

## Continuation — corrected wrapper register layout and nested stream

- **Correction with direct byte evidence**: `II()` wrapper `0x115c3c` is `stp xzr,x1,[fp-0x18]`. That store initializes **`regs[1]=0` and `regs[2]=x1`**, not `regs[1]=x1`. Added `research/vm-frame/analyze_frame.py`, `frame-evidence.json`, `REPORT.md`. The legacy `guest-unit` and newer string VM models were updated to match this provenance. The zero-receiver behavior remains an explicitly selected override, not an uninitialized real caller.
- **New native frame facts**: private `IliL1.OoOOoOooo` preserves `x1..x4` into register-region indices 6..9 and writes reference flags `1` at relative flag indices 6..9. These are exact native data movement facts, not a claim about real Java objects, argument semantics or initialized class-loader state. `strlen`/`__strncpy_chk` imports are identified, not mislabeled as allocation calls.
- **Next target**: `research/vm-frame/frame-evidence.json` confirms a nested stream at **`0xacb68`, 10 code units / 20 bytes**, raw `070407059d609d719d829d9319069d0300005200`. It is available for bounded decoding; no semantics are invented yet. Private native method and record binding were independently rechecked.
- **Checks run**: `python -X utf8 research/vm-frame/analyze_frame.py` exit **0**. `python -X utf8 research/guest-unit/validate.py` exit **0**, retaining the earlier 43-instruction prefix to its native locking boundary. `python -X utf8 research/string-vm/verify_third.py` exit **0**, including the baseline two ops, explicit zero receiver and wrapper-X1 metadata branch. This also executes the frame evidence as an input dependency. Counts remain **184** two-op native instructions and **546** third-probe records.
- **Files affected**: two existing emulator scripts, updated receiver JSON/validation report, new VM-frame proof/report, notes/memory/handoff. Original APK, production Java and release APK are unchanged. Guest pool prefix output was regenerated after correcting inputs, and its checksum evidence is retained.
- **Runtime boundary**: wrapper-derived incoming X1 values remain opaque synthetic placeholders. `FindClass` returning a class handle is still conditional model behavior, not a proof of JVM/Android class availability. There is no ADB/game use, no full JNI method execution, and no Miniclip/networking or anti-ban claim. NMM full-body recovery remains **0/1412**.


- **Files**: expanded `research/string-vm/emulate.py` with opt-in receiver/JNI-boundary cases; added `verify_third.py`, `third-null.json`, `third-nonnull.json`, and `third-validation.json`; updated REPORT, source-reference manifest and baseline JSON. Previous intermediate `third-probe.json` was not promoted.
- **Checked commands**: `python -m py_compile research/string-vm/emulate.py research/string-vm/verify.py research/string-vm/verify_third.py` exit **0**, followed by `python -X utf8 research/string-vm/verify_third.py` exit **0**. That command reruns the original two-op validator, then both receiver test variants.
- **Null receiver**: operand word `0x1102` selects receiver index 2. Zero receiver reaches `0x12e244` just before `ThrowNew` at JNI `+0x70`, with synthetic class marker and message 0. ELF pins `gVm` at RVA `0x17ce98`, size 96, plus `+0x20` exception-class slot. Public vmGlobals layout and ThrowNew implementation agree; actual initialized Android exception class is not observed. This is a conditional null-receiver boundary, not a successful exception lifecycle.
- **Synthetic non-null receiver**: FindClass requests `com/core/loadering/guest/IliL1`. A class handle supplied by the model leads to pending `GetMethodID` at `+0x108`, whose raw metadata is `OoOOoOooo` `(Ljava/lang/String;Ljava/lang/String;Ljava/util/List;)V`. The root DEX confirms private-native flags `0x102`, code_off=0; map verifies record `0x151048` and `+0x8` binding to native wrapper `0x115590`. This does not execute the native method or reconstruct its original Java body.
- **Counts**: independent validator now rechecks **184** prefix instructions for the two operations plus **546** additional instruction executions across four third-probe cases: cold/warm null **125/91** and cold/warm synthetic non-null **182/148**. Counts include common prefix, not unique method bodies or covered runtime code. Full original bodies remain **0/1412**.
- **Constraints**: all receiver objects, FindClass return handling, JNIEnv objects and mutex results are explicitly synthetic; FindClass was not observed succeeding on Android. Neither `ThrowNew` nor `GetMethodID` is executed by the probe, and the third operation is not called completed. Original APK unchanged. No app/ADB/game use, no anti-ban or Miniclip/network attribution, no APK build for this research-only update.


- **1. Files**: added `research/string-vm/emulate.py`, `verify.py`, `emulated.json`, `validation.json`, `REPORT.md`, `SOURCE-REFERENCE.json`, `SHA256SUMS.txt`. Research only; no production Java, game payload or released APK changed.
- **2. Commands/build**: `python -m py_compile research/string-vm/emulate.py research/string-vm/verify.py` and `python -X utf8 research/string-vm/verify.py`, both exit **0**. These are Python validators with native Unicorn execution, not a new production APK/native build.
- **3. Isolated evidence**: two cache models execute original ARM64 code through two VM operations: `0x003b 0x0000` = `const-string v0,index 0`, with raw empty-string metadata, and `0x0107` = `const/4 v1,#0`. Validator compares **109 cold + 75 warm = 184** instruction executions byte-by-byte against original `PT_LOAD`, checks callback orders, register/flag states and the unexecuted third handler at `0x12c764`. Object flag 1, primitive zero and flag 0 are validated. Empty-cache path uses `NewStringUTF` then `NewGlobalRef`; cached path uses `NewLocalRef`. Mutex and JNIEnv results are modeled explicitly.
- **4. Boundary**: no Android, JVM heap, ART or real game was observed; **not verified in-game**. Full original Java/Dalvik method recovery stays **0/1412**. Earlier `B` is a separate type lookup, not this string literal. Third-handler behavior, JNI-exception/concurrency paths, networking/Miniclip and anti-ban remain UNKNOWN.
- **Public reference**: cloned public `maoabc/nmmp`, exit **0**, HEAD `7a5802081a97900955dca78689443436e1d694a1`. Source hashes and actual GNU GPLv3/Apache 2.0 file headers recorded in `SOURCE-REFERENCE.json`. Source gives a comparison for `dvmConstantString`, const-string and const/4, but does not prove exact King MC versions or opcode permutations.


- **Files**: new `research/jni-hook/` contains `evaluate.py`, `verify.py`, `evidence.json`, `validation.json` and `REPORT.md`. Existing `DexBytes` is reused from the previously validated ordinary-JNI validator. No production Java or released APK was changed.
- **Scope**: original APK root-DEX census for `JniHook.nativeOffset()V`, `nativeOffset2()V`, and both `setAccessible(Class, Field/Method)` overloads. Original archive has two root DEX (`classes.dex`, `classes2.dex`) and two ARM64 libraries, enumerated from its ZIP index.
- **Verified**: root defines five JniHook methods including the constructor, four native declarations with `code_off=0`, and two direct calls from `ReflectCore.set(Class)` to both overloads. Validator checks each encoded code item and six raw invoke-static bytes, argument count, target id, owner/prototype and byte/code-unit offsets.
- **Commands**: `python research/jni-hook/evaluate.py` exit **0**; `python research/jni-hook/verify.py` exit **0** (generator, py_compile and direct DEX checks all zero), `status=PASS`, 4 native declarations and 2 raw calls. Computing the original DEX/format and taking caller invocation sites does not recover the four original native bodies.
- **Correction**: an exploratory zero-caller result was rejected before this checkpoint: it used the installed Androguard `DEX.get_methods()` returning `MethodIdItem`, rather than `ClassDefItem.get_methods()` returning methods with executable code. The final validator locates both calls from actual class definitions and independently checks them against the original code item.
- **Native bounds**: native registration and native method bodies remain **UNKNOWN**. No `FindClass`/`RegisterNatives` + function pointer binding is proven. Literal checks alone cannot infer dynamic module implementation, omitted registration or absence of runtime calls.
- **Build / runtime**: no application build was needed or run for this static parser-only change. **Not verified in-game**; no ADB or game was used.


### Files and investigation

- Added `research/ordinary-jni/analyze.py`, `validate.py`, `probe-evidence.json`, `validation.json`, and `REPORT.md`. The phase does not modify any production source or APK.
- Verified the exact original APK SHA-256 `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`, primary member SHA-256 `120fac9911afb143fbe3f3e6be76892a48d8e502c3b27891a356e28ad054ac82`, and retained partial reconstruction SHA-256 `3eb3a4e154774683e67613e8196c7661ceea8331ed499dbeedb226da36dcdfc8`.
- Raw DEX verification bound method ID 58641 to `java/lang/System.loadLibrary`: `ProNEngine` clinit method 24772 at code unit **8** (byte 16) has candidates `crashlytics`, `crashlytics32`; `NativeUtil` clinit method 58066 at code unit **2** (byte 4) has `crashlytics-tranpoline`. These are static method/body facts, not a runtime branch or registration claim.
- A bounded decoded `.rodata` scan found five occurrences of two literal families (`nativeMark`, `jni_nativeMark`). A fail-closed linear register scan found no direct ADRP+ADD xref for them. This is not proof registrations or implementations are absent.
- Partial primary `JNI_OnLoad` is symbol RVA `0x16be70`. Bytes `44001814` decode to `b 0x76bf80`. Target lies outside retained `.text`, inside executable PT_LOAD `0x604000..0x86cdb6`, but target delta `0x167f80` is beyond its 0x8000-byte file-backed range and lands in `SHT_NOBITS`. Target instruction bytes remain UNKNOWN/non-backed; none were zero-filled, disassembled, emulated or executed.
- Development corrected method-ID operand handling, `code_off` ULEB128 decoding and byte/code-unit confusion before accepting any result. No raw call was marked valid on those earlier intermediate failures.

### Validation and limits

- `python -m py_compile research/ordinary-jni/analyze.py research/ordinary-jni/validate.py` returned **0**.
- `python research/ordinary-jni/validate.py` returned **0**, actually re-running the generator (exit 0), direct DEX header/class-data/ULEB/code-item checks, both opcode/method-ID mappings, input hashes, literal byte positions, the ARM64 branch encoding and unbacked PT_LOAD state. `validation.json` records `native_registration_or_body_recovered=false` and `new_original_dalvik_bodies=0`.
- No ordinary registration/method body was reconstructed, and original pre-transform NMM body census remains **0/1,412**. No Miniclip/anti-ban result follows from the substring names or primary-library ownership.
- Not built as an APK because this is read-only research Python with unchanged application inputs. **Not verified in-game**; no ADB/Android/device execution occurred. Published APK remains the separately verified outcome artifact SHA-256 `2b772dbba265a10c98cf7b49c7a4fa0d1cad893ea7fbcef9e83f974e97ae2bcd`.


## 2026-12-24 — evidence-gated AutoQueue outcome settlement

### Production changes

- `v5work/dumper/com/akfree/AqTuner.java`: lobby and cashback LOSS require `GameMemoryProbe.sawActiveGameThisMatch()` and `didOpponentWinCounterIncrement()`. The previous vanished-age/probe-unavailable/fee-shaped-refund alternatives no longer prove a result. The negative-delta fallback also requires the observed increment.
- Removed the delayed **compensating WIN** branch that turned one game into LOSS plus WIN. Non-table debit cannot itself open a match or prove the previous result. Ordinary WIN still requires the completed-match window, nonzero entry fee and the local 1.45-entry delta threshold; this is not protocol/server proof.
- `tests/v20_smart_audit.py` and `tests/v23_apex_audit.py`: final counter increments are captured while the scene is observable. A reusable test backend and isolated outcome storage verify W0/L0/M0 before evidence, W0/L1/M1 after actual 0→1 evidence, and still W0/L1/M1 after delayed payment. The tier reference is checked using `entryFee(0,15) == 5_000_000L`; no new game/protocol values were invented.
- A barrier backed by the observed final counter is intentionally distinguished from unresolved pending settlement. The quarantined-tier exclusion stays tested. Qualitative runtime network authenticity, Android behavior, ban protection and original Dalvik recovery remain UNKNOWN.

### Verified isolated checks

- Final V23 **130 passed / 0 failed**, exit 0. V20 **50 passed / 0 failed**.
- `python tests/run_all_audits.py` actually ran all six suites and returned **0**: build-cache **5**, v24 **36**, v23 **130**, v22 **438**, v21 **25**, v20 **50** — **684 explicit checks**, plus host-side static checks. Synthetic Monte Carlo/timing results are not live player or ban statistics.
- No ADB or game test.

### Verified build and artifact

- `python build_v23.py` returned **exit 0** and produced `releases/AimKing-free-v23-apex-signed.apk` (27,445,991 bytes) with SHA-256 `2b772dbba265a10c98cf7b49c7a4fa0d1cad893ea7fbcef9e83f974e97ae2bcd`.
- Independent `zipalign -c -P 16 -v 4` and `apksigner verify --verbose` returned **exit 0**, including v1/v2/v3 validation. ZIP CRC and all three DEX checksums were independently recomputed successfully. The generated helper DEX contains the outcome counter field/comparator and the Goliath late-initializer guards.
- The packed `lib/arm64-v8a/libcrashlytics.so` retains little-endian `0x1e6a1001` at file offset `0x2a10d4`.
- Code and its incidentally required isolated-parent fix: `708302a...`; final Goliath release-record commit: `f25ab26...`. The evidence-gated outcome batch is commit `a814870f5c630768d36c42784d42706c4b0ba040`, pushed and verified at `origin/main`.
- `gh release upload v23-apex ... --clobber` returned **0**. GitHub Release `v23-apex` reports `uploaded`, size 27,445,991 bytes, and SHA-256 `2b772dbba265a10c98cf7b49c7a4fa0d1cad893ea7fbcef9e83f974e97ae2bcd`, exactly matching the local artifact. GitHub reported the repository visibility as PUBLIC at this check.
- No ADB/game/device measurement was made. JVM outcomes, ZIP/DEX checksums, signature and local/RPC hashes are tested but live behavior/server authenticity is not.


## 2026-12-24 — Fail-closed late-Goliath identity restoration

### Production and harness changes

- `v5work/dumper/com/akfree/P00FortressShield.java`: prevents a missing Goliath singleton or non-String `advertisingID` from being captured as a completed “real” identity snapshot. A real snapshot now requires an instance and a readable string; retrying later can capture a newly available field before first spoof.
- `enforceGoliathSpoof()` validates readiness before writing a per-slot `goliathFile`, ad-limit flag or fake advertising ID. Prior code could capture `null` during early boot and later restore it over an actual ID. `restoreRealBuildIfSaved()` requires `goliathRealSaved && savedGoliathGaid != null` before assigning the saved Goliath value.
- `tests/v23_apex_audit.py`: four direct JVM reflection tests for singleton=null, present instance but ID=null, subsequent actual ID captured before spoof, and SPOOF→REAL restoration of late snapshot ID, original filename and ad-limit.
- `tests/build_cache_audit.py`: creates its isolated `_work` parent before `TemporaryDirectory`. The prior migration cleanup revealed this missing-directory bootstrap issue; test scratch data remains isolated under project `_work`, with no device/shared-user state.
- This fix captures a readable value before spoof. It does **not** prove authenticity of that value to a server, Miniclip detection status, anti-ban behavior, or successful restoration on a real Android process.

### Verified isolated checks

- `python tests/v23_apex_audit.py`: **122 passed / 0 failed**, including the four new late-initializer cases.
- `python tests/run_all_audits.py` after scratch-directory bootstrap: **675 passed / 0 failed** across cache 5, v24 UNKNOWN/veto 36, Fortress 122, human 438, v21 25, v20 49, plus host-side static guards. Initial aggregate failed on the missing scratch parent (not an identity-logic failure); creating the parent fixed the isolated harness environment.
- Synthetic v20 benchmark: 10,000 ticks in **55.24 ms**. Synthetic comparison: Smart Brain 19/20 profitable, 0 ruined; Old Random 4/20 profitable, 15 ruined. This is fixture behavior, not live-game performance or a ban/detection measurement.
- Full source review confirms no change to AutoPlay/AutoQueue outcome-accounting logic, break predictions, table-selection mask, or native libraries in this hardening batch. Those separate non-table debit, late-payout double-outcome, and evidence-quality issues remain unresolved here.
- **Real-game behavior:** not verified. ADB is disconnected. Artifact verification is not a substitute for boot/runtime identity readback or anti-ban behavior on the actual game.

### APK and native guard verification

- `python build_v23.py` returned **exit 0**, using cached primary DEX `5901f2af43bd55db` and rebuilding the modified helper DEX. `releases/AimKing-free-v23-apex-signed.apk` is **27,445,991 bytes**, SHA-256 **`1c4e7de772ceaeb53a8f56df21e1a1435e2601ab6cb5cc315b91dafb2710a6a4`**.
- Independent `zipalign -c -p 4` returned **0** and `apksigner verify --verbose` returned **0**. v1, v2, and v3 signatures are true. No claim is made for v3.1, v4, or Source Stamp. Existing warnings about legacy unprotected META-INF version metadata remain reported by the signer.
- Real packed native offset **`0x2a10d4`** (file offset, not an inferred VA) contains little-endian **`0x1e6a1001`** (0.25-second gesture guard) and is preserved. Generated `classes3.dex` is `dex\\n038\\0` with valid embedded SHA-1 and Adler-32; the class/member names `goliathRealSaved` and `snapshotGoliathRealIdentity` are present.
- Project-specific native invariants and existing UNKNOWN/veto logic are unchanged by this identity-only repair. Artifact validation is not an in-game result and does not prove that full vendor anti-ban implementation is preserved.

### Git and release verification

- Commit `708302a500111a84db52593f7e19fa9768cae1fa` was pushed to `origin/main`; `git push` returned **0** and the remote matches the same SHA.
- `gh release upload v23-apex releases/AimKing-free-v23-apex-signed.apk --repo KyleTraffodss/aimking-re --clobber` returned **0**. The release at [v23-apex](https://github.com/KyleTraffodss/aimking-re/releases/tag/v23-apex) reports asset size **27,445,991 bytes** and digest **`sha256:1c4e7de772ceaeb53a8f56df21e1a1435e2601ab6cb5cc315b91dafb2710a6a4`**, identical to the independently verified local APK.
- Cosmetic organization only: owned bridge diagnostic logs and `verify_parent.py` were grouped under `research/nmm-bridge/parent/`, preserving hashes and refusing overwrites. Its README explicitly labels those exploration artifacts as unaccepted diagnostics, not validated production data or anti-ban implementations. The accepted bridge collector and validator remain directly under `research/nmm-bridge/`.
- **No new APK installation or Goliath lifecycle/readback observation was performed on the phone.** Existing ADB disconnection remains the verification boundary. This release proves the source-level correction, deterministic isolated tests, native invariant and signed-artifact integrity—not Miniclip ban immunity or full original-app recovery.



## 2026-12-24 — Guest-prefix proof stops before native locking

- Added `research/guest-unit/`: actual original-ELF emulator, independent validator, full 43-instruction trace, evidence report and hashes. Research only; no APK, production code, ADB or game behavior changed.
- Guest unit dispatch `0x003b` enters handler `0x128844`. The model executes **43 actual target instructions**, then stops at **PC `0x14c230`**, before imported `pthread_mutex_lock`; last executed target instruction is `0x1280dc: bl #0x14c230`.
- **Unit 0 is not completed.** `0x0107` is not reached, no `B` store into a VM register is asserted, and `0x409a` is not executed. Separate static bridge metadata only proves lookup `resolve0(0)=B`; it does not establish unit-0 completion.
- Model inputs use the actual guest-wrapper layout (`regs[0]=0`, `regs[1]=X1`, initial flags `[0,0,1]`, stream `0xad494`, count 7). JNIEnv, native X1 and frame sentinels are clearly synthetic, as is fresh cache/BSS initialization. The real cache/hit/miss and real Android/JNI returns are UNKNOWN. Imported pthread behavior and returned class/method handles were not fabricated.
- `python research/guest-unit/emulate_guest_unit.py` returned **0**, and `python research/guest-unit/validate.py` independently reran it and returned **0** while matching every one of the 43 target instructions against the original hash-pinned ELF. No app build or real-game verification was performed; this is Python native/emulation validation.
- Original NMM body census remains **0/1,412** pre-transform Java/Dalvik bodies. No Miniclip interception or ban reduction is established. Next technical dependency is the initialized native cache/context plus runtime locking/cached-class call semantics; any further path model must remain explicitly synthetic where inputs are not measured.



## 2026-12-24 — Bounded DEX/native bridge verified; caller and network UNKNOWN

- `research/nmm-bridge/` now preserves the final bounded collector, independent byte-level validator, report, evidence JSON and hashes. Parent inspected and reran the independent validator: `python -X utf8 research/nmm-bridge/validate_bridge.py` returned **0**. The collector's actual final run also returned **0**; `validation.txt` records both exits and its **46.93 s DEX-construction diagnostic** separately from the complete collector claim.
- Verified target: `Lcom/core/loadering/guest/IliL1;->II()V`, method ID 31178, native wrapper **`0x115c08`**. Its wrapper translates `0xad000 + 0x494` to stream RVA **`0xad494`**, stores **7 units** at `[sp+8]`, and calls imported `vmInterpret` through `0x14c1e0` and GOT `0x156f78`. Seven actual units (14 bytes) are `003b,0000,0107,409a,0390,1102,0052`; stream SHA-256 is `e9a0774c4693fe6957f84dc638d01539f607acda9f904e4376f85f1ce9cad76b`.
- The exact record `0x1510e8` / file `0x1500e8` binds its wrapper at **+0x8** (slot `0x1510f0`). The current-prefix target's record `0x1502d8` / file `0x14f2d8` likewise binds at +0x8 (slot `0x1502e0`, addend `0x10d47c`). Parent's earlier suggested +0x10 arithmetic is explicitly disproved for these rows, not silently generalized.
- `0x115c3c` is a verified **mid-wrapper** `stp xzr, x1, [x29,#-0x18]`, raw bytes `bf873ea9`; it is not a wrapper entry. Initial candidate low byte `0x3b` maps to relocation handler `0x128844` only; actual unit-0 execution and JVM/cpu semantics remain UNKNOWN.
- Resolver-table lookup for operand 0 decodes raw string **`B`**; for the main stream operand `0x285`, it decodes `[Ljava/lang/Object;`. These are lookup strings, not source-level assignments or full Java behavior. Guest interface code (not proven caller of this target) uses `PackageInfo.versionName`; it is component metadata, not network/anti-ban evidence.
- The verified 1,412-row NMM map has no `Lco/`-prefixed class. Exact two root-DEX descriptor/raw queries have no queried co identities. Nested/runtime-generated classes remain UNKNOWN. **No Miniclip network interception or ban protection was recovered.** Concrete caller/parameter values are not established by that bounded scan; the target-owner direct-call array is empty, without claiming an exhaustive caller graph.
- Original pre-transform body census remains **0/1,412**. No production behavior, release APK or ADB state changed. Additional parent verification artifacts are still isolated under `research/nmm-bridge/parent/` and are **not** part of this accepted collector/validator set until independently passing.



## 2026-12-24 — Verified VM resolver and bounded native/JNI metadata

- **Research only:** `research/vm-resolver/` adds a byte-pinned static analyzer, bounded Unicorn emulator, separate stdlib ELF/RELA validator, aggregate runner, and JSON evidence. No Java/APK production file or ADB behavior changed.
- Under explicitly synthetic cache-zero and non-null class models, the selected resolver metadata is **`java/lang/Integer`, `valueOf`, `(I)Ljava/lang/Integer;`**, with auxiliary token `LI`. For actual `w2=1`, the selected JNI-vtable slot is **+0x388, ABI `GetStaticMethodID`**, not the unselected +0x108 alternative. The selected lookup at `0x128010` was not executed.
- The first external boundary at `0x127f70` is ABI `FindClass` for `java/lang/Integer`; the real return remains UNKNOWN. Live cache `0x17b530`, actual JNI/class references, real method ID and post-return behavior remain UNKNOWN. Generic JNI resolution is not Miniclip/anti-ban or packet-interception evidence.
- Direct static review also corrects the next cache-field wording: after the cache pre-index, the static non-null return store at `0x128030` writes `[x24]`, the field at `0x17b530` (= cache base `0x17b520` + **0x10**), not base +0. The instruction was inspected but not executed in the bounded model.
- Final actual exit codes: `analyze_resolver.py` **0**, `emulate_resolver.py` **0**, `verify_independent.py` **0**, and `validate_all.py` **0**. Independent checks cover 38 critical opcodes, 64 static instruction instances, 95 emulated target-instruction instances, original APK/ELF mappings, and explicit synthetic-versus-UNKNOWN states. See [Resolver report](research/vm-resolver/report.md), `validation-record.json`, `independent-validation.json`, and `SHA256SUMS`.
- **Census remains 0/1,412 original pre-transform Java/Dalvik bodies recovered.** Native/JNI metadata and bytecode-handler fragments are not claimed to be an original method implementation. No in-game/anti-ban/runtime equivalence is verified.
- Bridge work is still unaccepted pending a frozen parent verifier; a separate draft child process is not treated as verified output. DEX-header endian/tag read, DEX checksum independence, and wrapper-record displacement must be measured, not guessed. No literal `co/ice`/`co/mmw` registration is promoted as a Miniclip network hook.



## 2026-12-24 — VM prefix validation and external-cache boundary

- **Research only:** added `research/vm-prefix/`; no production Java code, release APK, native instruction, SDK registration, or ADB behavior changed.
- Under only the synthetic successful class/allocation model, `0x0107` stores 64-bit zero in `regs[1]`, clears its flag, and advances by two bytes. `0x109c` consumes `0x06c5` and `0x0003` as operands before resolver `0x127eec`.
- Execution stops **before** cache load at PC `0x127f1c`; field `0x17b530` has no file-backed bytes and its live value is **UNKNOWN**. No cache branch, Android/JNI return, post-return state, generic Dalvik name, or original Java/Dalvik body was asserted. The original-body census remains 0/1,412.
- Both `python research/vm-prefix/validate_evidence.py` and independently authored `python research/vm-prefix/verify_parent.py` returned **0**. They checked 164 static and 371 emulated target instructions, RELA slots, PT_LOAD mappings, and labeled synthetic/fail-closed boundaries against the original APK/ELF.
- Parent also reran both underlying analyzers successfully. See `research/vm-prefix/PARENT-VERIFICATION.md` and JSON evidence. No task-dependent credentials or unrelated application data were accessed.
- `0x115c3c` is an instruction inside another wrapper, not a wrapper entry. That candidate selection is rejected. The protected-target bridge is still under verification and does not establish a Miniclip network mapping or anti-ban equivalence.


## 2026-12-24 — UNKNOWN evidence, real table veto, standalone Git migration

### Production changes

- `SmartAutoQueueBrain.java`: UNKNOWN no longer feeds conditional break-conditioned win posteriors. A missing observation invalidates adjacency and the persisted consecutive-observation `g8.brkChain`; four verified adjacent transitions are required before STRIKE/SHIELD predictions (local conservative policy threshold, **not a Miniclip constant**). HUD availability now shows UNKNOWN rather than an invented 80% prior or `Pool: CLEAN` with fewer than four samples. Cheap burn exclusions match the actual 8-Ball/9-Ball masks, and SHIELD/EV decisions have no quarantine/hot-tier fallback. Explicit zero masks and no valid candidate return `TIER_VETO=-1`, never a fabricated ROI/table.
- `AqTuner.java`: handles the veto sentinel before any table-index shift. Idle AutoQueue receives a bounded 30-second pause (`TABLE VETO`, native `enabled:false`) while the original valid mask is preserved. The emitted configuration version changes so native cannot retain a stale table. Current in-match native config is not overwritten by the veto. Match-count quarantine is not claimed to expire while AutoQueue is paused; recovery requires a valid observation, a different allowed mask, or an explicit reset. Existing smart-OFF/manual configuration and native event tables remain unchanged. This is not a new unverified native `smart` request flag.
- `MEMORY.md`: durable evidence rules, verified facts, and open work. `AGENTS.md`/`GEMINI.md`: startup also reads MEMORY.md and keeps unfinished work in HANDOFF.md.

### Measured offline checks

- `python tests/run_all_audits.py` **666/666 passed**: 36 new UNKNOWN/veto tests, 118 Fortress/Apex checks, 438 human checks, 25 v21 checks, 49 v20 checks. The runner explicitly includes `v24_unknown_veto_audit.py` and the previous v23 suite; it does not omit Fortress coverage.
- Synthetic v20 benchmark: 10,000 ticks in **55.91 ms**, with 19/20 profitable Smart Brain sessions and 0/20 ruined. Synthetic comparator was Old Random: 4/20 profitable, 15/20 ruined. These are controlled offline scenarios, not live game rates, not ban/detection predictions.
- Evidence fixtures were corrected rather than suppressing legitimate UNKNOWN behavior. One legacy assertion required an arbitrary frequency (tier 20K >=4/12); valid learned evidence still permits the intended step-up, and actual 20K selection was observed 3/12. The updated test checks that the benefit remains possible, not an uncalibrated RNG frequency promise. It does not represent live player win rates.

### APK construction and signatures

- `build_v23.py`: D8 now consumes one JDK-created `classes3.jar` instead of an overlong Windows command line.
- Cached primary DEX input was byte-identical to the v22 base. Smali assembly completed with **exit code 0**; current generated `classes.dex` type is **`dex\\n038\\0`** (older base was 035), with **Adler32 and SHA-1 checks passed**. Patched caller contains `AqTuner.effectiveConfigVersion(J)J`; classes3 contains `brkChain`, `NO VALID TABLE`, and `TABLE VETO`.
- Packaging writes `classes3.dex` exactly once, even though the v22 base already contains it. Final APK: `releases/AimKing-free-v23-apex-signed.apk`, **27,445,991 bytes**, SHA-256 `917e745c7d5818db73e4209b294f72cb86be06e84c3257017bf1d20bc7eebb38`.
- Actual signing stage: `zipalign -c -p 4` and `apksigner verify --verbose` passed; v1/v2/v3 = true. Standard warnings about unprotected old META-INF metadata remain; v3.1/v4 and Source Stamp are not present.
- **No installation/current in-game verification** because ADB was disconnected by the user. DEX 038 runtime compatibility, all identity/Arxan gates, and any performance remain unverified at runtime. Successful compilation/signing is not proof of behavior in Miniclip.

### VM stream and reproducible constructor progress

- `research/native-loader/reproduction/reproduction-result.json` is a **real rerun from the original APK** (exit 0, modeled elapsed **118.856574 seconds**). It matched the previous trace's context/length/hash for **117 buffer inputs**. No replacement buffer was invented.
- The parent now independently recomputes `binascii.crc32` on each actual retained buffer via `research/native-loader/tools/verify_crc.py`: **117/117**, 7,529,970 input bytes, zero mismatch, zero invalid-CRC/unhandled-syscall events. It passes both from the reproduced capture and from the retained canonical buffers in `research/native-loader/primary/crc-inputs/`. A duplicate raw CRC buffer copy was removed only after per-file equality checks. See `research/native-loader/reproduction/README.md`.
- `research/vm-semantics/` proves a specific **56-byte / 28-code-unit** raw stream (`0x91d1a` to `0x91d52`), SHA-256 `7a61a023876d6ee6ad2bf0ba9601c37b8bc911e9476f2121fe25ed03984c074c`. The next wrapper's independently initialized stream begins exactly at its end. Terminal `0x03b3` dispatches to handler `0x12836c`; bounded target-side emulation returns `bits[63:0](regs[3])` for both 64-bit test patterns in **40 instructions**. The next `0x91d52` run is an independent stream boundary corroboration.
- Parent reran `verify_method_stream.py`, `rerun_androguard_validation.py`, `emulate_terminal.py`, and `verify_evidence.py`: **all exited 0**. Specific conflicts checked include PT_LOAD file-offset mapping, wrapper argument layout, relocation-resolved terminal handler, and Android/ADB counters being false. The pinned public nmmp archive is only ABI/layout reference, not target source proof.
- **Scope boundary:** units **0–26 at `0x91d1a..0x91d50` are not semantically reconstructed**. Full entry-to-terminal reachability, remaining opcode widths/resolvers, Java object/ref lifetime, and `regs[3]` provenance remain unknown. Original pre-transform body recovery remains **0/1,412**; this raw stream is not an original Dalvik method body. Any future description as a Java/devirtualization method still requires the entry-path trace and value-flow validation.

### Validated VM entry prefix (bounded)

- `research/vm-entry-path/` verifies the actual first unit `0x2007`: low-byte `0x07` dispatches to RVA `0x1286d4`, writes the full 64-bit value `2` to `regs[0]`, clears its flag, and advances the byte pointer from `0x91d1a` to `0x91d1c`. The following `0x0072` handler consumes `0x0285` as a 16-bit operand (not an instruction), statically resolves `[Ljava/lang/Object;`, and reaches an external class-resolution boundary for `Ljava/lang/Object;`.
- Four isolated Unicorn cases were rerun by the parent: fail-closed at the resolver, explicitly synthetic non-null class/allocation, synthetic null class, and synthetic null allocation. Only the modeled non-null case reaches unit 3 (`0x0107` at `0x91d20`). The real class/allocation results, null common block, and full original Java/Dalvik body remain UNKNOWN; no Dalvik names were assigned.
- `python research/vm-entry-path/validate_evidence.py` returned **0**. It matched **240 statically decoded instructions** and **339 emulated target-instruction instances** byte-for-byte against the hash-checked original APK ELF, plus both dispatch-slot file-offset/RVA mappings. Parent review caught a prose-only `0x152288` file-offset typo; the structured analysis and guard now independently check it. Tool hashes and `SHA256SUMS.txt` were regenerated.



### Migration cleanup (completed)

- Final pre-cleanup verification with **four** hash workers returned **exit 0** for **19,269/19,269 source files**. The old root was subsequently removed only after two recovery workers confirmed no dependency on it and both ZIP backups were committed as Git blobs. Recorded original inventory: **19,884 files / 892,823,498 bytes** (19,269 source files plus 615 Git metadata files). `OLD_ROOT_PRESENT_AFTER=False` is the actual result, exported in `research/migration/verification.json`.
- Original complete Git metadata backup: **615 files**, source **23,104,431 bytes**, archive SHA-256 `d28f7060cb0f1c25558af8bbeaa13092622b1ac425a89db85c68eb8ab69b9df6`. This backup and the 111-version divergence archive are both independently verified Git blobs. Temporary `_work` and `.migration` directories created by this thread were also removed. The independent `aim-aim` repository, validated cache, tools, and signed APK were retained.

### Local native-loading verification (bounded)

- The independently reviewed `finalize_results.py` returned **0** and `FINAL_RESULT_GATE=PASS`: 117 CRC checks matched (7,529,970 bytes), control flow continued through a thunk `ret` to the harness, and four section captures were byte-identical. Total recovered section-content **5,036,084 bytes**. The saved partial sectioned ELF is 13,405,464 bytes, SHA-256 `3eb3a4e154774683e67613e8196c7661ceea8331ed499dbeedb226da36dcdfc8`.
- Literal `ret` at `0x87e054` was **not executed**; the actual model trace takes the nonzero branch and `ret` at relative `0x17359c`. This was a bounded Unicorn model with modeled imports/syscalls, not Android/JNI/game validation. See persistent `research/native-loader/README.md`, `RESULT.json`, `independent-audit.json`, and section hashes for the exact limit.
- The remaining full VM opcode semantics and **0/1,412 original Dalvik bodies recovered** are separate unresolved reconstruction work. A new focused `42857e35…` VM-semantics worker was delegated one exact target-specific stream/opcode proof under `research/vm-semantics/`; it must not claim broad decryption from symbols/registers alone. Both recovery workers' bounded results confirm the original checkout is not required. No device testing has occurred.

### Migration integrity and release verification

- Actual `python -u research/migration/verify_migration.py --source C:\Users\acera\Downloads\Projects\aim` returned **exit 0**. It checked **19,269 current source paths and SHA-256 values**, 19,102 copy destinations, and **111 archive records with valid CRC**. Only `AimKing-free-v23-apex-signed.apk.idsig` changed after migration, classified as a regenerated output; no other destination differences were accepted. Manifest SHA-256 is `69159ff6b53278fef7b165996f25aff20c5c9001495bdffea6fde3ad1e8be6f1`; archive SHA-256 is `a868602523826891bda260d9ce0efcebf97263e1b65db41fcc05c6414f935609`. `cleanupPerformed=false` until the remaining worker clears its dependencies.
- `gh release upload v23-apex releases/AimKing-free-v23-apex-signed.apk --repo KyleTraffodss/aimking-re --clobber` returned **0** on retry after a transient DNS failure. GitHub reports the same APK digest `917e745c7d5818db73e4209b294f72cb86be06e84c3257017bf1d20bc7eebb38`. This is verified asset hosting, not an in-game claim.

### Independent Git migration (requested by user)

- Source inventory was measured: **19,269 files / 869,719,067 bytes**, with final verified transfer of **19,102 source-only files** and **56 files identical at migration**. **111 divergent originals** are archived separately instead of overwriting current work. The earlier overlap snapshot was lower; final manifest values differ and take precedence. Complete mapping is in `research/migration/source-files.json`, with CRC-valid `primary-conflicting-files.zip`.
- Created a local mirror bundle and bare clone, with **all refs identical**. New active independent Git directory is `C:\Users\acera\Downloads\Projects\aim-aim\.git`, with source `main=012a41dd205e9782dabfe3b5cb61421dcdde674b` and `acera/aim=02f67cf2cfd6e253a14534c478a4d5b381c21af1`. Its remote is only `https://github.com/KyleTraffodss/aimking-re.git`.
- Activated mirror without checking out over current files. Initialized its index with `git reset --mixed HEAD`, confirmed only current feature/document/untracked-work remains. `switch_workspace` then confirmed the standalone repository path and branch. Original source is retained while reverse-engineering work might still access it; deletion is intended only after verification and active-dependency confirmation.
- Original packed reference has literal `VMZ3LZM2` at primary file offset `0x14ede0` (`56 4d 5a 33 4c 5a 4d 32`), not VMZ2. Loader and protected-Java decoding remain active delegated tracks; there is no full-decryption claim and no guarantee of reproducing a vendor's complete native anti-cheat/anti-ban behavior from the previously inspected packed bytes.

---


> **Harness / Model Handoff Rule:** Read this file at the start of any session and append a dated entry after every code, build, or device change. Keep entries factual, concise, and grounded in verified binary/test output.
> **Permanent Git Commit Rule (User-Approved):** ALWAYS `git commit` and `git push origin main` after every verified code, test, build, or documentation change, and update the corresponding GitHub Release APK (`gh release upload <tag> <apk> --clobber`) whenever an APK is rebuilt.

---

## 1. Current Baseline (2026-12-21)

- **Workspace:** `c:\Users\acera\Downloads\Projects\aim`
- **GitHub Repo (private):** `https://github.com/KyleTraffodss/aimking-re` (`origin/main`)
- **Latest Build & Release:** `releases/AimKing-free-v23-apex-signed.apk` (`27.45 MB`, `v24-fortress` + P01 multi-process telemetry guard, GitHub Release `v23-apex`, SHA-256 `1ac58f3119facba6eb3c8acd54fddf28e70380854f549d574b1f42ccfdbc6ec5`, installed on OPPO CPH2637 Android 16 non-root).
- **Target Package:** `com.xxxx.seconding` (AimKing 3.6.8, dual ABI `arm64-v8a` + `armeabi-v7a`, API 26+, signed with `tools/aimking.keystore` pass `android` alias `aimking`).
- **Directory Layout:** `releases/` (active APKs + `archive/`), `research/` (`dumps/`, `re/`, `rea-analysis/`, `probe/`, `aimking-clone/`, `unpacked/{ak,apk,lib}/`), `scripts/legacy/` (older build/RE scripts), `smarter_aim/`, `tests/`, `tools/`, `v5work/`.
- **Build Command:** `python build_v23.py` (uses JDK 21 `-source 8 -target 8`, Android SDK 35 `d8`, `zipalign -f -p 4`, `apksigner`).
- **Offline Regression Suite:** `python tests/run_all_audits.py` (runs tracked `tests/v23_apex_audit.py`, `v22_human_audit.py`, `v21_ultimate_audit.py`, and `v20_smart_audit.py` — `618` deterministic checks + hot-path benchmark + synthetic Monte Carlo).
- **Persistent Device Storage:** `/sdcard/Android/data/com.xxxx.seconding/files/`
  - `humanizer_vault.properties` (`activeSlot=1..3`, coherent `{model, board, codename, brand}` or `REAL`)
  - `stealth_cfg_s{1..3}.properties` (per-slot Stealth Pro & Apex settings + counters)
  - `aq_brain_s{1..3}.properties` (per-slot Bayesian break model, EV/UCB1, UEBA rings, 24×23 sparse heatmap)
  - `aq_stats_s{1..3}.txt` (per-slot legacy EMA fallback counters)
  - `enable_custom_overlay.txt` (opt-in flag for GLES 3.00 3D Spin overlay)

---

## 2. Hard Invariants (DO NOT BREAK)

1. **`libcrashlytics.so @ 0x2a10d4` MUST stay `0x1e6a1001` (`fmov d1, #0.25`)**: patching to `1.0s` (`0x1e6e1001`) causes post-spin Random Spin stalls.
2. **NEVER mutate `out[3]` or `out[14]` in `AqTuner.jitterAt()`**: ARM64 disassembly (`0x1661a8..0x16634c`) proved `out[3]` is `Handler.postDelayed` interval (`20ms` AutoPlay / `50ms` lobby scroll) and `out[14]` is an internal signed int. Mutating them causes severe table-scroll lag and AutoPlay timeouts.
3. **ALWAYS set `tableSelection = 1` (*Random Tables*) when commanding a 1-bit `tables8BallMask`**: ARM64 disassembly (`0x2294f8..0x229720`) proved `tableSelection = 0` (*Highest Table*) **ignores `tables8BallMask`** and always jumps to the highest affordable table (e.g. Berlin `50M`). With `tableSelection = 1`, `maximumTable8Ball = 0`, `lowerSteps8BallMin/Max = 0`, and `tables8BallMask = (1 << tier)`, native enters the exact chosen tier deterministically.
4. **NEVER treat `coins == 0L` as `Long.MAX_VALUE`**: before the first `out[6]` balance tick arrives, `SmartAutoQueueBrain.pickEvTier` must cap entry fee `<= 10_000L` (`<= 20K`) and `AqTuner.observeTickAt` must invalidate `pinnedTier = -1` as soon as the real balance is read.
5. **NEVER pause lobby with `"enabled":false` between normal matches**: toggling `"enabled":false` mid-lobby resets `nativeAutoQueueTick`'s state machine and causes jerky/unnatural scrolling. Reserve `"enabled":false` strictly for real cooldowns/caps (`BREAK`, `STREAK COOL`, `TILT BREAK`, `STOP-LOSS`, `SHADOW POOL`, `DAILY CAP`, `PROFIT CAP`).
6. **NEVER remove native XML view IDs**: hide superseded native UI elements dynamically with `View.GONE` inside `InGameStealthUi.hideUnusedNativeControls()` so nmmedit `findViewById` never throws NPE.
7. **Always restore native `LOO/lI1I1I1` overrides**: `AutoPlayHumanizer` may adjust verified fields `liI1lll11` (Enable AP), `OOOOOo00` (Random Spin % `0..100`), and `i1LI1LI` (Fast Mode), but MUST save & restore the user's original values on turn end, match end, or manual AP OFF.
8. **Keep `GameMemoryProbe` zero-blocking**: stop `/proc/self/maps` scanning permanently on non-plugin processes, clear `cachedGameManager` on `beginMatch()`, cap BFS at 48 nodes with `1500ms` fail backoff, and never call `pollIfDue(..., true)` synchronously at match entry.
9. **ALWAYS preserve `AqTuner.effectiveConfigVersion(J)J` in `classes.dex` (`com/engine/e/OoOOoOooo.liIllLL`)**: ARM64 disassembly (`0x2298cc..0x229900`) proved `libcrashlytics.so` SKIPS JSON re-parsing whenever `configVersion == [x20+0x2ef0]`. Without bumping `configVersion` when `AqTuner.tune()` changes `tables8BallMask` or `"enabled":false`, native repeats the same table forever and ignores pause flags until manual toggle/reset.
10. **ALWAYS sync cross-process `:lbcore` ↔ `P00` state before mutating/saving in `P00`**: UI actions (`Reset Break`, `Reset AI Brain`, slot switch, Stealth toggles) write to disk from `:lbcore`, while `AqTuner.recordFullOutcomeAt()` and `tuneAt()` execute in `P00`. Always call `StealthConfig.reloadIfDiskChanged(nowMs)` + `SmartAutoQueueBrain.reloadIfDiskChanged(nowMs)` and sync `AqTuner.winStreak` / `lossStreak` from `StealthConfig.curWinStreak` / `curLossStreak` before any `P00` state mutation or save.
11. **ALWAYS filter 8-Ball `allowedMask` with `SmartAutoQueueBrain.REGULAR_MASK_8BALL` (`0x000EF56F`)**: excludes the 7 special/Pro/Event tiers (`bit 4 M95/15K`, `bit 7 M28/150K`, `bit 11 M96/1.5M`, `bit 16 M97/15M`, `bit 20 M29/150M`, `bit 21 M716/200M`, `bit 22 M717/2B`) unless the user explicitly checks solely special tables.
12. **ALWAYS commit & push every verified change (`origin/main`) and update GitHub Release APK (`--clobber`)**: permanent user-approved workflow across all models/harnesses so project history never drifts.
13. **ALWAYS isolate each test scenario's storage directory in `tests/`**: pass a dedicated sub-directory to `StealthConfig.setBaseDirForTest(subDir)` and call `SmartAutoQueueBrain.resetBrain()` for every new scenario so persisted `.properties` files never leak `totalWins`/`dayStartCoins`/`altAfterOpp` across tests.
14. **ALWAYS distinguish escrow, Legendary Cue cashback (`< 1.45x` fee), and real WIN payout (`>= 1.45x` fee) in `AqTuner.observeTickAt()`**: never classify a partial coin refund after a loss as a WIN, never evaluate `STOP-LOSS` against post-escrow balance on fallback loss detection, and exclude valid table entry fees (`identifyTierFromFee >= 0`) from the `>5x`/`<0.2x` account-switch detector.
15. **ALWAYS enforce the Post-Match Outcome Barrier during loss-grace transitions (`AqTuner.tuneAt()`)**: whenever `inMatch` is true and `GameMemoryProbe` reports match end (`didOpponentWinCounterIncrement()` or `vanishedAt > 0L` within `<= 15s`), hold native AutoQueue with `"enabled":false` inside `if (inMatch)` (zero overhead while `!inMatch`) until `recordFullOutcomeAt()` records the match and updates quarantine/mask — preventing native from re-entering a stale or just-quarantined table during `LOBBY_LOSS_GRACE_MS`.
16. **NEVER let non-table lobby coin spends (`feeTier < 0`, e.g. cue recharge) enter `inMatch = true` or fall back to stale `aq_stats` legacy `lastTier`**: require exact table fee match (`identifyTierFromFee >= 0`) to start match tracking, and require `sawActiveGameThisMatch()` (when `GameMemoryProbe.isProbeAvailable()`) for fallback `completedPrevLoss`.
17. **REAL identity restoration must be complete**: before the first spoof, snapshot physical Charon initialization/GAID, cocojava GAID, Goliath GAID/ad-limit/cache filename. On `P00 ID: REAL` or `Use Real ID`, restore those original values, clear spoofed `Settings.Secure.android_id` from `mValues` and its generation trackers, and never merely null `activeFakeAndroidId`/`activeFakeGaid` while leaving injected identifiers behind.
18. **UNKNOWN break evidence stays UNKNOWN**: never train conditional posteriors from missing break data or form adjacency across them. Persist `g8.brkChain`; a missing match resets it. Require four observed adjacent transitions before STRIKE/SHIELD. Empty or hot/quarantined masks must return `TIER_VETO=-1` before bitmask computation and be mapped to a bounded TABLE VETO with native `enabled:false` and an updated emitted-version counter. A match-count quarantine cannot expire while AutoQueue is paused without observations or explicit renewal/reset.
19. **Hash-identity cache only**: base DEX, Humanizer, builder, and both smali JARs control primary-DEX caching. Sidecar hashes, Adler32, and SHA-1 must validate. Corrupt metadata/cache requires full assembly; no fallback tier or malformed DEX is permitted. `--rebuild-dex1` skips that cache.

---

## 3. Verified Binary Offsets Reference

### `lib/arm64-v8a/libcrashlytics.so` (AimKing 3.6.8 unpacked)
- `0x104394`: 23 8-Ball prize pools (`100`..`2,000,000,000`; entry fee = `prize / 2`).
- `0x1043f0`: 9 9-Ball entry fees (`100`..`10,000,000`).
- `0x165d0c`: `nativeAutoQueueTick` JNI entrypoint (calls `0x229728` AutoQueue -> `0x2a0440` RealGesture -> `0x261f70` AutoPlay).
- `0x2294f8..0x229720`: Native table selector (`[x0+0x18]=enabled`, `[x0+0x1a]=tableSelection`, `[x8+0x38]=allAffordable`, `[x8+0x3c]=maskAffordable`).
- `0x230864`: AutoQueue JSON config validator.
- `0x25f424..0x25f66c`: Native AutoPlay flag/slider unpacker (`LOO/lI1I1I1`: bit 0 `liI1lll11`=Enable AP, bit 1 `LiLl1LILl`=Pocket More Balls, bit 2 `II`=Random Spin ON/OFF, bit 3 `l1iIi1L1`=First Snooker Shot ON/OFF, bit 4 `i1LI1LI`=Fast Mode, bit 5 `liIiLIlLil`=Global Mode Real Gesture; `OOOOOo00`=Random Spin % `0..100`; `OOoOOoO`=`{Chance%, ModeBits, EveryNGames}`).
- `0x2a10d4`: RealGesture claim duration (`0x1e6a1001` = `0.25s`).

### `lib/libgame_dump.so` (8 Ball Pool `56.36.3`, 64-bit)
- `0x04e9d258`: `MainManager*` global `.bss` RVA -> `+0x408` `mCurrentScene` -> `CCNode._children (+0x2d8)` -> `GameManager`.
- `GameManager` ivars: `+0x400` `_opponentCueData.cueId`, `+0x404` `cueLevel`, `+0x430` `mTable`, `+0x500` `mVisualCue` (`+0x3ff` `mEnabled`), `+0x558` `mPlayer`, `+0x560` `mOpponent`, `+0x568` `_gameGeneration`, `+0x598` `_numberOfpottedBalls`, `+0x654` `mPlayerWins`, `+0x658` `mOpponentWins`, `+0x670` `_serverPot`, `+0x678` `mOpponentWinStreak`, `+0x680` `mCurrentTurnDuration` (`double`), `+0x698` `_playerGameTime.remaining` (`double`), `+0x6b4` `mCurrentShotId`, `+0x738` `mLastPlayer`, `+0x740` `mPlayersTurnNumber` (write site `0x02dd9d60`), `+0x744` `mOpponentTurnNumber` (write site `0x02ddad18`).

### UI Resource IDs (`line_view_autoqueue.xml` / `line_view_account.xml`)
- `0x7f0a0074`: `Highest Table / Random Tables` selector container (**kept visible** so `Table Choice` never turns blank after Clear Data).
- `0x7f0a0084`: `Maximum Table + Tables Below Highest` container (**kept visible**).
- `0x7f0a0033` / `0x7f0a0301` / `0x7f0a0304`: Account `Links` tab, `Official Resellers`, `Telegram Channel` (hidden).

---

## 4. Chronological Change Log

### `2026-12-24` — `v24-fortress` REAL Identity Restoration Fix (Secure Cache + All 3 GAID Channels)
- **Root cause (source audit after importing Antigravity session):** `restoreRealBuildIfSaved()` only restored `Build.*`/`goliathFile`; toggles `P00 ID: REAL` and `Use Real ID` merely nulled active fake pointers. The spoofed `Settings.Secure.android_id` stayed in `mValues`, and Charon/cocojava/Goliath kept the fake GAID instead of the captured physical values.
- **Changed:** `P00FortressShield.java` now snapshots physical Charon initialization/unique GAID, cocojava GAID, and Goliath GAID/ad-limit/cache filename before the first spoof; restores them for REAL or spoof-off; removes spoofed `Settings.Secure.android_id` from `mValues` plus generation trackers; uses the same restoration path during process-init spoof-off; resets those snapshots for isolated tests. `resetForTest()` also clears `realBuildSaved` and saved build fields.
- **Regression coverage:** `tests/v23_apex_audit.py` Section `15f` adds seven assertions covering mocked Settings cache eviction/idempotence/preservation, precondition that all 3 GAID channels are spoofed, and full SPOOF → REAL restoration of Charon initialization & GAID, cocojava GAID, Goliath GAID/ad-limit/cache filename, and status `REAL`. A static guard checks all three snapshot/restore contracts.
- **Verification:** `python tests/run_all_audits.py` exit `0` — **625/625** checks (`114` v23 + `438` v22 + `25` v21 + `48` v20), static REAL/GAID restoration guard PASS, static `Table Choice` guard PASS, hot-path `3.722 us/tick`, synthetic Monte Carlo `19/20` profitable with `0/20` ruined.
- **Not built / not device-verified:** current worktree lacks `releases/AimKing-free-v22-human-signed.apk`, `releases/archive/AimKing-free-v21-ultimate-signed.apk`, `tools/smali.jar`, `tools/baksmali.jar`, and `tools/aimking.keystore`, so no signed APK was produced. The known wireless ADB target was unreachable (`10060`) and no device/game test was run.

### `2026-12-24` — Antigravity IDE Session Inventory & Main `aim` Conversation Import
- **Added:** `research/antigravity-import/aim-session.db` — consistent SQLite snapshot of the principal Antigravity conversation titled `Project Review And Analysis Summary`, workspace `aim`, cascade ID `68e5bf48-6d6c-45d4-ae8c-e57f980c07c6`, trajectory ID `bf029473-6ff1-4d35-a935-497ba1778b58`. The backup folds the original WAL into one independent database (`64,159,744` bytes, SHA-256 `8841890fd7c09c66503167d870938a121b7aa6fdbcbc816d3a8531132641eb55`).
- **Added:** `research/antigravity-import/sessions-index.json` — metadata for all `158` unique sessions parsed from `56` cached trajectory rollups, including the primary `aim` record, its `9` subagent records, and `4` short non-subagent `aim` records (`14` total). The JSON index has no message bodies and is `51,349` bytes (SHA-256 `b60a7dbe8241e4d056d8f0e8730b77fd48b951580113d5da941b79c0baae8a8c`).
- **Added:** `research/antigravity-import/README.md` — original source provenance, hashes, related IDs, import boundaries, and verification details. Only the principal conversation was imported as a full database; source content is historical, not newly verified game behavior or instructions.
- **Verification:** source opened read-only; SQLite backup API used rather than copying the live DB; imported `PRAGMA integrity_check=ok`; imported `steps=2,982` with indices `0..2981`, trajectory metadata and seven tables confirmed. Original Antigravity files were not changed. No APK build, regression suite, device action, or in-game verification was performed for this import.

### `2026-12-24` — Static RE Dossier for Official `king-mc-3.6.8.apk` (`research/rea-king-mc-368/`)
- **Added:** `research/rea-king-mc-368/REPORT.md` plus durable evidence files (`evidence/app-behavior-evidence.json/.tsv`, `decrypted-strings.json/.tsv`, `apksigner-verify.txt`, `evidence/native-elf-evidence.json`, `evidence/native-disasm-evidence.txt`, `evidence/dex-headers.json`, `evidence/manifest-summary.json`, `evidence/mcore-evidence.json`, `evidence/assets-evidence.json`, `evidence/zip-inventory.tsv`, etc.).
- **Verified static facts:** target `27,051,632` bytes SHA-256 `e0826416…` signed v1/v2/v3 by `CN=pro` cert SHA-256 `f134a629…`; manifest `com.xxxx.seconding` 3.6.8 (368), minSdk 21, target/compile 34, 657 components, 38 permissions, 10 plugin namespaces × 10 process slots; 3 DEX files (classes/classes2/mcore) and 10 ELF entries; packed target `libcrashlytics.so`/`libcrashlytics32.so` have `.rodata/.text/.mytext/.plt` as `SHT_NOBITS` at file offset 0, while `libcrashlytics-tranpoline.so` are normal PROGBITS with `JNI_OnLoad`/`vmInterpret`/`cacheInitial`; embedded `assets/sdk/mcore.jar` holds `com.excelliance.kxqp.platform` DEX + `libkxqpplatform.so`/`libzvmhelper*.so`.
- **Decoded literals:** all `1,829` XOR call sites decoded → `1,163` unique plaintexts, `0` empty, `168` files.
- **Behavior evidence:** `34` line-checked static claims, `214` JADX source citations, `195` decoded-literal references covering MainApp/NativeUtil/ProNEngine/PClient, Welcome/APSplash/Login, remote config, NativeCloud limits, resell/billing, auto-play, core process/mcore bridge, engine bridge, guest loader, utils/data models; static only, not verified in-game.
- **Verification:** `build_app_behavior_evidence.py` validation exit `0` (`OK claims=34 citations=214 literals=195`); target APK SHA-256/signature/check evidence recorded; `android-devices.db` `PRAGMA integrity_check=ok` (34,056 rows); no target APK modification/install/execution and no APK build.

### `2026-12-24` — `v24-fortress` Multi-Process Telemetry Clobber Fix (`P01` `WAIT` vs Main 8BP `BLOCKED`/`SAFE`)
- **Live Device Finding (`192.168.18.186:42999`):**
  - `stealth_cfg_s1.properties` confirmed the main `com.miniclip.eightballpool` process (`PID 8848`) achieved `fortressAb=BLOCKED`, `fortressOv=SAFE`, `fortressId=A1+AID+3GAID`, `errCount=0`, and `1` completed win.
  - However, Excelliance/mcore also kept a secondary helper process (`com.xxxx.seconding:platform.gameplugin.P01`, `PID 12244`) that did not load 8BP's `Anybrain`/`mSAxU1` classes, causing `P01`'s watchdog to overwrite `fortressAb`/`fortressOv` on disk back to `WAIT`.
- **Changed:**
  - `P00FortressShield.java`: added `shouldPublishTelemetry()` gating `StealthConfig.recordFortressStatus()` so secondary helper processes without resolved 8BP classes (`WAIT`) never clobber an active `BLOCKED`/`MUTED`/`SAFE` status on disk.
  - `tests/v23_apex_audit.py`: added Section `15e` regression tests verifying `shouldPublishTelemetry()` blocks `WAIT` overwrites while allowing main 8BP telemetry updates.
- **Verification:** `618/618` offline checks (`107` v23 + `438` v22 + `25` v21 + `48` v20; `3.502 us/tick`) + static `Table Choice` guard PASS; rebuilt `releases/AimKing-free-v23-apex-signed.apk` (`27.45 MB`, SHA-256 `1ac58f3119facba6eb3c8acd54fddf28e70380854f549d574b1f42ccfdbc6ec5`, exit `0`); installed on OPPO CPH2637 (`Success`, `MATCH=True`).

### `2026-12-24` — `v24-fortress` Exhaustive 18-DEX Sweep + Arxan Overlay Shield + 3-Channel GAID + ClearData Vault Bootstrap
- **Swept all 18 DEXes of 8BP `56.36.3` (`base.apk`) + OPPO CPH2637 Android 16 `framework.jar` and closed all 7 remaining gaps:**
  1. **Digital.ai / Arxan Overlay Detector (`classes14.dex`: `hfa4g2.lMWC27.mSAxU1` + `hfa4g2.s8JwB5.eG2Tj5`):** neutralized `sent_overlay_event = true`, `registered = true`, and stripped any `mSAxU1` callback from `eG2Tj5$gfLgM9.INSTANCE.motionEventsCallbackList` so `MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED` (caused by AimKing's floating overlay) never invokes `miPwr7.nGxDk4()` (`OV:SAFE`).
  2. **All 3 Miniclip GAID Channels Isolated (`classes3.dex`):** added `cocojava.mAdvertisingID` (`cocojava$2`) and `MCGoliathWrapper.instance.advertisingID` (`MCGoliathWrapper$1`) alongside `charon.utils.SystemUtils.uniqueID` (`ID:A<slot>+AID+3GAID`).
  3. **Per-Slot Goliath Cache File Isolation:** set `MCGoliathWrapper.goliathFile = "mcgoliath_info_s" + slot + ".goliath"`.
  4. **Android 16 (API 36) Verified `Settings$Secure` Priming:** primed `mProviderHolder.mContentProvider` (`UNSUPPORTED`) via public `getString(cr, "default_input_method")` so real `android_id` is never cached in `mValues` (`BLOCKED`), wrapped under `mLock`, and evicted `"android_id"` from `mGenerationTrackers`.
  5. **Post-Clear-Data Cold-Boot Vault Auto-Bootstrap (`P00FortressShield.bootstrapVaultIfMissing()`):** prevents `NO_VAULT` real-ID leak if 8BP launches right after Clear Data before the Stealth tab is opened.
  6. **Reversible `Build.*` Snapshot/Restore:** snapshots all 13 original `Build.*` fields before first spoof and restores them cleanly when switching to `REAL` or toggling `P00 ID: REAL`.
  7. **Live `fortressOv` Telemetry:** persisted to `stealth_cfg_s*.properties` and surfaced in `InGameStealthUi` (`AB:.. OV:.. ID:..`) + `tools/live_monitor.py` (CLI & Web UI).
- **Verification:** `616/616` offline checks via `python tests/run_all_audits.py` (`105` v23 including Sections 15c/15d + `438` v22 + `25` v21 + `48` v20; hot-path `4.031 us/tick`) + static `Table Choice` guard PASS; rebuilt `releases/AimKing-free-v23-apex-signed.apk` (`27.45 MB`, SHA-256 `49381318382403c542bf6939fb9567a67a4172293651b01514a38dcac2d4a62d`, exit `0`); installed via wireless ADB on OPPO CPH2637 (`192.168.18.186:42999`, `Success`, `MATCH=True`). Live in-game match verification is pending next play session.

### `2026-12-24` — `v24-fortress` Ban-Vector Closure (Miniclip Charon GAID + Guest ClassLoader + Release-Matched `Build.*` + Safe-Play Lock)
- **Verified Ban Vectors Closed:**
  1. **Miniclip Google Advertising ID (GAID) leak (`com.miniclip.charon.utils.SystemUtils$2 @ 0x525f18`):** bytecode proved `SystemUtils.deviceID()` fetches the real phone GAID via `AdvertisingIdClient.getAdvertisingIdInfo().getId()` into `SystemUtils.uniqueID` whenever Play Services is available — linking fresh accounts to banned accounts even when `ANDROID_ID` is spoofed. Added `deriveSlotGaid()` (deterministic RFC-4122 UUIDv4 per Vault slot) + `enforceCharonGaidSpoof()` (`initialized=true`, `uniqueID=slotGaid`, status `A<slot>+AID+GAID`).
  2. **8BP Guest `ClassLoader` + 100ms Fast-Boot Watchdog (`P00FortressShield.java`):** upgraded `resolveGuestClass()` to walk `ActivityThread.mPackages["com.miniclip.eightballpool"]` (`LoadedApk.getClassLoader()`), `mAllApplications`, and `mActivities` so `mcore.jar` sandbox isolation never hides `Anybrain` or `SystemUtils`; added `100ms` fast-boot polling during the first 15s of `P00` launch to beat `Anybrain.init(Activity)`.
  3. **Cross-Field `Build.FINGERPRINT` vs Android 16 `Build.VERSION.RELEASE` Mismatch (`P00FortressShield.java`):** aligned `FINGERPRINT` dynamically to runtime `Build.VERSION.RELEASE` (`"16"` -> `BP2A.250605.031`) and also spoofed `Build.ID`, `DISPLAY`, `BOOTLOADER`, `TAGS` (`release-keys`), and `TYPE` (`user`) so no OPPO `CPH2637` strings leak alongside `DeviceInfo.operatingSystemVersion()`.
  4. **AutoPlay Safe-Play Hard Lock (`AutoPlayHumanizer.java`):** resolved `LOO/lI1I1I1.liIiLIlLil` (verified bit 5 = Global Mode / Real Gesture) and hard-locked `Fast Mode = false` + `Real Gesture = true` during Human AutoPlay ticks so accidental native UI toggles can never fire instant non-gesture shots.
- **Verification:** `610/610` offline checks via `python tests/run_all_audits.py` (`99` v23 including Section 15b GAID UUIDv4, `MockCharonSystemUtils`, Android 16 `FINGERPRINT`, and `SafePlayTestGate` + `438` v22 + `25` v21 + `48` v20; hot-path `4.556 us/tick`) + static `Table Choice` guard PASS; rebuilt `releases/AimKing-free-v23-apex-signed.apk` (`27.44 MB`, SHA-256 `46603f6bbb50ca84cd61816392a9246c02a62a6e2e23094aa88ae015ad55fae6`, exit `0`); installed via wireless ADB on OPPO CPH2637 (`192.168.18.186:42999`, `Success`, `MATCH=True`). Live in-game match verification is pending next play session.

### `2026-12-24` — `v24-fortress` Deep Hardening Pass (5 Runtime Gaps Closed for Android 16 / 8BP `56.36.3`)
- **Gaps Found & Patched:**
  1. **Process-birth boot hook + AutoQueue-OFF coverage (`MemDumper.java` + `P00FortressShield.onProcessInit()`):** previously ran only inside `AqTuner.tune()` (too late for 8BP login `Build.*`/`ANDROID_ID` reads and dead when AutoQueue is OFF). Now fires inside `MainApp.<clinit>()` via `MemDumper.start()` before 8BP `Application.onCreate()` + maintains a lightweight 1.5s daemon watchdog (`P00FortressWatch`) exclusively inside `:platform.gameplugin.P00`.
  2. **Android 12–16 `IContentProvider` `Proxy` + honest read-back verification (`P00FortressShield.java`):** previously only wrote `mValues` (which Android 12–16 `mGenerationTracker` clears on first cache miss!) and swallowed exceptions. Now wraps `Settings$Secure.sNameValueCache.mProviderHolder.mContentProvider` via `Proxy` intercepting `GET_secure`/`android_id` across Android 8–16, updates `mValues`, and verifies via real `Settings.Secure.getString()` read-back (`A1+AID` vs `A1+BOOT`/`A1+BUILD`, pure-Java reflection so `v20_smart_audit.py` stays `android.jar`-free).
  3. **Pre-init `Anybrain.init()` kill-switch (`P00FortressShield.java`):** bytecode analysis of `com.miniclip.mcanybrain.Anybrain.init(Activity)` (`classes3.dex`) proved `libanybrainSDK.so` is only loaded when `!initializing && !initialized`. Pre-setting `initialized=true`, `loadedLibrary=false`, `shouldRegisterTouches=false`, and `loadLibraryCountDown.countDown()` prevents `libanybrainSDK.so` (both touch capture AND NDK `ASensorManager` Accel/Gyro streaming) from loading at all (`AB:BLOCKED`), with automatic post-init `shouldRegisterTouches(false)` fallback (`AB:MUTED`).
  4. **Cross-process live telemetry (`StealthConfig.java`, `InGameStealthUi.java`, `tools/live_monitor.py`):** persisted `fortressAb` and `fortressId` (write-on-change only) and surfaced them in the in-game Stealth tab (`tvIdentity`) and both CLI + Web UI modes of `tools/live_monitor.py`.
  5. **Immediate `:lbcore` toggle sync + build assertions (`P00FortressShield.java`, `build_v23.py`):** added `StealthConfig.reloadIfDiskChanged(nowMs)` in `onTick()` and `classes3.dex` assertions for `Lcom/akfree/P00FortressShield;` and `Anybrain:`.
- **Verification:** `python -m py_compile tools/live_monitor.py` exit `0`; `605/605` offline checks via `python tests/run_all_audits.py` (`94` v23 including pre-init `MockAnybrainPreInit`, Android 11–16 `IContentProvider` matcher, and `fortressAb`/`fortressId` persistence + `438` v22 + `25` v21 + `48` v20; hot-path `4.637 us/tick`) + static `Table Choice` guard PASS; rebuilt `releases/AimKing-free-v23-apex-signed.apk` (`27.44 MB`, SHA-256 `b2186efcc14a1c03ff70f90434af12bb29db66b2358e388122a06475c069e5c0`, exit `0`); installed via wireless ADB on OPPO CPH2637 (`192.168.18.186:42999`, `Success`, `MATCH=True`). Live in-game match verification is pending next play session.

### `2026-12-24` — `v24-fortress` Anti-Ban Hardening (Anybrain Shield + P00 Per-Slot Identity + Account Aging)
- **Added:** `v5work/dumper/com/akfree/P00FortressShield.java` (runs exclusively inside `:platform.gameplugin.P00`, zero edits to `libgame-*.so` or `libanybrainSDK.so` so `libloader.so` Arxan checksums stay 100% intact):
  - **Anybrain AI Biometrics Shield:** reflectively calls `com.miniclip.mcanybrain.Anybrain.shouldRegisterTouches(false)` (and sets static field `shouldRegisterTouches = false`), throttled to `750ms` in-match / `4000ms` in lobby so match-start re-enable is muted immediately before synthetic AutoPlay `MotionEvent`s stream to `deeep-storage.anybrain.gg`.
  - **Per-Slot `P00` Device Identity Spoofer:** reads the active Account Vault slot (`1..3`) from `humanizer_vault.properties`; when the slot is not `REAL_DEVICE`, applies coherent `android.os.Build.*` (`MODEL`, `BRAND`, `MANUFACTURER`, `DEVICE`, `PRODUCT`, `BOARD`, `HARDWARE`, `FINGERPRINT`) and injects a deterministic 16-hex `android_id` into `Settings$Secure.sNameValueCache` (`mValues`) inside `:platform.gameplugin.P00`.
- **Changed:**
  - `StealthConfig.java`: added `anybrainShieldEnabled` (`true`), `p00IdentitySpoofEnabled` (`true`), `accountAgingEnabled` (`true`), `accountActiveDays` (`1`, auto-increments on day rollover), and `effectiveDailyCap()` (Day 1 = `15`, Day 2 = `24`, Day 3+ = `dailyMatchCap`, respecting `0` = OFF).
  - `AqTuner.java`: wired `P00FortressShield.onTick(nowMs, inMatch)` inside `tune()` and switched daily cap enforcement to `StealthConfig.effectiveDailyCap()`.
  - `SmartAutoQueueBrain.java`: tightened rolling-20G `WR Governor` ceiling from `72%` to `62%` when `accountAgingEnabled == true`.
  - `InGameStealthUi.java`: added `Anybrain: MUTE/OFF`, `P00 ID: SPOOF/REAL`, and `Aging: D<n>/OFF` pill toggles in Card 4 (preserving native `Table Choice` 100% untouched) and reset `accountActiveDays = 1` on `Rotate ID`.
  - `tests/v20_smart_audit.py`, `v21_ultimate_audit.py`, `v22_human_audit.py`, `v23_apex_audit.py`: added `P00FortressShield.java` to compile lists and added 12 unit tests (Section 15) verifying `deriveSlotAndroidId`, `buildCoherentFingerprint`, `enforceAnybrainShield` with `MockAnybrain`, `effectiveDailyCap()` ramp, and config persistence.
- **Verification:** `602/602` offline checks via `python tests/run_all_audits.py` (`91` v23 + `438` v22 + `25` v21 + `48` v20; hot-path `2.643 us/tick`; Monte Carlo `19/20` profitable, `0/20` ruined, avg `21.51M`) + static regression guard PASS; rebuilt `releases/AimKing-free-v23-apex-signed.apk` (`27.44 MB`, SHA-256 `89e105cf1a5bf3b0fc57d26da0dc8956d6b3e6ad8970c3f1e3406771ea06cde6`, exit `0`); installed via wireless ADB on OPPO CPH2637 (`192.168.18.186:42999`, `Success`, `MATCH=True`). Live in-game match verification is pending next play session.

### `2026-12-24` — Deep Forensic Analysis of 8 Ball Pool `56.36.3` Anti-Ban Stack (`libanybrainSDK.so` + `libloader.so` + `PlayIntegrity`)
- **Documented:** `research/re/miniclip_56363_anticheat_analysis.md` (read-only extraction from OPPO CPH2637 `192.168.18.186:42999`, `com.miniclip.eightballpool` `56.36.3` `versionCode=4100`).
- **Verified Findings:**
  - **`libwhack.so` does NOT exist in 8BP `56.36.3`** (`0` hits across `base.apk`, `split_config.arm64_v8a.apk`, and `libgame_dump.so`) — `king-mc-3.6.8`'s `nativeInitWCore @ 0x1a922c` hook is legacy/unused on `56.36.3`.
  - **Miniclip's real `56.36.3` anti-cheat stack has 4 pillars:**
    1. **`libanybrainSDK.so` (`7.68 MB`, Anybrain AI Biometrics):** streams `MobileTouchEventsProto` (`AnybrainTouchCallback @ 0x30a418`: `deviceName, action, pointerId, x, y, pressure, size`) + live NDK `ASensorManager` **Accelerometer & Gyroscope** (`MobileSensorEventsProto`) per match (`AnybrainStartMatch`/`StopMatch`, `AnybrainSetUserId`) over HTTP/2 to `deeep-storage.anybrain.gg`, controlled by `FeatureABTestManager.mm` (`isAnybrainActive`). **`king-mc-3.6.8` has `0` references to Anybrain** — synthetic AutoPlay touches flow straight into Anybrain while a stationary phone produces zero Accel/Gyro motion.
    2. **`libloader.so` (`7.65 MB`, Digital.ai/Arxan `antamp_integrity_main_run`):** validates `libgame-*.so` checksums from `assets/a0rjgdfbjd8fhfglkew6/...` + `/proc/` + `checkIsDebuggable` (already bypassed by `king-mc`'s read-only RAM access + `mcore.jar`).
    3. **Play Integrity (`PlayIntegrityProviderNativeBridge`):** handled by `king-mc`'s `PMSB` (`com.android.vending`) + GMS proxy hooks.
    4. **Server-side match stats + device/IP linking:** `Humanizer` does not spoof `P00` `ANDROID_ID`/`Build.*`.

### `2026-12-24` — Deep Offline RE Analysis of Official `king-mc-3.6.8.apk`
- **Documented:** `research/re/king_mc_368_ori_analysis.md` (complete offline diff of official `c:\Users\acera\Downloads\king-mc-3.6.8.apk` vs `v23-apex`; phone untouched).
- **Verified Findings:**
  - `assets/sdk/mcore.jar` (`7.21 MB`, Excelliance `com.excelliance.kxqp` virtual sandbox + `libkxqpplatform.so`), `assets/android-devices.db` (`34,056` rows, `com.jaredrummler.android.device` UI lookup only — not a spoofer), GLSL shaders, and `libcrashlytics32.so` are **100% byte-identical** to official.
  - Only **6 official core classes** in `classes2.dex` were modified by the crack (`WelcomeActivity.applyLocalVipAndOffsets` injecting a hardcoded 376-char double-Base64 / 208-byte `eball_nativedata` blob, `APBaseActivity`, `auto/IIi1i`, `utils/OoOOoOooo.IliI()` version check forced `true`, `view/ilI1I`, plus our `MainApp` hook), alongside **95 bytes** in `libcrashlytics-tranpoline.so` `.rodata` (`nmmedit` VM bytecode) and an unpacked `8.93 MB` `libcrashlytics.so` memory dump (vs `5.78 MB` packed official).

### `2026-12-24` — Fix Blank `Table Choice` After Clear Data + Remove Auto `Fast Mode` Exposure + Forensic Diff vs Official `king-mc-3.6.8.apk`
- **Root Causes Fixed:**
  1. **Blank `Table Choice` panel after Clear Data (`InGameStealthUi.java`):** `hideUnusedNativeControls()` hid `0x7f0a0074` (`Highest Table / Random Tables`) and `0x7f0a0084` (`Maximum Table`) whenever `smartAutoQueueEnabled=true`; after Clear Data, native AimKing defaults to `Highest Table` with the table-checkbox list (`0x7f0a0099`) `View.GONE`, leaving `Table Choice` completely blank. Removed hiding of `0x7f0a0074` / `0x7f0a0084` (keeping only vendor reseller/Telegram links hidden) and added a static regression guard in `tests/v23_apex_audit.py`.
  2. **High-risk Auto `Fast Mode = true` & sub-second `0.45s` bot cadence (`AutoPlayHumanizer.java`):** removed automatic `Fast Mode = true` activation in both `CLUTCH (<=9.5s)` and `oppIsBot` modes (strictly preserving `savedUserFastMode`), and raised `oppIsBot` thinking pause from `0.45s..0.85s` to natural brisk human pacing (`1.15s..1.95s`) with `Spin <= 10%` instead of hard `0`.
- **Forensic Comparison vs Original `king-mc-3.6.8.apk`:**
  - `assets/sdk/mcore.jar` (`7.21 MB`), `assets/android-devices.db`, and `libcrashlytics32.so` are byte-identical to official.
  - `lib/arm64-v8a/libcrashlytics.so` is packed in official (`5.78 MB`) vs unpacked memory dump in cracked (`8.93 MB`); `libcrashlytics-tranpoline.so` has 95 patched nmmedit VM bytes; cracked DEX adds `com.zaka.king.ZakaAuth`/`ZakaShield` and bypasses online `NJchetoGameData::initUserData` server payloads.
  - Verified `com.akfree.Humanizer` is only called by AimKing auth (`PalAuthClient`/`ZakaAuth`), NOT by 8 Ball Pool — it does not spoof 8BP hardware/OS fingerprints.
- **Verification:** `python tests/run_all_audits.py` passed (`80` v23 + `438` v22 + `25` v21 + `48` v20 = `591` checks + static `Table Choice` guard, exit `0`); `python build_v23.py` succeeded (`27.43 MB`, SHA-256 `d30b650b6a363141a3aa01ca87ac7efdb3720c312da1dbd2b7d49c35345626ec`, exit `0`); installed via USB ADB (`Y5JRRKIRSSEYRKMV`) with byte-for-byte SHA-256 match (`MATCH=True`).

### `2026-12-23` — Human-Readable Indonesian Monitor & Built-in Local Web UI (`tools/live_monitor.py --web`)
- **Changed:**
  - `tools/live_monitor.py`: rewrote terminal labels into plain human-readable Indonesian (`Saldo Sekarang`, `Batas Taruhan`, `Strategi Otak`, `Tingkat Panas`, `Risiko Pool Cheater`, `Kondisi Meja`, `Error Sistem`), and added a built-in zero-dependency local Web UI (`--web`, `http://127.0.0.1:8787`, auto-opens browser) featuring live balance & rate cards, active strategy & break-probability meter, per-table matrix, 24-hour activity bar chart, inline SVG live balance sparkline, recent match feed, and clean ADB reconnect banner.
  - Observed live in-game verification on OPPO CPH2637 (`15:49:39 WIB`, build `f88ad370...`): Slot 1 running `Flat 50% (Anti All-In)`, `53,080` coins (`+12.35K` from `40.73K`), `20K` actively played (`9` plays, `81.7%` own-break WR), `Heat 39/100`, `Pool 0%`, and `Error Sistem: Normal (0)`.

### `2026-12-23` — Production Hardening & Doc Hygiene Pass (Error Telemetry, Stale Comments, `HANDOFF.md` Sync, Production vs Experimental Boundary)
- **Changed:**
  - **Non-blocking error telemetry:** added `StealthConfig.recordError(String tag, Throwable t)` (`errCount` + `<=80`-char `lastErr`, persisted in `stealth_cfg_s*.properties`, cleared on `resetSessionAndCooldown()`, zero crash risk) and wired critical catch blocks in `StealthConfig`, `AqTuner`, `SmartAutoQueueBrain`, `AutoPlayHumanizer`, and `GameMemoryProbe`; surfaced `Errs=` in `tools/live_monitor.py`.
  - **Removed contradictory stale comments:** fixed `AqTuner.java` header (`tableSelection=0 -> tableSelection=1`), `smarter_aim/autoqueue_planner.py` docstring (`out[3]`/`out[14]` semantics verified from ARM64 disassembly), and `SmartAutoQueueBrain.java` save header (`v22 -> v23`).
  - **Honest production vs experimental labeling & heuristic caveats:** synced `HANDOFF.md` fully to `v23-apex` (removed stale `v19`/`v22` sections and pre-reorganization paths), explicitly labeled `SmarterAimEngine.java` (direct-shot Java subset) & `ShotOverlayController.java` (opt-in GLES scaffold) as experimental/partial across Javadocs, `README.md`, and `HANDOFF.md`, and clarified that `UEBA Heat`/`ShadowPool`/`WR Gov` are local risk heuristics and offline Monte Carlo validates internal logic consistency rather than guaranteeing live profit or ban immunity.
  - **Committed clean Python tooling updates:** `build_v23.py` (`--api 26`, temp `cls3`, `_require`), `tools/live_monitor.py` (9-Ball, `Flat` cap display, `Errs` telemetry, safe parsing), and `smarter_aim/` (`physics.py`, `planner.py`, `verify_live_frame.py`, `calibrate.py`, `autoqueue_planner.py`).
  - `tests/v23_apex_audit.py`: added 3 regression checks (`14e`) for `StealthConfig.recordError` sanitization, persistence, and reset (`590/590` total checks).
- **Device Install & Verification:** `adb install -r releases/AimKing-free-v23-apex-signed.apk` succeeded (`Success`, exit `0` via wireless ADB `192.168.18.186:40405` on OPPO CPH2637, `lastUpdateTime=2026-12-23 15:38:17`, SHA-256 `f88ad370e40ca5d954054cb734156f4de2f1779ace2030bba9e5650b4ccf3bf1`).

### `2026-12-23` — `v23-apex` Flat Anti-All-In Ceilings (`Flat 50% / 65% / 75%`) + Full 17-File Codebase Audit Fixes
- **Live OPPO CPH2637 log analysis (`08:34–11:03 WIB`, Slot 1 Guest):**
  - Rebounded from `730 -> 40,730` coins across `59` matches (`48W / 11L`, `81.4%` WR) with `Risk Cap: 50%`; confirmed `20K` (`tier 5`) actively played (`+2` wins in hour 10, `denEma[5]` dropped `0.459 -> 0.050`), zero phantom `tier 4` losses (`plays[4]` unchanged at `8`), and zero `tier 0` self-quarantine.
  - Uncovered a live **`WR Gov` infinite `SHIELD` loop** (`11:03` state: `wr20=85%`, `heat=78`, `pBrk=0.333`, `lastTier=1`, `prevTier=0`, `burns=0`): when `WR Gov` sent a match to `SHIELD` and opponent broke, `consecutiveBurns` reset to `0`, immediately re-triggering `wrGovernorTriggered` back-to-back on `100`/`200` indefinitely.
- **Full 17-file zero-exception audit fixes + feature:**
  1. **Flat Anti-All-In Risk Cap (`Flat 50% / 65% / 75%`):** encoded as `-50`, `-65`, `-75` in `StealthConfig.smartRiskPct`, exposed in `InGameStealthUi.RISK_CAPS` (`6%..50% -> Flat 50% / 65% / 75% -> OFF`), and enforced in `SmartAutoQueueBrain.decideV21()` (fixed max bet % without Kelly/Warmup/PROBE slicing, while blocking 99% all-in bets and obeying lower native `userCoinPct`).
  2. **`SmartAutoQueueBrain.java`:** persisted `lastRecordedMode` (`g8.lastMode`) and guarded `wrGovernorTriggered` with `st.lastRecordedMode != MODE_SHIELD` so `WR Gov` cools at most 1 match before returning to EV tables.
  3. **`ShotOverlayController.java`:** fixed inverted `recordPaths` flag in `planBestShots(..., false)` that returned `null` cue/target trajectory arrays for the GLES 3D overlay.
  4. **`ShotOverlayRenderer.java`:** replaced per-frame `ByteBuffer.allocateDirect()` in `drawPolyline()` with a reusable growable direct `FloatBuffer` on the GL thread.
  5. **`InGameStealthUi.java`:** made `Rotate ID` reset `dayStartCoins`, `sessionPeakCoins`, `sessionMatches`, and `SmartAutoQueueBrain.resetBreakCycle()` (matching `Use Real ID`).
  6. **`AqTuner.java`:** invalidated `pinnedTier` on non-match lobby coin changes (`>= 50` coins from Victory Boxes/gifts/spends) so table eligibility updates immediately.
  7. **`AutoPlayHumanizer.java`:** released held think pauses immediately if `remainingTurnSec <= SAFE_THINK_FLOOR_SEC` (`11.5s`).
  8. **`GameMemoryProbe.java`:** guarded the first `600ms` of a fresh turn against stale `< 10.0s` previous-turn clock readings (`+0x698`).
  9. **`tools/Humanizer.java`:** replaced `Math.abs(r.nextInt()) % PROFILES.length` (`Integer.MIN_VALUE` negative-index trap) with `r.nextInt(PROFILES.length)` and rebuilt `classes.dex` (`--rebuild-dex1`).
- **Verification:** `python tests/run_all_audits.py` passed `587/587` (`76` v23 + `438` v22 + `25` v21 + `48` v20; `4.105 us/tick`; Monte Carlo `21.51M` avg, `19/20` profitable, `0/20` ruined); `python build_v23.py --rebuild-dex1` built & verified `releases/AimKing-free-v23-apex-signed.apk` (`27.43 MB`, exit `0`); uploaded to GitHub Release `v23-apex`; `adb install -r releases/AimKing-free-v23-apex-signed.apk` succeeded (`Success`, exit `0` via wireless ADB `192.168.18.186:40405` on OPPO CPH2637).

### `2026-12-23` — `v23-apex` Live-Telemetry Hardening (20K Unfreeze & Micro-Bankroll Ladder, Two-Speed Break Detector, Anti-Phantom Lobby Spend Guard, SHIELD Isolation, Peak Resync, PC Live Monitor)
- **Root causes observed across 16m–39m live OPPO CPH2637 Slot 1 Guest session (`06:47–07:26 WIB`, `27.48K -> 45.68K`, matches `#60–#79`):**
  1. **Phantom `tier 4` (`15K*`) loss from non-table lobby coin spend (Match `#71`, `#79`):** a `-50` / non-table lobby deduction when `pinnedTier == -1` set `inMatch = true` with stale legacy `aq_stats_s1.txt` `lastTier = 4`, triggering fake `<42s` fast-loss (`rFst=1`), `curLossStreak=1`, `denEma[4]=0.338`, and `hourCheats[7]++`.
  2. **`20K` (`tier 5`, Bet `10K`) permanently frozen on `40K–45.68K` bankroll even with `Risk Cap: OFF`:** stale `denEma[5]=0.459` & `winOpp[5]=23%` never decayed after quarantine expired (`quar[5]=60`), yielding `-11.4%` ROI so `5K` (`+61.5%` ROI) starved `20K` indefinitely.
  3. **Slow break-regime recovery (`0/9` `STRIKE` matches):** `BREAK_DECAY = 0.94` took 12–15 matches to cross `62%` even during 5/5 (100%) consecutive alternating breaks (`#72–#76`).
  4. **Wasted break on `tier 1` (`200`) in Match `#74`:** `pinnedTier = 1` wasn't proactively invalidated when `GameMemoryProbe` latched opponent break during `#73`.
  5. **Cheap `SHIELD` burns (`100` / `200`) self-quarantining `tier 0` (`quar[0]=78`, `denEma[0]=0.609`) and inflating `ShadowPool` / `hourCheats`.**
  6. **Stale `dayStartCoins` / `sessionPeakCoins = 32,291,189` carried over from previous account onto `45.68K` Guest.**
- **Changed:**
  - `SmartAutoQueueBrain.java`: added Two-Speed Bayesian Break Predictor (`0.94` slow + `0.76` fast window `fAltMy/fAltOpp`), idle-tier time decay (`IDLE_DENIAL_RELAX=0.04`, `IDLE_WIN_RELAX=0.025` for unquarantined unplayed tiers), `STRIKE` climb exponent (`0.46` vs `0.38` in `PROBE`) + Micro-Bankroll Ladder (`<100K` clean step-up tier floor so `40K–45K` accounts actively play `20K`), and decoupled cheap `MODE_SHIELD` burns (`8-Ball tier <= 1`, `9-Ball tier == 0`) from quarantine, `denialRing20`, `fastLossRing20`, and `hrTierCheats`.
  - `AqTuner.java`: added Anti-Phantom Match Guard (`feeTier < 0` lobby spends never start `inMatch` or fallback to legacy `lastTier`; require `sawActiveGameThisMatch()` when probe is available for fallback `completedPrevLoss`), Pre-Lobby `pinnedTier` invalidation when `GameMemoryProbe` latches a new `provisionalBreak`, startup/idle auto-rebaseline of stale `>5x`/`>10x` `dayStartCoins` & `sessionPeakCoins`, and excluded cheap `MODE_SHIELD` burns from `hourCheats` & legacy `emaCheat`/`quarantineUntil`.
  - `tools/live_monitor.py`: added zero-dependency read-only PC live ADB telemetry dashboard (`--once` / `--interval 5`).
  - `tests/v23_apex_audit.py`: added 9 regression assertions covering all 6 fixes including exact `45.68K` phone-state `20K` selection (`573/573` total checks passing; Monte Carlo avg jumped `17.28M -> 21.51M`, `0/20` ruined; benchmark `4.242 us/tick`).
  - `README.md` & `NOTES.md`: updated docs & added Hard Invariant `#16`.
- **Verification & Device Install:** `python tests/run_all_audits.py` passed `573/573`; `python build_v23.py` built & verified `releases/AimKing-free-v23-apex-signed.apk` (`27.43 MB`, exit `0`); uploaded to GitHub Release `v23-apex`; `adb -s 192.168.18.186:40405 install -r releases/AimKing-free-v23-apex-signed.apk` succeeded (`Success`, exit `0` via wireless ADB on OPPO CPH2637).
- **Follow-up Fix (`dayStartCoins` on >90% high-stake table entry):** Removed the `>10x` rebaseline inside `AqTuner.syncCoinBaselines()` (which fired before `inMatch = true` during a valid `50,830 -> 830` `100K`-prize entry and overwrote `dayStartCoins=830`); kept startup mismatch rebaseline (`peakMismatch || startMismatch`) strictly inside `lastKnownCoin <= 0.0` and added regression test `13e` (`574/574` checks).

### `2026-12-21` — Isolated Commercial Rebrand Prototype (`prototype-rebrand/`)
- **Added (completely isolated from active AimKing build):**
  - `prototype-rebrand/CONCEPT.md` — end-to-end commercial UI revamp specification (`APEX CUE`), Neon PostgreSQL vs Firebase architectural comparison (recommending Neon PostgreSQL + Edge API + Ed25519 signed leases + AES-256-GCM server-delivered offsets), strict HWID/single-session security model, SQL DDL schema, and phased roadmap.
  - `prototype-rebrand/mockups/` — 3 Nano Banana UI concept mockups (`01_login_license_gate.jpg`, `02_launcher_dashboard.jpg`, `03_ingame_floating_hud.jpg`).

### `2026-12-21` — Docs update (`README.md` complete Stealth Tab & `Table Choice` reference)
- **Changed:** `README.md` — documented every button, mode, cooldown/pause trigger (`TILT BREAK`, `SHADOW POOL`, `STOP-LOSS`, `STREAK COOL`, `DAILY CAP`, `PROFIT CAP`), `Risk Cap 50%/OFF`, `SHIELD` Wait-for-Opp-Break guard, Prize-vs-Bet `Table Choice` mapping, and persistent timer behavior.

### `2026-12-21` — `v23-apex` UI fix (Stealth tab auto-refresh & ticker restart on floating overlay reopen)
- **Root cause observed on OPPO CPH2637 (`16:03`):** When the user minimized AimKing's floating menu (`X`), `liveTickerHolder` saw `!stealthPanel.isShown()` and stopped. Reopening the floating menu directly onto the already-selected `Stealth` tab did not re-invoke `tabBtn.onClick` or `onWindowFocusChanged`, leaving the status badge frozen on stale `"READY"` even while `stealth_cfg_s2.properties` held active `SHADOW POOL` (`cooldownUntilMs = 1797846273786`, 40m remaining).
- **Changed:**
  - `InGameStealthUi.java`: subclassed `tabBtn` to override `onVisibilityChanged`, `onWindowVisibilityChanged`, and `onAttachedToWindow` so every time the floating menu becomes `View.VISIBLE`, it immediately runs `StealthConfig.reloadIfDiskChanged` + `SmartAutoQueueBrain.reloadIfDiskChanged` + `refreshAll.run()` and restarts the 1s `liveTickerHolder`; switched the 1s refresher from throttled `reload(false)` to zero-lag `reloadIfDiskChanged`.
- **Verification:** `python tests/run_all_audits.py` passed `564/564` (`53` v23 + `438` v22 + `25` v21 + `48` v20; `3.560 us/tick`); `python build_v23.py` built & verified `releases/AimKing-free-v23-apex-signed.apk` (`27.43 MB`, exit `0`); `adb install -r releases\AimKing-free-v23-apex-signed.apk` succeeded (`Success`, exit `0` on `Y5JRRKIRSSEYRKMV`).

### `2026-12-21` — Post-Match Outcome Barrier (`Stale-Mask Re-Queue Race` fix) + workspace cleanup + cross-session invariants (#13, #14)
- **Root cause proven from OPPO CPH2637 live telemetry (`11:52`, `-10M` loss on `tier 15` 10M prize):**
  - Match 3 suffered a 1-turn denial on `tier 15` (`Bet 5M`), which mathematically quarantined `tier 15` (`denialEma = 0.398 >= 0.38`) and pushed hour 11 into `isHourHot(11) == true`.
  - However, during the `2500ms` `LOBBY_LOSS_GRACE_MS` wait, `AqTuner.tuneAt()` continued sending `"enabled":true` with the stale `tier 15` mask, allowing native `libcrashlytics.so` to immediately re-click `tier 15` for Match 4 BEFORE Match 3's loss & quarantine were recorded (proven by `g8.plays[15]=2`, `g8.lastTier=15`, `g8.prevTier=15`, yet `g8.stkN=1` via fallback `completedPrevLoss`).
- **Fixed:**
  - `AqTuner.java`: added Post-Match Outcome Barrier (`inMatch` + `didOpponentWinCounterIncrement()` or `vanishedAt > 0L` within `<= 15s` -> holds `"enabled":false` for `<= 1.2s` until `recordFullOutcomeAt()` updates quarantine/mask), tightened `LOBBY_LOSS_GRACE_MS` `2500ms -> 1200ms`, and kept zero synchronized overhead when `!inMatch`.
  - `GameMemoryProbe.java`: tightened in-match `POLL_INTERVAL_MS` `450ms -> 250ms` for faster post-match vanish detection.
  - `tests/v23_apex_audit.py`: added 3 regression checks proving `tuneAt()` holds `"enabled":false` upon vanish and never re-enters quarantined `tier 15` on resume.
- **Reorganized root directory** from 53 mixed items down to 7 clean folders (`releases/`, `research/`, `scripts/legacy/`, `smarter_aim/`, `tests/`, `tools/`, `v5work/`) + 7 core root files (zero data deleted; legacy APKs archived under `releases/archive/`, unpacked binaries under `research/unpacked/`, legacy scripts under `scripts/legacy/`, keystore moved to `tools/aimking.keystore`).
- **Updated paths:** `build_v23.py` (reads/writes `releases/` + `tools/aimking.keystore`), `smarter_aim/calibrate.py` (`research/unpacked/lib/libgame_dump.so`), `.gitignore`, `README.md`, and `NOTES.md`.
- **Added Hard Invariants #13 & #14** (test storage sub-directory isolation + strict escrow / Legendary Cue cashback / full win payout separation).
- **Verification:** `python tests/run_all_audits.py` passed `564/564` (`53` v23 + `438` v22 + `25` v21 + `48` v20; `4.807 us/tick`; Monte Carlo `20/20` profitable, `0/20` ruined, avg `17.28M`); `python build_v23.py` built & verified `releases/AimKing-free-v23-apex-signed.apk` (`27.43 MB`, exit `0`); `adb install -r releases/AimKing-free-v23-apex-signed.apk` succeeded (`Success`, exit `0` on `Y5JRRKIRSSEYRKMV`).

### `2026-12-21` — `v23-apex` deep-audit hardening (Legendary Cue cashback loss bug, escrow STOP-LOSS, high-stake entry, SHIELD lossStreak, instant guard-OFF unpause, `Stealth !` badge)
- **Root cause observed on OPPO CPH2637 (`11:21` after 2 losses without break):**
  1. `stopLossPct=25` paused AutoQueue (`pauseReason=STOP-LOSS`, 25m) after dropping from peak `38.36M` -> `27.96M` (`-27.1%`), with no sidebar indicator outside the Stealth tab.
  2. **Legendary Cue cashback misclassified as WIN:** losing `tier 17` (`20M` prize / `Bet 10M`) refunded `~21%` (`+2.098M` -> `27.96M`), which `AqTuner.observeTickAt()` treated as a WIN (`delta > 1.0`), poisoning `g8.winOppA[17]` (`1.0 -> 1.92`) and `curWinStreak=1`.
- **Additional 5 real bugs fixed during persistent full-codebase audit:**
  3. `AqTuner.observeTickAt()` fallback `completedPrevLoss` evaluated `STOP-LOSS` using post-escrow `coinsLong` instead of pre-bet `coinsLong + absFee`.
  4. `AqTuner.observeTickAt()` `>5x`/`<0.2x` account-switch detector could falsely treat high-stake `>80%` match entries (e.g. `25M` Berlin on `29M` with `Risk Cap: OFF`) as an account switch. Excluded valid table entry fees via `identifyTierFromFee`.
  5. `AqTuner.recordFullOutcomeAt()` incremented `lossStreak` on deliberate cheap `MODE_SHIELD` burn losses (`100..5K`), risking `0.82x` Kelly penalty and 1-real-loss `TILT BREAK`.
  6. `AqTuner.tuneAt()` now invalidates `pinnedTier` whenever resuming from `memoPaused`.
  7. `InGameStealthUi.java`: turning `Stop-Loss`, `Anti-Stk`, `Tilt`, or `PoolGrd` OFF now immediately clears its active pause cooldown; sidebar tab shows amber `"Stealth !"` whenever any Stealth pause is active. Also cleared `provisionalBreak` on fresh reset reload in `SmartAutoQueueBrain.reloadAt()`.
- **Verification:** `python tests/run_all_audits.py` passed `561/561` (`50` v23 + `438` v22 + `25` v21 + `48` v20; `4.159 us/tick`; Monte Carlo `20/20` profitable, `0/20` ruined, avg `17.28M`); `python build_v23.py` built & verified `AimKing-free-v23-apex-signed.apk` (`27.43 MB`, exit `0`); `adb install -r AimKing-free-v23-apex-signed.apk` succeeded (`Success`, exit `0` on `Y5JRRKIRSSEYRKMV`).

### `2026-12-21` — `v23-apex` upgrade (`SHIELD Wait-for-Opp-Break Guard` + full codebase audit fixes + permanent Git commit rule)
- **Full 7-module Java audit findings fixed:**
  1. `SmartAutoQueueBrain.reloadAt()` did not clear `hrTierPlays`/`hrTierCheats` before parsing, allowing stale pre-reset cheater heatmap cells to survive cross-process `Reset AI Brain` (observed live in `aq_brain_s2.properties`). Fixed via `clearHeatmap()` before reload.
  2. `GameMemoryProbe.pollIfDue()` updated `maxOppTurns` before evaluating `snap.oppTurns > maxOppTurns` (tautologically `false`), keeping `curIsMyTurn = true` at opponent turn start until opponent shot. Fixed by capturing `prevMaxOppTurns` beforehand.
  3. `AqTuner.tuneAt()` armed `lobbyLockAtMs` even when raw native JSON had `"enabled":false`, risking false `slowQueue` inflation while AutoQueue was toggled OFF. Guarded with `!cfg.contains("\"enabled\":false")`.
- **Feature added:**
  - `SmartAutoQueueBrain.java`: implemented **SHIELD Wait-for-Opp-Break Guard** (`pAfterOpp >= 0.62`, holds cheap `SHIELD` up to max `4` consecutive burns when we unexpectedly get OUR break on `100..5K`, immediately resets `consecutiveBurns = 0` and fires big-table `STRIKE` the moment opponent takes their break on `SHIELD`, and auto-escapes at `4` burns so it can never loop forever).
  - `AGENTS.md`, `GEMINI.md`, `NOTES.md`: enshrined permanent mandatory `git commit` + `git push origin main` + Release APK upload rule.
  - `tests/v23_apex_audit.py`: added regression tests for SHIELD wait-for-opp-break / 4-burn escape, heatmap reset reload, and `GameMemoryProbe` opponent-turn transition (`552` total checks).
- **Verification:** `python tests/run_all_audits.py` passed `552/552` (`41` v23 + `438` v22 + `25` v21 + `48` v20; `8.261 us/tick`; Monte Carlo `20/20` profitable, `0/20` ruined, avg `17.28M`); `python build_v23.py` built & verified `AimKing-free-v23-apex-signed.apk` (`27.43 MB`, exit `0`); `adb install -r AimKing-free-v23-apex-signed.apk` succeeded (`Success`, exit `0` on `Y5JRRKIRSSEYRKMV`).

### `2026-12-21` — `v23-apex` feature (`Risk Cap: 50%` & `Risk Cap: OFF`)
- **Changed:**
  - `InGameStealthUi.java`: expanded `RISK_CAPS` cycle to `{ 6, 12, 20, 35, 50, 0 }` and updated button label/style to display `Risk Cap: OFF` when `smartRiskPct == 0`.
  - `StealthConfig.java`: preserved `smartRiskPct == 0` (`OFF`) across reload instead of clamping `<= 0` back to `2%`.
  - `SmartAutoQueueBrain.java`: raised active cap ceiling from `40%` to `50%`, bypassed Smart Kelly / Warmup / PROBE fee slicing when `baseRiskPct <= 0` (directly obeying native `userCoinPct` Coin Limit), and raised `hud.risk` reload clamp to `100%`.
  - `tests/v23_apex_audit.py`: added 6 regression assertions verifying `50%` & `0` (`OFF`) persistence, full `50%` cap reachability, `OFF` honoring `userCoinPct=100%` and `userCoinPct=35%`.
- **Verification:** `python tests/run_all_audits.py` passed `546/546` (`35` v23 + `438` v22 + `25` v21 + `48` v20; `3.068 us/tick`; Monte Carlo `20/20` profitable, `0/20` ruined, avg `19.09M`); `python build_v23.py` built & verified `AimKing-free-v23-apex-signed.apk` (`27.43 MB`, exit `0`). Not installed on device yet (user playing).

### `2026-12-21` — `v23-apex` fix (`REGULAR_MASK_8BALL` locked-table filter, cross-process `Reset Break` sync, HUD Prize+Bet)
- **Root causes verified:**
  1. `libcrashlytics.so @ 0x585cc8` has 7 special/Pro/Event 8-Ball tiers (`bit 4 M95/15K`, `bit 7 M28/150K`, `bit 11 M96/1.5M`, `bit 16 M97/15M`, `bit 20 M29/150M`, `bit 21 M716/200M`, `bit 22 M717/2B`). Selecting any of these (especially `bit 11 M96/1.5M` during Warmup on 30M bankroll) triggered `"Autoqueue Already stopped. Selected tables are not unlocked for this account."`.
  2. AimKing `Table Choice` buttons show **Prize Pool**, not Bet (`Bet = Prize / 2`): button `500K` (bit 9) is Bet `250K`, while button `1M` (bit 10) is Bet `500K`.
  3. Cross-process desync between `:lbcore` (`InGameStealthUi` `Reset Break` / `Reset AI Brain`) and `P00` (`AqTuner.winStreak` / `lossStreak` / `SmartAutoQueueBrain` RAM state) plus `dailyMatches >= dailyMatchCap - 2` not resetting on `Reset Break` could immediately trigger `STREAK COOL` / `DAILY CAP` / `SHADOW POOL` (`"enabled":false`) right after a win.
- **Changed:**
  - `SmartAutoQueueBrain.java`: added `REGULAR_MASK_8BALL = 0x000EF56F` filter in `decideV21()` (fallback only if user checks solely special tables), added `reloadIfDiskChanged(long)`, and updated `getHudSummary()` to display both Prize and Bet (e.g. `STRIKE -> 2M (Bet 1M)`).
  - `StealthConfig.java`: added `reloadIfDiskChanged(long)` and updated `resetSessionAndCooldown()` to clear `dailyMatches` when within 2 matches of `dailyMatchCap` and reset `dayStartCoins` when >=80% of `dailyProfitCapCoins`.
  - `AqTuner.java`: called `StealthConfig.reloadIfDiskChanged` + `SmartAutoQueueBrain.reloadIfDiskChanged` at the top of `recordFullOutcomeAt()`, synced `winStreak`/`lossStreak` from `StealthConfig.curWinStreak`/`curLossStreak` on every reload, and applied `REGULAR_MASK_8BALL` in legacy safe mode.
- **Verification:** `540/540` offline checks via `python tests/run_all_audits.py` (`29` v23 + `438` v22 + `25` v21 + `48` v20; `3.718 us/tick`; Monte Carlo `20/20` profitable, `0/20` ruined, avg `19.09M`); rebuilt & verified `AimKing-free-v23-apex-signed.apk` (`27.43 MB`, `zipalign` + `apksigner verify` exit `0`), installed on `Y5JRRKIRSSEYRKMV` (`OPPO CPH2637`) at `2026-12-21 09:00` (`Success`, exit `0`).
- **Repo durability:** Promoted all 4 audit suites into tracked `tests/` (`tests/run_all_audits.py`, `v20_smart_audit.py`, `v21_ultimate_audit.py`, `v22_human_audit.py`, `v23_apex_audit.py`) and added Hard Invariants #10 (`:lbcore` ↔ `P00` `reloadIfDiskChanged` sync) and #11 (`REGULAR_MASK_8BALL`).

### `2026-12-21` — `v23-apex` critical fix (`effectiveConfigVersion` native cache-buster)
- **Root cause proven via ARM64 disassembly (`libcrashlytics.so @ 0x2298cc..0x229900`):** `NJchetoAutoQueueEngine::tick` compares `arg2` (`long configVersion` = `p1` from `OoOOoOooo.liIllLL`) against `[x20 + 0x2ef0]` and branches to `0x229954` (skipping `bl 0x228944` JSON parsing!) whenever `configVersion` is unchanged. Because `p1` only incremented when the user tapped AimKing's native UI, every dynamic table switch (`STRIKE <-> SHIELD`, multi-tier rotation) and every stealth pause (`"enabled":false` for `STREAK COOL` / `SHADOW POOL`) from `AqTuner.tune()` was ignored by native until manual reset — explaining repeated 8x `200`, 5x `5M`, and 3x `1M` streaks!
- **Changed:**
  - `AqTuner.java`: added `trackEmitted()` (`emittedCfgEpoch++` only when emitted JSON changes) + `effectiveConfigVersion(long baseVersion)`.
  - `build_v23.py`: patched `com/engine/e/OoOOoOooo.smali` inside `classes.dex` to pass `AqTuner.effectiveConfigVersion(p1)` into `nativeAutoQueueTick` (`v2, v3`) and asserted `effectiveConfigVersion` in `classes.dex`.
- **Verification:** `534/534` offline checks (`23` v23 including cache-busting contract tests + `438` v22 + `25` v21 + `48` v20; `4.747 us/tick`); rebuilt & verified `AimKing-free-v23-apex-signed.apk` (`27.43 MB`, `zipalign` + `apksigner verify` exit `0`), installed on `Y5JRRKIRSSEYRKMV` at `2026-12-21 08:08:23` (`Success`, exit `0`).

### `2026-12-21` — `v23-apex` fix (`Multi-Tier Rotation & SlowQueue Guard`)
- **Root cause observed on OPPO CPH2637 (`aq_brain_s2.properties`):**
  1. Steep `Math.pow(fee, 0.72)` utility + weak `0.78` anti-repeat + high `0.68 * u1` runner-up threshold caused `pickEvTier()` to lock onto the single highest tier below `feeLimit` (`2M`/1M bet at 15M, `5M`/2.5M bet at 30.78M) instead of rotating across nearby profitable tiers.
  2. `activeSlowQueue` fired (`15s..90s`) even when sitting idle in lobby before manual entry, inflating Shadow-Pool score (`+12` per match -> `76` false-positive `SHADOW POOL`).
- **Changed:**
  - `SmartAutoQueueBrain.java`: switched `pickEvTier()` to concave `Math.pow(fee, 0.38)` + strong anti-repeat (`0.48` lastTier, `0.15` double-repeat, `0.78` prevTier) + weighted Top-3 sampling (`u >= 0.58 * u1`), and reduced `slowQueue` Shadow-Pool weight from `12` to `8`.
  - `AqTuner.java`: tightened `activeSlowQueue` to `22s..65s` only when `pinnedTier >= 0` (AutoQueue actively pinning).
- **Verification:** `531/531` offline checks (`20` v23 including new anti-single-table-lock test verifying `>=3` distinct tables & `maxRunSame <= 2` + `438` v22 + `25` v21 + `48` v20; `4.348 us/tick`; `19/20` Monte Carlo profitable, `0/20` ruined, avg `17.34M` vs Old Random `5.88M` / `15` ruined); rebuilt `AimKing-free-v23-apex-signed.apk` (`27.43 MB`) and installed to `Y5JRRKIRSSEYRKMV` (`Success`).

### `2026-12-21` — `v23-apex` (`be95d2c`) — Apex Mastermind + Clean UI
- **Added:** `build_v23.py`, `AimKing-free-v23-apex-signed.apk` (`27.43 MB`, Release `v23-apex`, installed on `Y5JRRKIRSSEYRKMV`).
- **Changed:**
  - `AutoPlayHumanizer.java`: upgraded to `onMatchTickV23` controlling verified `LOO/lI1I1I1` fields (`liI1lll11`, `OOOOOo00` Random Spin %, `i1LI1LI` Fast Mode) with `CLUTCH` (`<=9.5s` Spin=0 + Fast), `COUNTER-BOT` (`<1.65s/sh`), and `MIRROR HUMAN` pacing + exact user-baseline restoration.
  - `SmartAutoQueueBrain.java`: Break-Preserving `WR Gov` (never diverts strong `>=62%` our-break turns into `SHIELD`), Smooth Dynamic Kelly (fixes `4.68%` chokehold that trapped 30M+ bankrolls on 2M/1M-bet tables), and realistic bank-8-ball prior penalty on `tier >= 19` (Berlin 50M+).
  - `AqTuner.java` & `GameMemoryProbe.java`: wired live opponent style/cadence to `AutoPlayHumanizer` and recorded detected bot opponents into `(Hour × Tier)` heatmap even on wins.
  - `StealthConfig.java` & `InGameStealthUi.java`: added `smartNativeAutoPlay` (`AutoSpin: AUTO/LOCK`), upgraded card header to `APEX AI & HUMAN STEALTH (v23)`, and added `hideUnusedNativeControls()` to hide superseded `Highest/Random Table`, `Maximum Table`, `Tables Below Highest`, and vendor `Links/Resellers/Telegram`.
  - `README.md` & `HANDOFF.md`: updated for `v23-apex`.
- **Verification:** `529/529` offline checks (`18` v23 + `438` v22 + `25` v21 + `48` v20; Monte Carlo `20/20` profitable avg `21.06M` vs Old Random `5.88M` with `15/20` ruined); `zipalign` + `apksigner verify` + `adb install -r` exit `0`.

### `2026-12-21` — `v22-human` (`aa46fa6` -> `1d8a364` -> `86ec8b8` -> `ffc420e`) — Human Mastermind & Live Field Fixes
- **Added:** `AutoPlayHumanizer.java`, `build_v22.py`, `README.md`.
- **Key fixes discovered via live OPPO CPH2637 testing:**
  - `1d8a364`: fixed `coins == 0L` startup `Long.MAX_VALUE` bug (capped `<= 10K` until first `out[6]` balance tick), removed jerky `"enabled":false` lobby breather, and hardened `GameMemoryProbe` against non-plugin scanning and match-2 hitching.
  - `86ec8b8`: fixed `tableSelection` from `0` to `1` after ARM64 disassembly at `0x2294f8` proved `0` (*Highest Table*) ignored `tables8BallMask` and forced Berlin `50M`.
  - `ffc420e`: added live 1-second cooldown ticker in `InGameStealthUi` (fixes frozen `STREAK COOL` timer display), instant `SHIELD` escape if we unexpectedly get our break on a burn table, and prevented stale `MODE_SHIELD` inheritance when `pinnedTier < 0`.

### `2026-12-20` — `v21-ultimate` (`1656e2d`), `v20-smart` (`8413f0d`), `v19-stealth` (`b0651a1`)
- `v19-stealth`: dedicated 4th sidebar tab `Stealth`, coherent 16-device 3-slot Account Vault, Profit Cap / Stop-Loss / Anti-Streak / Tilt / Cheater-Hour Shield, restored `0x2a10d4=0x1e6a1001` (`0.25s`), stopped mutating `out[3]`/`out[14]`.
- `v20-smart`: `GameMemoryProbe.java` + `SmartAutoQueueBrain.java` (23 8-Ball / 9 9-Ball tables, Bayesian Break-Cycle, UCB1/CRRA EV, Kelly sizing, immediate lobby-return loss detection).
- `v21-ultimate`: `Humanizer.bindRealDevice()` (`Use Real ID`), UEBA Stealth Heat `0–100`, rolling 20G WR Governor, Shadow-Pool Canary (`PoolGrd`), 24×23 sparse heatmap, Session Warmup.
