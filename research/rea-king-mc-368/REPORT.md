# Static Reverse-Engineering Dossier — `king-mc-3.6.8.apk`

**Date:** 2026-12-24  
**Target:** `C:\Users\acera\Downloads\king-mc-3.6.8.apk` (AimKing 3.6.8, `com.xxxx.seconding`, versionCode `368`)  
**Scope:** static, read-only analysis of the exact APK file. The APK was not modified, patched, signed, installed or executed.

This dossier is deliberately independent of the earlier notes in `HANDOFF.md` and `research/re/king_mc_368_ori_analysis.md`. Every value below comes from a file or tool output captured in this dossier's `evidence/` directory, with the exception of decoded literals and line-checked JADX source excerpts whose paths and line numbers are recorded in the evidence files.

---

## 1. Target identity and signature

| Fact | Value |
|---|---|
| File size | `27,051,632` bytes |
| SHA-256 | `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd` |
| ZIP entries | `1,216` |
| Uncompressed total | `40,045,279` bytes |
| Compressed total | `26,911,180` bytes |
| Package | `com.xxxx.seconding` |
| Version | `3.6.8` (versionCode `368`) |
| Signing schemes | v1 JAR: true; v2: true; v3: true; v3.1: false; v4: false; SourceStamp: false |
| Signers | 1 |
| Signer DN | `CN=pro, OU=pro, O=pro, L=pro, ST=pro, C=pro` |
| Signer cert SHA-256 | `f134a62935ab181ff1e850f06c0e9f3d54a32468dc17d132d6fdfb0bb165bd28` |
| Signer key | RSA 2048 bits |

Sources: `evidence/artifact-hashes.json`, `evidence/zip-inventory.tsv`, `apksigner-verify.txt`.

`apksigner verify --verbose --print-certs` returned exit code `0` and verified v1, v2 and v3. The certificate SHA-256 above is distinct from the publisher certificates recorded for the repository's own rebuilt APKs (for example the archive r372 artifact and `AimKing-free-v23-apex-signed.apk`), so none of those builds or their offsets are treated as evidence about this file.

---

## 2. Method and evidence rules

- **Static extraction:** APK ZIP inventory and per-entry CRC32/SHA-256; apktool decode of resources and manifest; `apksigner` verification; DEX headers and method IDs; smali/baksmali and `dexdump` for native method declarations and `System.load*` call sites.
- **Native analysis:** `pyelftools` for ELF headers, program headers, section headers, dynamic tags, relocations and dynsym; manual SysV hash/DT_HASH parsing where section headers were stripped or modified; Capstone disassembly of mapped code; Unicorn emulation only where used to confirm instruction flow in the evidence generators. All symbol addresses and section facts are recorded in `evidence/native-elf-evidence.json` and annotated excerpts in `evidence/native-disasm-evidence.txt`.
- **Java analysis:** JADX headless decompilation into a temporary directory (`C:\Users\acera\AppData\Local\Temp\opencode\akre\jadx\sources`, 7,446 `.java` files; embedded mcore JADX output has 2,114 files, 2,060 of them under `com/excelliance`). JADX output is heavily virtualized and obfuscated; it is used only as static source where present, with every claim below pinned to exact source lines in `evidence/app-behavior-evidence.json`.
- **String decoding:** The APK's Java code XOR-masks many literals. Every `OOO00O0ooo.IIi1i.liIiLIlLil(byte[], byte[])`-style call site was decoded mechanically using the signed-byte `& 0xFF` rule. Result: `1,829` call sites across `168` files, `1,163` unique plaintexts, `0` empty results (`decrypted-strings.json`, `decrypted-strings.tsv`).
- **Line-checked claims:** `evidence/app-behavior-evidence.json` holds `34` claims, `214` source citations checked line-by-line against the extracted JADX sources, and `195` decoded-literal references checked against `decrypted-strings.json`. `evidence/app-behavior-evidence.tsv` is the compact tabular view.
- **REA metadata:** `king-mc-3.6.8-package.evidence.json` and `package-summary.json` are retained as supporting static metadata from the REA bridge. Their own limitations are explicit: decompiler observations are not runtime proof, and the REA component inventory is capacity-limited (512 declarations). Complete component counts below come from parsing the decoded APK manifest (`evidence/manifest-summary.json`, `evidence/manifest-components.tsv`).
- **Rule applied throughout:** decoded literals are data found in code, not proof that the containing code executed or that a network request succeeded. No runtime offset, vtable index, structure layout or function contract is asserted beyond what a static parser or disassembler actually recorded.

---

## 3. Manifest and component surface

Decoded manifest facts (`evidence/manifest-summary.json` and `apktool.yml`):

| Field | Value |
|---|---|
| Package | `com.xxxx.seconding` |
| Version name / code | `3.6.8` / `368` |
| minSdkVersion | `21` |
| targetSdkVersion | `34` |
| compileSdkVersion | `34` |
| Application class | `com.hj.assistpro.MainApp` |
| Launcher activity | `com.hj.assistpro.activity.WelcomeActivity` |
| App label | `AimKing01` |
| Theme | `@style/AppTheme` |
| App component factory | `androidx.core.app.CoreComponentFactory` |
| `allowBackup` | `false` |
| `extractNativeLibs` | `true` |
| `usesCleartextTraffic` | `true` |
| `requestLegacyExternalStorage` | `true` |

**Permissions:** 38 `<uses-permission>` declarations, including `INTERNET`, `ACCESS_NETWORK_STATE`, `WAKE_LOCK`, `SYSTEM_ALERT_WINDOW`, `PACKAGE_USAGE_STATS`, `RECORD_AUDIO`, `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_SPECIAL_USE`, `MANAGE_EXTERNAL_STORAGE`, `READ/WRITE_EXTERNAL_STORAGE`, `READ_MEDIA_IMAGES`, `READ_MEDIA_VIDEO`, `READ_MEDIA_AUDIO`, `BLUETOOTH`, `BLUETOOTH_CONNECT`, `NFC`, `WRITE_SETTINGS`, `com.android.vending.BILLING`, `com.google.android.c2dm.permission.RECEIVE`, and the 8 Ball Pool / Carrom-permission entries listed in `evidence/manifest-permissions.tsv`.

**Components:** `657` declarations total.

| Kind | Total | Exported true | Exported false | Exported unspecified |
|---|---:|---:|---:|---:|
| activity | 328 | 311 | 4 | 13 |
| service | 115 | 104 | 8 | 3 |
| receiver | 105 | 102 | 3 | 0 |
| provider | 109 | 104 | 5 | 0 |

**Namespace distribution (all 657 components):**

