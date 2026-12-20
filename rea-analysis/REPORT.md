# AimKing 3.6.8-r372 — verified static reverse engineering

## Result

This report covers the exact APK supplied at `C:\Users\acera\Downloads\Projects\rea\AimKing-3.6.8-r372.apk`, not any of the separately named patched/free APK variants. I used the local **Reverse Engineer Anything (REA) 7.2.0** workflow from the ohmypi/omp skill instructions, its approved JADX 0.8.0 provider, existing Android signature tools, and independent Python/ELF/Capstone checks.

The app is an Android host and virtualization shell. It has a relatively small host package name, a large native-protected engine, and many proxy components for running games in separate processes. No complete embedded game APK or IL2CPP libraries was identified in the root archive inventory. Java decompilation alone is insufficient: important lifecycle and worker methods are themselves native.

All findings below are **static observations or derived code analysis**, not runtime verification.

## 1. Artifact identity and integrity

| Property | Verified value |
|---|---|
| Package | `com.xxxx.seconding` |
| Display label | `AimKing01` |
| Version | `3.6.8`, version code `368` |
| APK bytes | `27,138,733` |
| APK SHA-256 | `91e05d3f5c7ea9de95925963aed1ce9fc0dc89d6254b6a1a8e46e7fe714ef531` |
| Minimum / target Android API | `21` / `34` |
| Archive members | `1,216` |

The copy under `Downloads\Projects\aim` has the same SHA-256 as the APK in the user-selected `Downloads\Projects\rea` folder.

`ZipFile.testzip()` returned no corrupt entry. Android `apksigner verify --verbose --print-certs` exited **0** and reported successful v1, v2, and v3 signature verification; v3.1, v4, and SourceStamp were absent. One signer was found:

- Distinguished name: `CN=AimKing Mod, O=AIMXCORE, C=US`.
- Certificate SHA-256: `38ef6dc004d80d2cbe0e5a7426761b361808835abddacde4e746468481cfd7d3`.
- RSA key: 2,048 bits.

This validates signature consistency and coverage, **not the authenticated identity of the software producer**. The verifier warns that various `META-INF/*.version` metadata entries are not protected by the signature; it does not report failure of the APK's overall v2/v3 verification.

REA's preceding signature inspection identified the same digest and signer but explicitly did not cryptographically verify it; the independent `apksigner` result closes that specific gap.

## 2. App structure

The decoded manifest identifies:

- Application class: `com.hj.assistpro.MainApp`.
- Exported launcher: `com.hj.assistpro.activity.WelcomeActivity`.
- Main activity: `com.hj.assistpro.activity.APMainActivity`.
- Game proxy code under `com.excelliance.kxqp.platform.proxy.*`, running in `:platform.gameplugin*` processes.
- An embedded `assets/sdk/mcore.jar`, 7,218,181 bytes, SHA-256 `cf24993ec23149efafb8bc7962139858ad64e126c264d3bbaaa985d65f5a239c`. It contains one DEX with 4,356 class definitions. It is a separately loaded container package and is not included in REA's root-APK class inventory.

REA/JADX reports **7,516 top-level classes** in the root APK. Independent DEX-header parsing found 8,878 class definitions in `classes.dex` and 4,139 in `classes2.dex`, totaling **13,017 definitions**. The latter count includes nested/synthetic definitions; it is not interchangeable with JADX's top-level class count.

The root-DEX JNI scan covered 81,367 methods and found **1,453 native declarations**. The separately embedded engine JAR is outside that root-DEX scan.

The full decoded manifest contains 659 declarations: 330 activities, 105 receivers, 115 services, and 109 providers. Of these, 621 explicitly set `exported="true"`. REA's first component view was capped at 512 rows, so that first view is not a complete inventory. Most Excelliance proxy declarations require `com.xxxx.seconding.assist` as a component permission. The root APK manifest does **not** define that permission with a `<permission>` element or specify its protection level; observing this does not prove that an unauthorized caller can use the components at runtime.

