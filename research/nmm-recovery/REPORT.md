# Bounded current-phase result: NMM registration and mcore

## Target and bottom line

- Target APK: `C:\Users\acera\Downloads\king-mc-3.6.8.apk`, SHA-256 `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`.
- ARM64 ELF: APK member `lib/arm64-v8a/libcrashlytics-tranpoline.so`, SHA-256 `155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0`.
- **1,412/1,412 NMM-registered declarations are exactly registration-mapped, but source reconstruction is 0/1,412. All 1,412 declarations remain without reconstructed pre-transform Java/Dalvik bodies.** This declaration-level metric does not assert that every declaration originally had a Java body: some may have been native before protection.
- Three disjoint bodiless-native sets total **5,240**: 1,412 NMM declarations + 41 separate primary ordinary-JNI declarations + 3,787 mcore native declarations. This is not a claim that all 5,240 use NMM. The obsolete figure 2,910 must not be reused.
- Static analysis only. No runtime success, boot success, decoder correctness, or restored runnable APK is claimed.

## Independent scope and counts

Androguard 4.1.4 `EncodedMethod` enumeration independently asserted the native flag (`0x100`) and `code_off == 0`, then compared DEX class/name/prototype tuples with the exported map. Only insignificant prototype whitespace was normalized: the 452 initial differences all had the form `(Ljava/lang/Object; Ljava/lang/String;)` versus `(Ljava/lang/Object;Ljava/lang/String;)`. After normalization, **0 map-only and 0 DEX-only identities remain**. A separate raw-DEX parser independently decoded class data, method IDs, and static-initializer registration calls. Both parsers also count 11,797 mcore methods with DEX bodies.

| Set | Declarations | Native-bearing classes | Status |
|---|---:|---:|---|
| `classes.dex`, `classesInit0` | 651 | 127 | Fully registration-mapped; 0 Java semantic bodies recovered |
| `classes2.dex`, `classesInit0` | 117 | 38 | Fully registration-mapped; 0 Java semantic bodies recovered |
| `classes2.dex`, `classes2Init0` | 644 | 133 | Fully registration-mapped; 0 Java semantic bodies recovered |
| Primary NMM total | **1,412** | **298 registrations/classes** | 298/298 matched |
| Primary ordinary JNI, five classes | 41 | 5 | Outside `NativeUtil` NMM registration; implementations not recovered here |
| mcore embedded `classes.dex` | 3,787 | 1,134 | Separate native system; no `NativeUtil` registration sites |

The primary DEX files contain 1,453 native declarations in 303 classes: the 1,412 NMM-registered declarations plus 41 non-NMM JNI declarations. mcore contains 4,356 class definitions and 11,797 non-native methods with DEX bodies according to both parses. Its class-data contains `ApplicationProxy` and no `com.nmmedit.protect.NativeUtil` class. These counts refer to declarations, not JADX's incomplete source-file output.

The five ordinary-JNI classes and their **own declared** methods are:
- `Lcom/aimline/pro/client/ProNEngine;`: **24**.
- `Lcom/aimline/pro/norecord/BallDataNative;`: **8**.
- `Lcom/aimline/pro/jnihooklib/JniHook;`: **4**.
- `Lcom/aimline/pro/client/XUnwind;`: **3**.
- `Lcom/nmmedit/protect/NativeUtil;`: **2**.

There is no separate 38-method addition for `ProNEngine` in this scope; 38 was a broader/mixed-class census. The exact five-class total is 41.

## Actual NMM chain and verified registration layout

1. `NativeUtil.<clinit>` calls `System.loadLibrary("crashlytics-tranpoline")`. Its two bodiless native declarations are `classesInit0(I)V` and `classes2Init0(I)V`.
2. A protected class's visible `<clinit>` passes a literal integer to one of those functions. This argument indexes the ELF's class-registration array; it is **not** a DEX class/type index.
3. The ELF resolves the class name through its own string-index indirection and registers the method name/signature/native-pointer records. All addresses below are ELF RVAs, not file offsets.