| Class-name prefix | Count |
|---|---:|
| `com.excelliance.kxqp.platform` | 612 |
| `com.hj.assistpro` | 18 |
| `com.aimline.pro` | 8 |
| `com.google.firebase` | 7 |
| `com.google.android` | 7 |
| `com.core.loadering` | 2 |
| `com.aim.appupdate` | 2 |
| `androidx.core.content` | 1 |

The 612 `com.excelliance.kxqp.platform` declarations cover 10 plugin namespaces (`gameplugin` through `gameplugin9`) with 100 process slots `:platform.gameplugin*.P00` through `P09` and 100 `ContentProviderProxy` providers. Other provider authorities include the app FileProvider (`com.xxxx.seconding.fileProvider`), Firebase init provider, `BinderProvider`, `MainBinderProvider`, `WXBinderProvider`, `UIWrapperProvider`, `PluginManagerProvider` and `TrampolineProvider`; the full list is in `evidence/manifest-components.tsv`. The decoded manifest preserves all of these; the REA summary's 512-component capacity limit is why this dossier uses the direct manifest parse for counts.

---

## 4. DEX layout and virtualization markers

| DEX | Size | SHA-256 | String IDs | Type IDs | Proto IDs | Field IDs | Method IDs | Class defs |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| `classes.dex` | 7,844,452 | `0117bf5fa49303c2f7ef763ca9a864d0c92934901112fc5627f69dcb29d27636` | 43,821 | 10,671 | 14,319 | 54,565 | 60,018 | 8,878 |
| `classes2.dex` | 4,850,716 | `d9f4de509fc6b47ce4595020df66d86110e2ea814f55585a91403f306d87172a` | 21,717 | 5,353 | 8,790 | 28,506 | 31,674 | 4,117 |
| mcore `classes.dex` | 4,412,892 | `10b4be301da67790d0c7aa8cab0e69919627ee5718772dda6be5d8607f90dbb1` | 16,410 | 5,076 | 3,292 | 7,709 | 18,635 | 4,356 |

Sources: `evidence/dex-headers.json`, `evidence/mcore-evidence.json`, `evidence/mcore-jar-entries.tsv`.

**Native-method and class-initializer census:**

| DEX | Native methods | Native-bearing classes | `classesInit0` call sites | `classes2Init0` call sites | `System.load*` call sites |
|---|---:|---:|---:|---:|---:|
| `classes.dex` | 692 | 132 | 127 | 0 | 2 |
| `classes2.dex` | 761 | 171 | 38 | 133 | 0 |
| mcore `classes.dex` | 3,787 | 1,134 | 0 | 0 | 2 |

Sources: `evidence/native-methods-summary-{classes,classes2,mcore}.json`, `evidence/native-methods-{classes,classes2,mcore}.tsv`, `evidence/class-init-sites-*.tsv`, `evidence/system-load-sites-*.tsv`.

The two `System.loadLibrary` sites in `classes.dex` are in `com.aimline.pro.client.ProNEngine` (selecting `"crashlytics"` or `"crashlytics32"`) and `com.nmmedit.protect.NativeUtil` (loading `"crashlytics-tranpoline"`). The two `System.load` sites in mcore are in `com.excelliance.kxqp.platform.ApplicationProxy`. `classes2.dex` has no `System.load*` call site; it has 133 `NativeUtil.classes2Init0(int)` calls in static initializers. These are static call-site facts; whether a given initializer runs before a crash or exception is a runtime question not tested here.

The target DEX files contain **no** `com.excelliance`, `mcore` or `kxqp` classes. Those classes live inside the embedded JAR `assets/sdk/mcore.jar`. The target app references that path through decoded literals in `com.aimline.pro.client.core.mc.lI1I1I1` (`mcore`, `sdk/mcore.jar`).

---

## 5. Native ELF evidence

All addresses are ELF virtual addresses from the static parsers/disassembler; full hashes and section tables are in `evidence/native-elf-evidence.json`. Annotated instruction excerpts are in `evidence/native-disasm-evidence.txt` (1,050 lines; sections A-E).

### 5.1 Target app libraries

| Library | Size | SHA-256 | ELF | Exports / imports | Key symbols |
|---|---:|---|---|---|---|
| `lib/arm64-v8a/libcrashlytics.so` | 5,786,904 | `120fac9911afb143fbe3f3e6be76892a48d8e502c3b27891a356e28ad054ac82` | AArch64 DYN, 15 phdrs, 30 shdrs | 1 / 271 (dynsym 273) | `JNI_OnLoad @ 0x16be70` size `0x45d8` |
| `lib/armeabi-v7a/libcrashlytics32.so` | 5,015,892 | `e686a25b554230b7b00a9a4670264105ea0e8d2b257cbc843a478ec5b0aef798` | ARM DYN, 15 phdrs, 29 shdrs | 1 / 271 (dynsym 273) | `JNI_OnLoad @ 0x115d01` size `0x39b4` |
| `lib/arm64-v8a/libcrashlytics-tranpoline.so` | 1,403,544 | `155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0` | AArch64 DYN, 9 phdrs, 26 shdrs | 303 / 44 (dynsym 348) | see below |
| `lib/armeabi-v7a/libcrashlytics-tranpoline.so` | 1,176,816 | `0d8e340d2d48d8ac83b5f4a3221d49187d0c0866df00e830678f125a706c95f9` | ARM DYN, 9 phdrs, 26 shdrs | 305 / 36 (dynsym 342) | see below |

**Packed `libcrashlytics.so` (arm64) — static packing facts:**

- Dynamic tags: `DT_NEEDED` libs `libz.so`, `libdl.so`, `liblog.so`, `libm.so`, `libc.so`; `DT_INIT=0x87e000`; `DT_INIT_ARRAY=0x5e1870` size `0x98` (19 entries, all `0x0` in the mapped table); `DT_FINI_ARRAY=0x5e1860` size `0x10`.
- `.rodata @ 0x91b00` size `0xb01cc`, `.text @ 0x164000` size `0x41bf7c`, `.mytext @ 0x57ff7c` size `0x5ec`, `.plt @ 0x580570` size `0x1100` are all `SHT_NOBITS` with file offset `0`. Their code/rodata bytes are absent from the file at rest.
- The `DT_INIT` stub at `0x87e000` executes `bl #0x887400` at `0x87e030`; the target routine at `0x887400` contains real AArch64 code in the annotated excerpt (lines 35 onward).
- The `JNI_OnLoad` dynsym value `0x16be70` maps to file offset `0x16be70`; raw bytes there are `cf4bb9b79ef62e1f...`, which are not backed by the `.text` section because `.text` is `SHT_NOBITS` at offset 0. No claim is made about executable behavior of this symbol at rest.

**Packed `libcrashlytics32.so` (armv7) — static packing facts:**