### Privileged/declarative behavior

The app requests, among other permissions: overlay display, background-process killing, usage statistics, requesting package installation/deletion, broad external-storage management, write-settings, notifications, wake locks, Bluetooth, and audio recording. These are requests, not proof of user grants or actual use.

The manifest explicitly sets `usesCleartextTraffic="true"`, `requestLegacyExternalStorage="true"`, and `allowBackup="false"`. Cleartext permission is a platform allowance, not proof that a particular endpoint actually received traffic.

## 3. Protection and native loading

`com.nmmedit.protect.NativeUtil.<clinit>` was recovered as smali with:

```smali
const-string v0, "crashlytics-tranpoline"
invoke-static {v0}, Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V
```

`com.hj.assistpro.MainApp.<clinit>` invokes `com.nmmedit.protect.NativeUtil.classesInit0(0x5a)` before initializing its fields. `MainApp.onCreate()` is marked by JADX as `native_method`, with no Java body available.

The two 64-bit native files are ordinary ARM64, little-endian ELF images at rest:

- `lib/arm64-v8a/libcrashlytics.so`, 8,932,632 bytes, SHA-256 `5fee049bf22b1c9ac051306f8a2ca838b3370fa7ee56a01233163686cdd1ff3a`.
- `lib/arm64-v8a/libcrashlytics-tranpoline.so`, 1,403,544 bytes, SHA-256 `d7a1b62f1945cf36f896d21d183f6c399a20873b1665890800468327e48e9efb`.

The main 64-bit library has one dynamic export, `JNI_OnLoad` at ELF RVA `0x16be70`. Its other native functions are not named dynamic exports.

## 4. Build-specific native map

The authoritative selected native map is [aimking-arm64-jni-map.json](aimking-arm64-jni-map.json). It preserves each exact class/method/descriptor, method index, static candidate function RVA, **separate file offset**, table slot relocations, source library digest, and coverage caveats. Address values are ELF-relative virtual addresses before any runtime load base is added; none is a measured runtime virtual address.

Four selected `com.aimline.pro.norecord.BallDataNative` methods have static registration-table candidates in ARM64 `libcrashlytics.so`. Their names and descriptors agree exactly:

| Method | ELF function RVA |
|---|---|
| `nativePhysicsBlocked()Z` | `0x165d04` |
| `nativeRealGestureReport(JJIFF)V` | `0x165c7c` |
| `nativeRealGestureClaim(JJ)Z` | `0x165cd0` |
| `nativeAutoQueueTick(...)[D` | `0x165d0c` |

The static table is at ELF RVA `0x585678` in `.data.rel.ro`. REA's native-library tables and relocations are only partially recoverable, and runtime-built tables, obfuscated strings, and dynamically loaded code are excluded. Therefore a matching candidate does **not** prove a completed `RegisterNatives` call or runtime invocation.

The saved raw REA evidence is [aimking-jni-gestures.evidence.json](aimking-jni-gestures.evidence.json).

## 5. Selected native behavior

### `nativePhysicsBlocked`

Independent Capstone disassembly of the original function entry yields exactly:

```asm
0x00165d04: mov w0, wzr
0x00165d08: ret
```

For this exact library image, that JNI entry returns Java boolean `false`. This was not observed on a running device.

### Gesture claim and the separate `0.25` timing function

The claim wrapper calls internal RVA `0x2a16fc`. That routine checks a native object before allowing a claim:

- A zero 32-bit field at `+0x48`.
- Two 64-bit fields at `+0x28` and `+0x30` match its two 64-bit identifiers.
- A 32-bit field at `+0x3c` equals 4, and a 32-bit field at `+0x38` is zero.
- Bytes at `+0x60` and `+0x64` are zero; the byte at `+0xa0` is nonzero.
- A return value from an as-yet unnamed function at RVA `0x540380` is converted to double and divided by `1,000,000,000.0`; it must compare less than or equal to the double at object offset `+0x98`.