| Registration path | Native function | Class table | Method-record base | String blob | String offsets | Class-ID indirection |
|---|---:|---:|---:|---:|---:|---:|
| `classesInit0` | `0x10ac4c` | `0x6bf38` | `0x14fec8` (file `0x14eec8`) | `0x6c6f4` | `0x81088` | `0x83f9c` |
| `classes2Init0` | `0xf284c` | `0x1a1d0` | `0x14d640` (file `0x14c640`) | `0x1a80c` | `0x2e530` | `0x316a0` |

The 12-byte class rows are `{class_string_index, first_method_record, count}`. The 16-byte method rows are `{name_index, signature_index, zero/padding, relocation-backed fnPtr}`. Slash-form native class names were normalized against DEX `L...;` descriptors.

Validation produced **1,412 unique full DEX method identities**, **1,412 unique nonzero native wrapper RVAs**, **298 matching class registrations**, and an actual empty error list. Independent Androguard verification agrees with every mapped identity. Coverage is exactly 651 + 117 + 644. Rejected provisional bases `0x191d0`, `0x1a1d0` for the first domain and `0x1a280` for the second are not used. This establishes the static registration map, not successful `JNI RegisterNatives` execution or VM semantics.

The matching ELF exports `JNI_OnLoad` at `0x128254` and `vmInterpret` at `0x1282e8` (size `0x5c74`). The interpreter prologue at `0x12835c` reads a 16-bit value, selects its low byte, loads an indirect target via `0x152ef8`, and branches at `0x128368`. This supports an interpreter-based replacement implementation. It does **not** decode any target method's original bytecode, register flow, exception regions, or instruction count.

## Source-proven `PClient` / `ProNEngine` calls

These are visible DEX statements, not guesses from similarly named dumped classes:

- `PClient.OOoOOoO(Context,String)` checks for `com.miniclip.eightballpool` and calls `ProNEngine.initEngine(String)` after visible client-interface setup.
- `PClient.liIiLIlLil(String,String,Application)` registers the visible lifecycle callback and then calls `ProNEngine.launchEngine(String)`.
- `ProNEngine.<clinit>` attempts to load `"crashlytics"` or `"crashlytics32"` (with a catch-all); this is distinct from `NativeUtil`'s `"crashlytics-tranpoline"`. The visible statements do not prove either library loaded successfully.
- `ProNEngine.initEngine(String)` builds runtime arguments and calls its own native `nativeInitEngine(...)` at smali line 666. Its `ApplicationInfo.nativeLibraryDir` extraction is at line 644.
- `ProNEngine.launchEngine(String)` similarly calls its own native `nativeLaunchEngine(...)` at smali line 948.
- The bodies of those native engine calls are not reconstructed in this Java/NMM phase.

No complete executed top-level `PClient -> MultBin` path is established. That proposed chain must not be repeated as fact.

## mcore: separate embedded loader

`assets/sdk/mcore.jar` is 7,218,181 bytes, SHA-256 `cf24993ec23149efafb8bc7962139858ad64e126c264d3bbaaa985d65f5a239c`. Its embedded `classes.dex` has SHA-256 `10b4be301da67790d0c7aa8cab0e69919627ee5718772dda6be5d8607f90dbb1`.

The static initializer of `com.excelliance.kxqp.platform.ApplicationProxy` has these source-proven steps:

1. It resolves resource marker `lib/atag/libkxqpplatform.so` through the class loader and finds the containing JAR. That ZIP member is a **zero-byte marker**, not the executable.
2. It prepares sibling cache directories, including `lib_kxqpplatform`; uses a cache lock and metadata; calls `gq.d(...)` for native extraction and `zz0.n(..., "classes.dex", "classes.dex")` for the DEX when the cache requires provisioning.
3. After requiring both native and DEX paths, it calls `System.load(nativePath)` followed by its bodiless native `nativeOnLoad(jarPath,dexPath)` at Java lines 418–419.
4. Its helper `c(...)` selects and extracts `libzvmhelper_64.so` or `libzvmhelper.so`. The visible `System.load(...)` in that helper is conditional, including the non-64-bit branch. Do not state that the 64-bit helper is always loaded there.
5. Real platform libraries are separately present under `lib/arm64-v8a`, `lib/armeabi`, and `lib/x86`. The presence of these assets and `libzvmhelper*` does not prove they are the same VM implementation as the NMM trampoline.