- Dynamic tags: same five `DT_NEEDED` libs; `DT_INIT=0x7641e0`; `DT_INIT_ARRAY=0x50c9e4` size `0x40` (16 entries: `0x11415d`, `0x120591`, `0x121105`, `0x1399b9`, `0x1434a5`, `0x143a61`, `0x159861`, `0x163fed`, `0x16d595`, `0x20ef01`, `0x213d99`, `0x3a0fd8`, `0x4b5fd5`, `0x4b805d`, `0x4ba131`, `0x4bc8a9`); `DT_FINI_ARRAY=0x50c9dc` size `0x8`.
- `.rodata @ 0x42000` size `0xce4b9`, `.text @ 0x1104c0` size `0x3c8f38`, `.mytext @ 0x4d93f8` size `0x3c4`, `.plt @ 0x4d97c0` size `0x10f0` are `SHT_NOBITS` with file offset `0`.
- The `DT_INIT` stub at `0x7641e0` executes `bl #0x76d704` at `0x764200`.
- The `JNI_OnLoad` dynsym value `0x115d01` is not inside any `PT_LOAD` segment; raw bytes at that file offset start `2c9f6d78147079f2...` and are not valid code.

**Trampoline `libcrashlytics-tranpoline.so` (normal PROGBITS code):**

| ABI | Key exports (address, size) |
|---|---|
| arm64 | `JNI_OnLoad @ 0x128254` (`0x94`), `vmInterpret @ 0x1282e8` (`0x5c74`), `cacheInitial @ 0x12e94c` (`0xd7c`), `getCacheClass @ 0x12f6c8` (`0x8c`), `getJNIWrapper @ 0x12f754` (`0xc`) |
| armv7 | `JNI_OnLoad @ 0x103879` (`0x50`; Thumb LSB set, code starts `0x103878`), `vmInterpret @ 0x1038c9` (`0x69b4`), `cacheInitial @ 0x10a955` (`0x844`), `getCacheClass @ 0x10b199` (`0x8c`), `getJNIWrapper @ 0x10b225` (`0xc`) |

The trampolines contain 187 `com/aimline` string hits each in `.rodata`/string data, plus `JNI_OnLoad`, `vmInterpret`, `cacheInitial`, `NativeUtil` and `com/nmmedit/protect` strings (`evidence/native-elf-evidence.json` string-hit counts). Their `JNI_OnLoad` bytes start with ordinary AArch64/Thumb prologues (`ffc300d1...` arm64; `b0b5...` armv7). This only confirms they are readable native code, not that they execute correctly in-game.

### 5.2 Embedded mcore JAR (`assets/sdk/mcore.jar`)