On the time comparison's success path it stores byte `1` at object offset `+0x60` and returns true; failure paths return false. The object structure names, clock source, timestamp units before division, and logical meaning of the numeric state codes remain unknown.

The JNI report wrapper tail-branches to RVA `0x2a12a4`. That routine checks the first identifier, rejects non-finite floating-point inputs, updates mode/state fields and the two float values, and returns through another helper. It is a distinct function from the block containing the frequently cited timing constant:

- Exception-unwind FDE range for the routine containing `0.25`: **`0x2a0ed8..0x2a1278`**.
- FDE range for the JNI report core at `0x2a12a4`: **`0x2a12a4..0x2a1400`**.
- A full static direct-branch scan found **no direct branch caller** to `0x2a0ed8`.

Inside that first, separate routine, the observed sequence converts a native clock-like value to double, divides by `1,000,000,000.0`, adds `0.25`, and stores it in a double field at `+0x98`. Therefore **`0.25` is a real hard-coded duration-like constant at RVA `0x2a10d4`, but this static analysis does not establish that its write is part of `nativeRealGestureReport` or validate an earlier gesture patch's runtime effect**. Pointer/callback-based invocation and paths beyond the analyzed basic blocks are not ruled out. Do not merge the two FDE ranges into a single guessed function.

### AutoQueue workflow

REA found one direct Java/DEX caller of `nativeAutoQueueTick`:

`com.engine.e.OoOOoOooo.liIllLL(J, Activity, String, int, long, boolean, float, float, boolean, int, int, String, int, Class)`.

Its recovered smali shows that it:

1. Builds a six-bit mask from six boolean fields using weights 1, 2, 4, 8, 16, and 32.
2. Checks activity identity/validity and other instance flags before invoking the native method.
3. Accepts a null-or-nonnull `double[]` result. A worker-start branch requires at least 17 elements, `((int) result[last] & 0x8) == 0`, and `result[4] == 0.0`, plus unchanged generation/activity state and additional lifecycle flags.
4. When those checks pass, starts `new Thread(new com.engine.e.OoO())` if needed.
5. Posts `com.engine.e.liIiII` carrying the native result to an Android handler.

Both `com.engine.e.OoO.run()` and `com.engine.e.liIiII.run()` are native methods with no Java implementation available. Consequently, the downstream interpretation of the double array is **not recovered by Java decompilation**. The method name suggests AutoQueue behavior, but the static caller alone does not establish every gameplay or matchmaking action, delay unit, or array-element meaning.

REA found no direct caller of `nativeRealGestureReport` in its root-DEX using-node graph. That does not prove the function is unused; reflection, dynamic dispatch, native invocation, or coverage limits remain possible. The search does not establish runtime absence.

## 6. What is and is not included

Included in this session:

- Fingerprint-bound package identity and original-input APK matching.
- Full decoded manifest, with separately counted components.
- Root-DEX/native declaration coverage.
- Verified cryptographic APK signature using existing Android tooling.
- Exact static JNI table candidates for four selected methods.
- Independent ARM64 entry-byte, function-boundary, selected call-flow, and timing-constant checks.
- Main application initialization, AutoQueue caller, and selected lifecycle/native coverage.

Not established here:

- Execution, Android UI behavior, game behavior, network activity, login/license decisions, or endpoint usage.
- The whole native control flow, hidden/dynamically built tables, runtime-loaded code, or the full `mcore.jar` engine.
- The contents/meaning of the full native state object, AutoQueue result fields, or native lifecycle methods.
- A semantic connection between the separate `0.25` timing function and the JNI gesture-report core.
- In-game verification of any previously supplied `HANDOFF.md`, patch, pointer, physics, or gameplay claims. Those historical claims were kept separate from this report rather than accepted without checking.