The app-side class `com.aimline.pro.client.core.mc.lI1I1I1` has `<clinit> -> NativeUtil.classesInit0(138)` and is in the exact NMM map. Its protected native implementation is not recovered, so the report does not invent the complete app-to-mcore runtime chain. The currently reviewed mcore `ib` is a certificate-list ASN.1 class and `v21` is a serialization helper; they are not evidence for a purported platform-loading bridge.

## JADX failures are a separate class of failure

- A retained primary-source failure is independently visible in `jadx/sources/oo0oO000Oo/liIiLIlLil.java:70`: `JadxOverflowException` from `RegionMakerVisitor`, followed by an emitted `Method not decompiled` placeholder at line 124. This is not one of the bodiless native declarations counted above.
- The current retained `mcore_jadx.log` finishes with `finished with errors, count: 6` and progress `1488 of 1492 (99%)`. It does not preserve a complete per-method error catalog; the source extraction is incomplete. The previously mentioned five named mcore failures and previous 28-primary-error total are therefore **not asserted as freshly verified listings** here.
- Neither decompiler-error category is silently included in, or subtracted from, the native-declaration totals.

## Exact unresolved boundary

- **Source reconstruction is 0 of the 1,412 NMM-registered declarations; all 1,412 pre-transform bodies remain unrecovered.** This is a strict no-invention result, not proof that all 1,412 had pre-transform Java bodies. No complete target-specific bytecode decoder, opcode-semantics validator, branch/exception reconstruction, or method stream-length recovery is complete.
- The 41 ordinary primary-JNI declarations and 3,787 mcore natives remain outside that NMM recovery total; their implementations were not semantically reconstructed in this bounded phase.
- The missing decoder boundary is the VM's argument/method-context structure: each wrapper has to lead to the method's encoded instruction stream and length, followed by low-byte opcode-dispatch semantics and control-flow validation. A registration-table entry alone does not expose that encoded stream. No target-specific decoder is claimed.

## Reproduction artifacts and constraints

All are temporary files under `C:\Users\acera\AppData\Local\Temp\ephs-dd45fef8`:

- `inventory.py` / `inventory.json`: direct DEX declaration and registration-call parser.
- `jni_registration.py` / `jni_registration.txt`: ARM64 ELF relocations, registration functions, and disassembly.
- `map_verified.py`: complete DEX-to-ELF mapping.
- `nmm_method_map_verified.csv`: all 1,412 exact method records, table/file RVAs, and wrappers.
- `nmm_class_map_verified.json`: all 298 class table rows.
- `nmm_validation_summary.json`: actual mapping error list, currently empty.
- `ordinary_jni_map.csv`: the disjoint 41 declarations and classes.
- `final_validate.py` / `final_validation.json`: independent Androguard census and final assertions.

Commands:
```text
python -X utf8 C:\Users\acera\AppData\Local\Temp\ephs-dd45fef8\inventory.py
python -X utf8 C:\Users\acera\AppData\Local\Temp\ephs-dd45fef8\map_verified.py
python -X utf8 C:\Users\acera\AppData\Local\Temp\ephs-dd45fef8\final_validate.py
```

The public `nmmp` checkout used only as a record-layout reference is at commit `c750a945ade66f85550bb233a832fa000295ef6f`. Target addresses and mappings above come from the supplied ARM64 ELF/DEX, not assumed upstream constants.

For this phase, the original `C:\Users\acera\Downloads\Projects\aim` is **not required anymore**. Validators and their inputs use only `C:\Users\acera\Downloads\king-mc-3.6.8.apk` and the temporary trees; earlier source-document review also used documentation under `aim-aim`. Retain `Temp\opencode\akre` for extracted sources and `Temp\ephs-dd45fef8` for mappings and reproducibility. The `nmmp-reference` checkout is optional for upstream layout comparisons, not a project dependency. Nothing elsewhere in another thread is certified by this statement.

No project/source files, APK, `NOTES.md`, or Git state were changed in this phase. No build, installation, APK execution, ADB/device action, or in-game verification was performed.