`assets/sdk/mcore.jar` is `7,218,181` bytes, SHA-256 `cf24993ec23149efafb8bc7962139858ad64e126c264d3bbaaa985d65f5a239c`. Its entries include `classes.dex` (`4,412,892` bytes, SHA-256 `10b4be301da67790d0c7aa8cab0e69919627ee5718772dda6be5d8607f90dbb1`), `AndroidManifest.xml`, `resources.arsc`, `assets/libzvmhelper.so`, `assets/libzvmhelper_64.so`, `lib/arm64-v8a/libkxqpplatform.so`, `lib/armeabi/libkxqpplatform.so`, `lib/x86/libkxqpplatform.so`, and `lib/atag/libkxqpplatform.so` (`0` bytes, SHA-256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`). Source: `evidence/mcore-jar-entries.tsv`, `evidence/mcore-evidence.json`.

mcore manifest facts (`evidence/mcore-evidence.json`):

| Field | Value |
|---|---|
| Package | `com.excelliance.kxqp.platform` |
| versionCode / versionName | `130912` / `1309.12.d` |
| minSdkVersion / targetSdkVersion / compileSdkVersion | `16` / `34` / `34` |
| Label | `kxqpplatform` |
| `extractNativeLibs` | `true` |
| Components | none declared in this manifest (manifest/uses-sdk/application only) |

**mcore native libraries:**

| Library | Size | SHA-256 | ELF | Exports / imports | `JNI_OnLoad` |
|---|---:|---|---|---|---|
| `lib/arm64-v8a/libkxqpplatform.so` | 5,191,192 | `befbeb9b8a3e8d48ed3dd520c28a3d0a8120be24099ee2c5fe5e8e957c327283` | AArch64 DYN | 1,919 exports (manual dynsym) | `0xd96dc` size `0x434` |
| `lib/armeabi/libkxqpplatform.so` | 3,531,732 | `62b481b414a1f0e1109d550e79cd6015fdc8379b43b283403548a0ea061ad7b4` | ARM DYN | 2,033 exports (manual dynsym) | `0x72fe9` size `0x2c8` |
| `lib/x86/libkxqpplatform.so` | 6,218,676 | `f41bb3ca9a490970071ccda6e247e692c6950f367a21a7856379e948321cfffc` | Intel 80386 DYN | 1,917 exports (manual dynsym) | `0x69dc0` size `0x3ac` |
| `assets/libzvmhelper.so` | 184,272 | `9fdc7ee26a3d8d1a69b0f0b1f3c36705d2bc70534a0318bc0872658e6bf34256` | ARM DYN | 566 exports / 116 imports | `0xef15` size `0x7c` |
| `assets/libzvmhelper_64.so` | 318,000 | `6d2f67c59bc16793e96a7ed589f476f9c3c13aec03ecf8228b85c4c463c2f866` | AArch64 DYN | 563 exports / 111 imports | `0x18c18` size `0xb4` |

The `libkxqpplatform.so` ELFs only expose three sections to `pyelftools`, so their exported symbol tables were recovered manually: arm64 `dt_hash=0x228`, `nchain=2272`, `symbols_parsed=2269`, `exported_count=1919`; armv7 `dt_hash=0x26494`, `nchain=2355`, `symbols_parsed=2354`, `exported_count=2033`; x86 `dt_hash=0x24388`, `nchain=2218`, `symbols_parsed=2217`, `exported_count=1917`. Both zvmhelper libraries report `DT_SONAME=libzvmhelper.so` and contain `libzvmhelper`/`libkxqpplatform`/`com/excelliance` string hits. Disassembly of each `JNI_OnLoad` is in `evidence/native-disasm-evidence.txt` lines 722-1050.

### 5.3 Static loader bridge visible in mcore and target DEX

`evidence/app-behavior-evidence.json` records a line-checked claim `mcore_application_proxy_loader` for `com/excelliance/kxqp/platform/ApplicationProxy.java` (from the mcore JADX tree):

- `jarFile.getEntry("lib/armeabi/libkxqpplatform.so")` at line 83.
- `classLoader.getResources("lib/atag/libkxqpplatform.so")` at line 241; it also calls `getResource` for the same path at lines 245 and 257.
- It constructs sibling paths containing `lib` and `lib_kxqpplatform` (lines 285-292).
- It provisions `lib/armeabi/libkxqpplatform.so` to `libkxqpplatform_32.so` via `zz0.n(...)` (line 426), chooses `"libzvmhelper_64.so"` or `"libzvmhelper.so"` (line 440), and extracts `"assets/".concat(str2)` (line 443).
- It calls `System.load(absolutePath)` and `nativeOnLoad(str2, absolutePath2)` at lines 418-419, and calls `System.load(file2.getAbsolutePath())` for the zvmhelper library at line 453.
- `public static native void nativeOnLoad(String str, String str2);` is declared at line 607.

On the app side, `com.aimline.pro.client.core.mc.lI1I1I1` statically calls `NativeUtil.classesInit0(138)` and contains decoded literals `mcore` (line 36) and `sdk/mcore.jar` (line 37); it declares native methods including `OOOOOo00()`, `II(int, String)` returning `File`, `O0000oO(Application, Context)`, `i1LI1LI(int, String, int)` returning `PackageInfo`, and `onServiceConnected(...)` (lines 43, 57, 67, 75, 88). Companion classes `mc.liIiLIlLil` (decoded literals `classes.dex`, `dalvik.system.PathClassLoader`, `dalvik.system.BaseDexClassLoader`, `findResources`, `findResource`) and `mc.OOOOOo00` (decoded literal `PMW`, native `liIllLL()`) expose the rest of the visible mcore bridge.

**What is not proven statically:** the exact runtime sequence from `MainApp`/`mc.*` through extraction of `assets/sdk/mcore.jar` to loading `libkxqpplatform.so` and `libzvmhelper*.so`. The target classes are virtualized/native and the packed `libcrashlytics*.so` code sections are absent at rest, so the dossier records the static literals, call sites and mcore loader code without claiming an executed call path.

---

## 6. Static application behavior dossier

All claims below are stored with exact source lines and decoded-literal references in `evidence/app-behavior-evidence.json` / `.tsv`. Unless stated otherwise, citations are to JADX `.java` files under the temporary extraction root recorded in the evidence JSON (`C:\Users\acera\AppData\Local\Temp\opencode\akre\jadx\sources`); line numbers are JADX output lines.

### 6.1 App entry, native initialization and engine binding

- **`com.hj.assistpro.MainApp`** (163 lines) extends `MultiDexApplication` and implements the guest-manager provider interface (`Oo0OOo.liIiLIlLil`), has a nested callback class extending `com.aimline.pro.client.core.liI1lll11.AbstractC0123liI1lll11`, instantiates engine bridge classes `com.engine.a.lI1I1I1` (line 86), `com.engine.f.liIiLIlLil` (line 104) and `com.engine.a.OOoOOoO` (line 114), calls `NativeUtil.classesInit0(90)` in its static initializer (line 121), and declares `findLoadedClass` (133), `liI1lll11()` (135), `II(Runnable)` (137), `ILiLilLi1(Handler)` (139), `attachBaseContext` (146), `liIiLIlLil()` returning `Oo0OOo` (159) and `onCreate()` (162) as native. Decoded literals include `购买回调：` (line 64) and `MainApp` (line 122).
- **`com.nmmedit.protect.NativeUtil`** (12 lines) loads `crashlytics-tranpoline` in its static initializer (line 6) and declares native `classes2Init0(int)` (line 9) and `classesInit0(int)` (line 11).
- **`com.aimline.pro.client.ProNEngine`** (346 lines) statically loads `crashlytics` when `IIi1i.ilI1I()` is true, otherwise `crashlytics32` (line 62). `initEngine(String)` (line 125) performs directory redirect/whitelist setup (`redirectDirectory("/tmp/"...)` line 133, `whitelistFile(strTrim)` line 158, `nativeIORedirect(...)` line 164) and calls `nativeInitEngine(...)` (line 180). `launchEngine(String)` (line 206) calls `nativeLaunchEngine(...)` (line 220). Declared native methods include `abc(String)` (line 69) plus `detect`, `gfe`, `nativeFindLoadedClass`, `nativeGetDeclaredField`, `nativeIOForbid`, `nativeIOReadOnly`, `nativeInitEngine` and `nativeLaunchEngine`.
- **`com.aimline.pro.client.PClient`** (151 lines) hardcodes `"com.miniclip.eightballpool"` (line 25), uses a singleton `IIi1i()` (line 98), creates `createPackageContext(str, 3)` (line 103), calls `ProNEngine.initEngine(str)` (line 119), registers `ActivityLifecycleCallbacks` on the target Application (line 144), and calls `ProNEngine.launchEngine(str)` (line 145). The class description says the package check is made against the hardcoded constant; no runtime check of an installed 8 Ball Pool build was performed here.

### 6.2 Launch, update gate and welcome flow

- **`com.hj.assistpro.activity.APSplashActivity`** (123 lines) calls `NativeUtil.classes2Init0(40)` in its static initializer (line 49); exposes native lifecycle/UI methods `IL0`, `Ooo0OoOoOoOo`, `ilIliILIL`, `lii1I11i` (lines 60, 79, 81, 98); reads `config.update.lI1I1I1.liI1lll11().ILiLilLi1()` (line 64); decodes `Cannot connect to google server, app will automatically exit!!` (line 86); and posts a delayed action with `2000L` ms (line 95).
- **`com.hj.assistpro.activity.WelcomeActivity`** (277 lines) waits on the config LiveData check at line 75 (`OOO00oo00oO.IL().f30909ilI1I.OOOOOo00().booleanValue()`), shows config/error dialogs with decoded literals including `fetch Cfg Error,will automatically exit` (line 78), feature-promo lines 103-112 (`1.Support All Mode Include VENICE`, `2.Red Circle Marks Goal`, `3.Goal In One Shot`, `4.Hide Record(Hide Guideline)`, `To support Pay Vip,Install Aimgr`, `Don't run Aimgr`, `Choose Accept`, `Check button to Pay Vip`, `Use gift Code 100% safe`, `Enjoy it`), `Wait for Fetch Cfg` (line 135), and schedules delayed work with `30000L` ms (line 136) and a `500L` ms callback (lines 61-66). It checks `com.miniclip.eightballpool` at line 189 with decoded prompt `Please install 8 ball pool first.` (line 190), `Test Run` (line 193), `Run 8 ball` (line 195), `Cancel` (line 201), plus decoded literals `eball_nativedata` (line 159) and clipboard/device-info UI texts at lines 166-179.
- **`com.hj.assistpro.activity.LoginActivity`** (line-checked excerpts) implements `NativeCloud.liIiLIlLil<Object>` (line 98), invokes `O0O00.liI1lll11().lIL11iiLIL1()` (line 109) and an account token helper at line 141, and contains decoded literals `Bind SuccessFul` (131), `Bind Fail,` (145), `local_flogin` (162), `Login Fail,` (166), `Invalid FLogin` (363), `userName:%s<br>deviceId:%s` (368), `Invalid Vip` (426), `Login Out Successful` (428), `LAT`/`vip`/`oid` (435-437).

### 6.3 NativeCloud request limits

`com.aimline.pro.client.cloud.NativeCloud` (232 lines) statically defines:

- default timeout `20000` ms (line 19);
- validation throwing `IllegalArgumentException("Timeout must be between 1 and 60000 ms.")` when `i < 1 || i > 60000` (lines 41-42);
- reply carrier `NativeReply(int i, int i2, int i3, boolean z, byte[] bArr)` (lines 49-66);
- a `ThreadPoolExecutor(2, 2, 30L, TimeUnit.SECONDS, new ArrayBlockingQueue(16), new ThreadPoolExecutor.AbortPolicy())` setup (lines 87-92, with `allowCoreThreadTimeOut(true)` at line 96);
- timeout/error result construction referencing `liIiLIlLil.TIMEOUT` (lines 105, 134; `TIMEOUT` mapping appears in the source excerpt).

These are code-level limits and constants; whether remote requests are actually issued or succeed is not runtime-verified.

### 6.4 Remote config models and update listener

- **`com.hj.assistpro.config.OOO00oo00oO`** (411 lines) exposes native singleton `IL()` (line 258), native refresh/processing methods `IlllLLILl`, `LIlilLILiii1`, `OOO00oo00oO`, `OoOOoOooo` (lines 265, 278, 302, 309, 315), parses JSON into `com.hj.assistpro.config.liIiLIlLil` with Gson at line 315, assigns the `UPDATE` object at line 318, and stores a `Boolean.TRUE` value in the LiveData field at line 321. Decoded literals include long `B43083CA...` hex-like strings at lines 97, 157, 162, 262, 269, 282, 293, 306, 320 and 342; `RBP` (98, 211), `bean:` (99), `fetch Cfg Fail\n` (145), `fetch Cfg Error,will automatically exit` (203), `CFG` (212), `clz` (241, 350), `o_1` (242, 351), and the colon-separated value `BE:B0:7D:30:01:63:BA:F5:E8:24:13:E2:8A:16:3C:4D:AB:F2:DE:A5` (248). These are literals only; their runtime meaning is not asserted.
- **`com.hj.assistpro.config.update.lI1I1I1`** (243 lines) is a `BroadcastReceiver` implementing an inner `ll.liIiLIlLil` callback (line 28), contains a Firebase-style listener class at line 90, parses an update payload into `com.hj.assistpro.config.update.liIiLIlLil` (line 96), publishes `Boolean.TRUE` on success (line 100), and calls `com.aim.appupdate.manager.liIiLIlLil.IlllLLILl(...)` on the error path (line 111).

### 6.5 Resell, payment and billing proxy

- **`com.hj.assistpro.resell.i1LI1LI`** (235 lines) installs a Firebase listener (lines 53-60), calls `NativeUtil.classes2Init0(34)` (line 96), declares `ILiLilLi1`, `IlllLLILl`, `LIlilLILiii1`, `LiLl1LILl` as native (lines 103-109), issues a `NativeCloud.IIi1i.f17266IIi1i.liIiLIlLil(60000)` request (line 114), checks `status == 200` (line 158), and invokes `lii1lll11.liIiLIlLil(i)` at line 202. Decoded literals in this class include `RSEM` (97), `pinfo` (98), `Data_Test`/`Data` (99), `signInAnonymously:success` (131), `eball_data_fb_link` (133), `status` (157), `data` (159), `paymentState` (162), `expiryTimeMillis` (163), `expiryTimeMillis:` (170), ` currentTimeMillis:` (172), `purchaseState` (178), `consumptionState` (179), `dataMap:` (193), `status:` (200) and `setReSellData success` (211).
- **`com.hj.assistpro.resell.ilI1I`** (73 lines) calls `NativeUtil.classes2Init0(129)` (line 22), contains `RSPC` (23) and `call handleDataOnce ok` (55) literals, and declares native account/order methods at lines 62-72.
- **`com.hj.assistpro.resell.liI1lll11`** (36 lines) is a state holder with fields `HashMap<String, Object> f31494IIi1i` (line 11), `APData f31495LiLl1LILl` (line 14), a Firebase `DatabaseReference` (line 17), a Firebase listener (line 20) and `com.hj.assistpro.cmd.proxy.IIi1i` (line 23).
- **`com.hj.assistpro.cmd.proxy.II`** (248 lines) implements `com.hj.assistpro.bill.liIiLIlLil.InterfaceC0244liIiLIlLil` (line 14), has a nested binder class extending `liIiLIlLil.lI1I1I1` (line 41), calls `NativeUtil.classes2Init0(119)` (line 193), declares most billing interface operations native (for example `IIi1i(Activity, String)` line 235, `lI1I1I1(...)` line 241, `liI1lll11(Activity, String)` line 244, `liIiLIlLil(...)` line 247), and contains decoded literals `super_premium_local_order_data` (78), `super_premium_local_activate` (79) and `pinfo` (194).

### 6.6 Auto-play controls

`com.hj.assistpro.auto.IIi1i` (256 lines) binds a `SwitchButton` listener (`II(SwitchButton, boolean z)` at line 60) that calls `OOO00oo00oO.IL().Oo0OOo()` at line 107 and reads `APData` fields `mIsA1`, `mIsK`, `mIsF` at lines 130-132. Decoded literals cover preference keys and UI status text: `AMG` (27), `isenable_autoplay` (62, 113, 194, 200, 242, 243), `Current GameVersion Not Allow AutoPlay` (66), `startTimeMillis` (94), `unknow time` (95), `Auto-Play <font color=#e0e0e0>Not Available</font>` (102), a waiting/retry hammer message (103), `Auto-Play <font color=#edd687>Already Available</font>` (104), `Auto-Play <font color=#edd687>Special Available(%s)</font>` (105), `Auto-Play will Available At <font color=#edd687>` (106), `isenable_fastautomode` (125, 201), `isenable_autoqueue` (126, 202), `isenable_globalmode` (127, 203, 214), `isenable_keepline` (128), `isenable_firstillegal` (129), `king_aq_` (158), `Normal`/`Fast`/` AutoQueue`/` Global` (174-182), and expiry-period labels `1_week`, `1_month`, `3_month` (228-234).

### 6.7 Process role classification, virtual-process lookup and mcore bridge

- **`com.aimline.pro.client.core.liI1lll11`** (534 lines) declares a private enum `ilI1I { Server, VAppClient, Main }` (lines 87-90), initializes the role field to `ilI1I.Main` (line 81), calls `if (Oo0OOo())` at line 142 and sets the role at line 151, and at lines 409-411 contains reflection lookup literals for `dalvik.system.VMRuntime`, `getDeclaredMethod`, `setHiddenApiExemptions`, `getRuntime` and `forName` (decoded from the byte arrays on those lines). At lines 445-448, when `Oo0OOo()` is true, it calls `com.aimline.pro.client.core.mc.lI1I1I1.OOOOOo00()` and then `IIiilL1()`. Decoded log strings include `detectProcessType processName:` (162), ` processType:` (163), `Initializer = NULL` (443), `Could not install UWB feature proxy` (475), `Failed to install StartServiceCallerStub` (482), `Could not install restrictions proxy` (489) and `Google identity not ready; waiting for process notification` (496). The reflection block is described as a hidden-API exemption attempt only insofar as those exact literal names appear in the reflective calls; runtime success is not verified.
- **`com.aimline.pro.client.core.lIL11iiLIL1`** (266 lines) uses timeout constant `8000` (line 27), calls `Process.myPid()` (line 45), queries `com.aimline.pro.client.core.mc.OOOOOo00.liIllLL().IIIIil(0)` at line 103, passes a `SparseArray`/`HashMap` lookup into its worker path (line 104), and re-posts its runnable with the timeout at line 157. Decoded literals include `VirtualProcess` (39), `waiting for MA` (81), `MA table unavailable` and `no complete row for this PID` (105), `could not start lookup worker` (134), `could not verify the MA identity` (148), `MA lookup failed` (192), `MA returned the host identity` (218), `identity conflict: MA=` and ` Application=` (225), `pkg` (242), `process` (243) and `VirtualProcessLookup` (257).
- **`com.aimline.pro.client.core.mc.lI1I1I1`** (92 lines) implements `ServiceConnection` (line 16), calls `NativeUtil.classesInit0(138)` (line 35), carries decoded literals `mcore` (36) and `sdk/mcore.jar` (37), and declares native `OOOOOo00()` (43), `II(int, String)` returning `File` (57), `O0000oO(Application, Context)` (67), `i1LI1LI(int, String, int)` returning `PackageInfo` (75), `onServiceConnected(ComponentName, IBinder)` (88) and `onServiceDisconnected(ComponentName)` (91).
- **`com.aimline.pro.client.core.mc.liIiLIlLil`** (128 lines) calls `NativeUtil.classesInit0(42)` (line 53); its decoded literals are `classes.dex` (59), regex `[\w%+,./=_-]+` (60), `dalvik.system.PathClassLoader` (62), `dalvik.system.BaseDexClassLoader` (67), `findResources` (72) and `findResource` (79); JADX shows `Class.forName` and `ClassLoader.class.getDeclaredMethod` reflection setup at lines 62-79 and native methods at lines 91 and 125.
- **`com.aimline.pro.client.core.mc.OOOOOo00`** (210 lines) carries decoded literal `PMW` (42), calls `NativeUtil.classesInit0(0)` (41), and declares `public static native OOOOOo00 liIllLL()` (53) plus a native sync helper (55).

### 6.8 Custom engine bridge (`com.engine.*`)

- **`com.engine.a.OOoOOoO`** (18 lines) extends `com.aimline.pro.client.core.IIi1i.liIiLIlLil` (line 7), calls `NativeUtil.classesInit0(123)` (line 9) and declares native `Bundle` methods `IIi1i()` (12), `lI1I1I1()` (14) and `liIiLIlLil(Bundle)` (17).
- **`com.engine.a.lI1I1I1`** (123 lines) extends `com.aimline.pro.client.core.liIiLIlLil.C0124liIiLIlLil` (line 23), has nested classes calling `NativeUtil.classesInit0(20)` (line 39) and `classesInit0(64)` (line 50), and exposes native WebViewClient callbacks `onPageFinished` (58), `onReceivedSslError` (67), `shouldInterceptRequest` (71) and `shouldOverrideUrlLoading` (74). The class also contains cookie/SSL-related decompiled code and decoded strings; only the concrete line-checked claims are recorded in `evidence/app-behavior-evidence.json`.

### 6.9 Guest loader (`com.core.loadering.guest`)

- **`ILiLilLi1`** calls `NativeUtil.classesInit0(112)` (line 44), defines timeout `10000` (line 34), declares native JSON/file/archive helpers (lines 56, 62, 72, 94 etc.), and contains decoded literals `GuestManagerRoot` (45), `com.miniclip.eightballpool` (46), `_akroot/manifest.json` (47) and a UUID regex `[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}` (48).
- **`IliL1`** calls `NativeUtil.classesInit0(47)` (line 47), reads `PackageInfo`/`versionName` for `com.miniclip.eightballpool` (lines 72-73), and carries decoded literals `GuestManager` (48), `com.miniclip.eightballpool` (72, 77), `Cannot read the 8 Ball Pool version installed in AimKing.` (74), `ok`/`error`/`Guest operation failed.` (87), `Could not read the local result. Use Refresh to check the backup folder.` (96), `local request returned: success=` (99), `, elapsedMs=` (101) and `, error=` (103).
- **`ILiiLIILil`** calls `NativeUtil.classesInit0(88)` (line 38), declares native methods including `II()` (47), `LiLl1LILl()` (66), `liIiII(Context)` (99), and carries decoded literals `GuestManagerRoot` (39), `com.miniclip.eightballpool` (53), `Cannot read the 8 Ball Pool version installed in AimKing.` (55), `unfinished restore found on app initialization; checking recovery` (57) and `restore recovery requires Guest Manager: ` (60).
- **`II`** calls `NativeUtil.classesInit0(60)` (line 156), declares native `close()` (150) and `lI1I1I1(JSONObject, byte[])` (152), and carries decoded literals hash-like `c3fff128fe6218537e4f6b1d028996ad8cacb5c7dcbd1bf56e33f25a27926497` (157), `AKROOT-GUEST:2:1:` (158), `AKRGST03` (159) and `AKRGEND3` (160).
- **`GuestManagerActivity`** (285 lines) implements `LiLl1LILl.IIi1i` and `Oo0OOo.lI1I1I1` (line 22), calls `NativeUtil.classesInit0(144)` (line 134), and contains decoded preference literals `gm.selection` (135) and `gm.query` (136); further UI/repository operations are native (lines 162-164).
- **`Oo0OOo`** (76 lines) is the provider/callback interface implemented by `MainApp`'s native `liIiLIlLil()` method; it declares result holder `IIi1i` (line 11), interfaces `lI1I1I1` (line 45) and `liIiLIlLil` (line 49), and method `Oo0OOo liIiLIlLil();` (line 50).

### 6.10 Utilities, root check, account/profile and data models

- **`com.hj.assistpro.utils.OoOOoOooo`** (1,322 lines) has `LILLIiI1L()` at line 603 whose body tests `(mainAppLiI1lll11.getApplicationInfo().flags & 2) == 0` (line 606), an XOR helper `LIlilLILiii1(String, char)` (line 612) with `bytes[i] = (byte) (bytes[i] ^ c);` (line 615), and decoded literals for log/crash files (`log.txt` 68, `last_log.txt` 71, `crash` 74, `crash_` 1153), engine-change HTML guide with `Engine Change Guide:` and a streamable link (131), `This Option Need ForceStop and Restart AimKing` (158), `Share log file` (681), `Exit AimKing` (877), and a referral share string containing `the best aim for 8 ball, 100% anti ban, download: https://aimassists.com` (1279).
- **`com.hj.assistpro.utils.O0O00`** calls `NativeUtil.classes2Init0(50)` (line 42), declares native singleton `liI1lll11()` (line 63), checks `if (i == 200)` (line 69), and declares native request method `IlllLLILl(String, String, NativeCloud.liIiLIlLil<HashMap<String, Object>>)` (line 97). Decoded literals include `MPUE` (43), `vip` (44), `oid` (45), `t8v0x5z6c7f2j4a8s7d6h3k1m9p0q2r5` (46), `ui` (70), `profile` (71), `username`/`email` (73), `Invalid signed profile` (82), `message` (85) and `Login failed` (85).
- **`com.hj.assistpro.data.APData`** (100 lines) is annotated `@com.google.firebase.database.OoO` (9) and `@Keep` (10), declares `public class APData` (11), fields such as `mIsA1 = false` (12), `mMLimit = 3` (21), `mOId = ""` (22), `mSDel = 0` (26), `mLoopFTime = 0` (29), `mLoopAllDel = 1` (30), `Map<String, String> mMMap = new HashMap()` (32), and nested element annotations `TM3` (37), `TM1` (45), `PN` (61), `HDB` (65), `AT` (69).
- **`com.hj.assistpro.data.IlllLLILl`** (257 lines) calls `NativeUtil.classes2Init0(53)` (line 118), has a listener class implementing a Firebase interface (line 110), native methods `ILiLilLi1` (145), `OoO()` returning `IlllLLILl` (185), `i1LI1LI(Activity, String)` (189) and `liIiII` (191), and contains decoded literals `Connecting to Remote server failed` (113), `ADB` (119), `NRData` (120), `NRData32` (121), `Data_Test`/`Data` (122), `Current version not allow fetch data` (127), long hex literals at 137 and 142, `setMainData success` (158), `mLastDelTime` (167), `mMMap` (171), `mLoopCurDel` (172), `signInAnonymously:failure` (197), `signInAnonymously:success` (201) and `eball_data_fb_link` (203). This class's control flow is largely virtualized/native; only the listed static lines/literals are claimed.

---

## 7. Assets and resource strings

| Artifact | Facts | Source |
|---|---|---|
| `assets/android-devices.db` | 1,261,568 bytes, SHA-256 `26743984675c080899f93361e1fac2af6e8896afe41a4d871b9e1b78a09acbd8`, SQLite `PRAGMA integrity_check` = `ok`; one table `devices(_id INTEGER PRIMARY KEY, name TEXT, codename TEXT, model TEXT)`; 34,056 rows | `evidence/assets-evidence.json` |
| Device DB reference | `com/jaredrummler/android/device/lI1I1I1.java` in the target DEX references asset name `android-devices.db` | `evidence/assets-evidence.json` |
| `assets/line/shot_tracker_ball.frag` | 9,692 bytes, SHA-256 `6c486f5c...`, `#version 300 es`, uniforms `color`, `encodedNumber`, `animationTime`, `settledGlow`, input `localPoint`, output `fragColor` | `evidence/assets-evidence.json` |
| `assets/line/shot_tracker_ball.vert` | 726 bytes, SHA-256 `56eab251...`, `#version 300 es`, uniforms `viewport`, `center`, `radius`, `encodedNumber` | `evidence/assets-evidence.json` |
| `assets/line/shot_tracker_line.frag` | 2,007 bytes, SHA-256 `6c3778fa...`, `#version 300 es`, uniforms `coreColor`, `lineData`, `effectData`, `displayScale` | `evidence/assets-evidence.json` |
| `assets/line/shot_tracker_line.vert` | 548 bytes, SHA-256 `8b41bfd9...`, `#version 300 es`, uniforms `viewport`, `halfWidth`, inputs `center`, `extrusion`, `distanceAlong` | `evidence/assets-evidence.json` |
| Resource URLs | 11 unique URL strings across resources: `http://schemas.android.com/{aapt,apk/res-auto,apk/res/android}`, `http://schemas.applovin.com/android/1.0`, `https://aimassists.com`, `https://aimassists.com/`, `https://aimgr0-default-rtdb.firebaseio.com`, `https://apkcombo.com/aimgr-a-userful-tool/com.brittant.aimgr/download/apk`, `https://github.com/vinc3m1`, `https://github.com/vinc3m1/RoundedImageView`, `https://github.com/vinc3m1/RoundedImageView.git` | `evidence/resource-urls-summary.json`, `evidence/resource-urls.tsv` |
| Resource highlights | 94 highlighted entries; Firebase RTDB URL at `resource-highlights.tsv` line 35, storage bucket `aimgr0.appspot.com` at line 58, official URL `https://aimassists.com` at line 79, `project_id` `aimgr0` at line 88 | `evidence/resource-highlights.tsv` |

The shader files are static GLSL text; their runtime compilation/rendering is not verified. The URL list records static resource strings, not proof of live network access.

---

## 8. Evidence file index

All paths are relative to `research/rea-king-mc-368/` unless noted.

| Path | Purpose |
|---|---|
| `REPORT.md` | This report |
| `apksigner-verify.txt` | Raw `apksigner verify --verbose --print-certs` output |
| `decrypted-strings.tsv` / `decrypted-strings.json` | All 1,829 XOR-decoded literal call sites with file, line, plaintext, byte arrays and expression |
| `king-mc-3.6.8-package.evidence.json` | REA package analysis evidence record (supporting static metadata) |
| `package-summary.json` | REA package summary view (supporting metadata; component inventory capped at 512) |
| `evidence/artifact-hashes.json` | Target APK, ZIP entry, decoded manifest/DEX/JAR hashes |
| `evidence/zip-inventory.tsv` | Full 1,216-entry ZIP inventory with sizes, method, CRC32, SHA-256 |
| `evidence/dex-headers.json` | DEX headers and ID table sizes for all three DEX files |
| `evidence/manifest-summary.json` | Parsed manifest identity, attributes, component/exported/prefix counts |
| `evidence/manifest-components.tsv` | All 657 decoded manifest components with kind, name, exported flag, process |
| `evidence/manifest-permissions.tsv` | All 38 decoded permission declarations |
| `evidence/class-init-sites-{classes,classes2,mcore}.tsv` | Native initializer call sites (`classesInit0`/`classes2Init0`) |
| `evidence/native-methods-{classes,classes2,mcore}.tsv` | Every declared native method with class and signature |
| `evidence/native-methods-summary-{classes,classes2,mcore}.json` | Native method counts, packages, initializer counts and `System.load*` counts |
| `evidence/system-load-sites-{classes,mcore}.tsv` | Exact smali context for `System.loadLibrary`/`System.load` call sites |
| `evidence/native-elf-evidence.json` | ELF headers, segments, sections, dynamic tags, relocations, exports/imports, init arrays, packing warnings, probes |
| `evidence/native-disasm-evidence.txt` | 1,050-line annotated disassembly of packed stubs, trampolines, mcore libraries and zvmhelper `JNI_OnLoad` |
| `evidence/mcore-evidence.json` | Embedded mcore JAR entries, manifest facts, DEX header and ELF facts |
| `evidence/mcore-jar-entries.tsv` | Embedded mcore JAR entry table |
| `evidence/assets-evidence.json` | `android-devices.db` integrity/schema/rows, shader contents summary, device-db usage reference |
| `evidence/resource-urls.tsv` / `resource-urls-summary.json` | 11 unique URL strings and counts |
| `evidence/resource-highlights.tsv` | 94 highlighted resource values with provenance |
| `evidence/app-behavior-evidence.json` | 34 line-checked static claims, 214 citations, 195 decoded-literal references |
| `evidence/app-behavior-evidence.tsv` | Tabular summary of the behavior claims |

Evidence-generation and validation utilities used during the analysis live outside the repository under `C:\Users\acera\AppData\Local\Temp\opencode\akre\`; the dossier keeps the resulting artifacts so future sessions do not depend on the temp scripts.

---

## 9. Limitations and unresolved runtime questions

1. **Static only.** No target APK was installed, launched, debugged or exercised. Nothing here proves runtime behavior, network reachability, server responses, anti-cheat reactions or in-game effects. The APK was not modified, patched, signed or uploaded anywhere.
2. **Packed target libraries.** For both `libcrashlytics.so` and `libcrashlytics32.so`, `.text`/`.rodata`/`.mytext`/`.plt` are `SHT_NOBITS` with file offset 0; their code is not present at rest. Dynsym values such as `JNI_OnLoad` point at bytes that are not backed by executable sections (or, for armv7, outside any `PT_LOAD`). The dossier reports these as static packing facts only and makes no claim about unpacked runtime code. The `DT_INIT` stubs and `DT_INIT_ARRAY` entries are recorded from the file, but their runtime effects were not observed.
3. **JADX lossiness and virtualization.** Many target classes are virtualized (`NativeUtil.classesInit0`/`classes2Init0` markers, 3,787 native methods in mcore, 1,453 native methods across the two app DEX files). Decompiled Java exists only where JADX could recover it; absent Java or absent decoded strings does not prove absence of behavior. Obfuscated identifiers such as `liI1lll11` and `OOO00oo00oO` are placeholders from the shipped file.
4. **Unresolved static chain.** The app's `mc.*` classes reference `mcore` and `sdk/mcore.jar` as decoded literals, and mcore's `ApplicationProxy` contains extraction/`System.load`/`nativeOnLoad` code; the exact runtime handoff from `MainApp` and `com.aimline.pro.client.core.*` to extraction of `assets/sdk/mcore.jar`, loading of `libkxqpplatform.so`/`libzvmhelper*.so`, and eventual engine execution was not traced dynamically and is not claimed as proven.
5. **Line numbers are JADX output lines.** They identify claims within the extracted decompiled sources, not original DEX line numbers or runtime addresses. The compressed JADX sources live in the temp directory recorded in the evidence JSON; the durable evidence keeps relative source paths, line numbers and checked tokens.
6. **No dynamic offsets claimed.** Except for ELF symbol/section addresses printed directly by the static parsers or disassembler, this dossier does not assert live memory offsets, vtable indices, structure layouts or hook addresses.
7. **Next verification step (not performed).** The shortest way to resolve the runtime chain would be an authorized read-only dynamic capture on an isolated test device or emulator: launch `com.xxxx.seconding`, inspect `/proc/<pid>/maps` and app data directories for extracted `libkxqpplatform.so`/`libzvmhelper*.so`, check which `System.load` path in `ApplicationProxy` executes, and break on the mcore loader/`JNI_OnLoad` symbols. That requires running the APK and is outside this static dossier's scope.

---

## 10. Status report

**1. Files written or changed**

- `research/rea-king-mc-368/REPORT.md` (this report)
- `research/rea-king-mc-368/evidence/app-behavior-evidence.json` (34 claims, 214 line-checked citations, 195 decoded-literal references)
- `research/rea-king-mc-368/evidence/app-behavior-evidence.tsv` (tabular version)
- `research/rea-king-mc-368/evidence/*` and the dossier root evidence files listed in section 8 (already produced during this analysis task)
- `NOTES.md` (dated 2026-12-24 dossier entry appended)

No target APK, repository release artifact, build script or source file under the project's Android codebase was modified. No APK was rebuilt, so no release upload was needed or performed.

**2. Build**

Not built. This task is static analysis and documentation only; there was no compilation step for the target APK or the dossier. `apksigner verify --verbose --print-certs` returned exit code `0` against the unmodified target APK.

**3. Isolated checks run**

- `build_app_behavior_evidence.py` validation: exit code `0`, output `OK claims=34 citations=214 literals=195`, writing `evidence/app-behavior-evidence.json` and `.tsv`.
- XOR literal decoding census: 1,829 rows, 1,163 unique plaintexts, 0 empty, 168 source files (`decrypted-strings.json`).
- DEX header parsing: 3 DEX files, sizes and SHA-256 values match `artifact-hashes.json` (`dex-headers.json`).
- Native ELF parsing and disassembly: 9 non-empty ELF artifacts across the target app and embedded mcore JAR plus the 0-byte `lib/atag/libkxqpplatform.so` entry (`native-elf-evidence.json`, `native-disasm-evidence.txt`); packed section warnings and dynsym probes recorded as shown above.
- `android-devices.db` SQLite check: `PRAGMA integrity_check` = `ok`, table `devices`, 34,056 rows (`assets-evidence.json`).
- `apksigner verify --verbose --print-certs`: exit code `0` (v1/v2/v3 verified; signer certificate facts in `apksigner-verify.txt`).

No in-game or device test was run.

**4. Behavior observed on the real game build**

Not verified in-game. All behavioral statements in this report come from static inspection of the manifest, DEX/JADX source, decoded literals, resources, ELF metadata and disassembly. The target APK was never installed or executed, and no runtime interaction with the game, Firebase backend, billing services or native libraries was observed.