The shortest next check for the timing question is an owned test-device trace that captures actual invocation of `0x2a0ed8`, its caller, and the same native object's `+0x98` value before and after a report/claim sequence. The current runtime load base is unknown. Full native reconstruction would need a native decompiler/analysis engine or an equivalent validated control-flow lifter; none was silently claimed to be available.

## 7. Saved artifacts and reproducibility

All of these are read-only analysis outputs; no APK was patched, signed, installed, or executed.

- [android.evidence.json](aimking-3.6.8-r372-android.evidence.json): decoded package, permissions, components, and manifest text.
- [aimking-jni-gestures.evidence.json](aimking-jni-gestures.evidence.json): full REA root-native inventory and selected bindings.
- [aimking-arm64-jni-map.json](aimking-arm64-jni-map.json): compact build-specific native map with address conventions and caveats.
- [MainApp-clinit.evidence.json](MainApp-clinit.evidence.json): recovered class static initializer.
- [MainApp-onCreate.evidence.json](MainApp-onCreate.evidence.json): native-method coverage limitation.
- [BallDataNative-class.evidence.json](BallDataNative-class.evidence.json): native wrapper inventory.
- [AutoQueueTick-references.evidence.json](AutoQueueTick-references.evidence.json): statically discovered AutoQueue caller.
- [AutoQueue-caller.evidence.json](AutoQueue-caller.evidence.json): recovered caller smali.
- [AutoQueue-result-runnable.evidence.json](AutoQueue-result-runnable.evidence.json) and [AutoQueue-worker-runnable.evidence.json](AutoQueue-worker-runnable.evidence.json): native-method boundaries.
- [GestureReport-references.evidence.json](GestureReport-references.evidence.json): no direct root-DEX call sites, with its stated coverage limits.
- [NativeUtil-clinit.evidence.json](NativeUtil-clinit.evidence.json): explicit native-library loading.

Provider, approved locally at `tools\jadx-headless-mcp-0.8.0-all.jar`:

- Size: 42,644,877 bytes.
- Verified SHA-256: `4b9a01c23845c123c217840182d2b5f2c26a7ca20dec3d08810b310fc80a2372`.
- No global OMP registration or persistent REA provider configuration was changed.

REA's Windows guardian initially failed because the shell supplied `TEMP`/`TMP` as a drive-less `\tmp\...` path. Supplying a drive-absolute local Windows temporary directory only for the REA processes fixed it; the isolated guardian then exited 0.

Relevant commands, using the existing REA CLI and approved local JAR:

```powershell
$env:TEMP = Join-Path $env:LOCALAPPDATA 'Temp'
$env:TMP = $env:TEMP
$env:REA_JADX_MCP_JAR = Join-Path (Get-Location) 'tools\jadx-headless-mcp-0.8.0-all.jar'
$cli = 'C:\Users\acera\AppData\Local\npm-cache\_npx\9b9809298fe40d2c\node_modules\rea-agents\scripts\rea.mjs'
$apk = 'C:\Users\acera\Downloads\Projects\rea\AimKing-3.6.8-r372.apk'
node $cli inspect-android-package $apk --detail summary --evidence_output .\rea-analysis\aimking-3.6.8-r372-android.evidence.json --json
node $cli inspect-android-jni-bindings $apk --query '{\"method_names\":[\"nativeAutoQueueTick\",\"nativeRealGestureReport\",\"nativeRealGestureClaim\",\"nativePhysicsBlocked\"],\"abis\":[\"arm64-v8a\"]}' --detail summary --evidence_output .\rea-analysis\aimking-jni-gestures.evidence.json --json
& 'C:\Users\acera\tools\android-sdk\build-tools\35.0.0\apksigner.bat' verify --verbose --print-certs $apk
```

These exact package and JNI inspection commands exited 0 after the environment repair. The output paths do **not** overwrite existing evidence bundles; choose new paths if reproducing them.
