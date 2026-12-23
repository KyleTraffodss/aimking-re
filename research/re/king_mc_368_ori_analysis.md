# Forensic Reverse-Engineering Analysis: Official `king-mc-3.6.8.apk` vs Cracked `v23-apex`

- **Date:** 2026-12-24
- **Original Artifact:** `c:\Users\acera\Downloads\king-mc-3.6.8.apk` (`27,051,632 B`, `1,216` ZIP entries, signed `META-INF/AIMASSIS.RSA`)
- **Comparison Artifact:** `releases/AimKing-free-v23-apex-signed.apk` (`27,433,703 B`, `1,217` ZIP entries, signed `META-INF/AIMKING.RSA`)
- **Target Game Build:** `com.miniclip.eightballpool` `56.36.3` (ARM64)

---

## 1. File-Level Binary Diff Summary (Non-`res/` / Non-`META-INF/`)

| Artifact inside APK | Official `king-mc-3.6.8.apk` | Cracked `v23-apex` | Status / Finding |
|---|---|---|---|
| `assets/sdk/mcore.jar` | `7,218,181 B` | `7,218,181 B` | **100% IDENTICAL** (Excelliance MultiParallel `com.excelliance.kxqp`, 4,185 classes + `libkxqpplatform.so` `5.19 MB` + `libzvmhelper_64.so`) |
| `assets/android-devices.db` | `1,261,568 B` | `1,261,568 B` | **100% IDENTICAL** (`34,056` rows; used only by `com.jaredrummler.android.device` UI marketing-name library — **not** a device spoofer) |
| `assets/line/*.vert` & `*.frag` | 4 GLSL shaders | 4 GLSL shaders | **100% IDENTICAL** |
| `lib/armeabi-v7a/libcrashlytics32.so` | `5,015,892 B` | `5,015,892 B` | **100% IDENTICAL** |
| `lib/arm64-v8a/libcrashlytics.so` | `5,786,904 B` | `8,932,632 B` | **DIFF (`+3.15 MB`)** — Official is packed (`PH[13]` compressed payload `0x449806`); cracked is an unpacked runtime memory dump (`PH[1]/PH[2]/PH[10]` expanded to full virtual size) |
| `lib/arm64-v8a/libcrashlytics-tranpoline.so` | `1,403,544 B` | `1,403,544 B` | **DIFF (`95` bytes)** — 25 small patches inside `.rodata` (`0x46a64..0x5e814`, `nmmedit` VM bytecode); identical 95-byte pattern in `armeabi-v7a` (`0x4152c..0x592dc`) |
| `classes.dex` | `7,844,452 B` (`8,878` classes) | `7,667,084 B` (`8,880` classes) | No official classes removed; `+2` custom classes (`Humanizer`, `NoTelemetry`) |
| `classes2.dex` | `4,850,716 B` (`4,117` classes) | `4,873,640 B` (`4,139` classes) | No official classes removed; `+22` cracker classes (`PalAuthClient*`, `ZakaAuth*`, `ZakaShield*`); **only 6 official core classes modified** |
| `classes3.dex` | *(absent)* | `147,676 B` | Added by our `v23-apex` build (`com.akfree.*`) |
| `resources.arsc` & `res/*` | R8/AndResGuard shrunk names (`res/-b.xml`) | Expanded standard names (`res/layout/...`) | Repacked/de-shrunk during original crack |

---

## 2. Exact 6 Core Java Classes Modified in `classes2.dex` (Line-by-Line Verified)

Out of all classes in `com/hj/assistpro`, `com/engine`, `com/xyz`, `OO`, and `com/nmmedit`, only **6 classes** differ from official `king-mc-3.6.8.apk`:

1. **`com/hj/assistpro/activity/WelcomeActivity.smali`**
   - Replaces `LoginActivity.OOO00O0ooo(ctx, false)` with `PalAuthClient.openLoginActivityFromContext(ctx)`.
   - Appends `applyLocalVipAndOffsets(Context, String expiry, String name)`:
     - Sets fake VIP map (`orderId = "PAL.AIMKING-ANDR-VIP"`, `sku_id = "king_aq_lifetime"`, `status = 1`).
     - Sets `IlllLLILl.lI1I1I1 = true`, `liIiII = true`, creates empty `APData` (`mMLimit = 99`, `mMMap[II] = "{}"`).
     - Sets `rewardxx_status = true`, `isenable_autoqueue = true`, `eball_curversion` -> `"unused"`.
     - Injects a **hardcoded 376-char double-Base64 string into `eball_nativedata`**, which decodes to a **208-byte encrypted binary blob** (13x 16-byte cipher blocks) consumed by `libcrashlytics.so` -> `aimking::nj::NJchetoGameData::initUserData(...)`.
2. **`com/hj/assistpro/activity/APBaseActivity.smali`**
   - Injects `PalAuthClient.guardMainActivity(this)` when `this instanceof APMainActivity`.
3. **`com/hj/assistpro/auto/IIi1i.smali`**
   - Instantiates fallback `new APData()` when `IlllLLILl.ilI1I == null` (prevents NPE without Firebase user data).
4. **`com/hj/assistpro/utils/OoOOoOooo.smali`**
   - Replaces `IliI()Z` (~190 lines checking installed `com.miniclip.eightballpool` version against remote config list `config/OOO00oo00oO.ooo0oOoo0OO()`) with `return true`.
5. **`com/hj/assistpro/view/ilI1I.smali`**
   - Redirects device-screen login button to `PalAuthClient.openLoginActivityFromContext(...)`.
6. **`com/hj/assistpro/MainApp.smali`**
   - Adds our hooks (`MemDumper.start()`, `UiInjector.install()`).

---

## 3. Native & Sandbox Architecture of Official AimKing `3.6.8`

- **Virtual Container (`assets/sdk/mcore.jar`):** Excelliance `com.excelliance.kxqp` (`libkxqpplatform.so`) launches `com.miniclip.eightballpool` inside `:platform.gameplugin.P00`, intercepting `/proc/self/maps` and `ro.build.fingerprint`. Because `mcore.jar` is byte-identical in both APKs, the virtual sandbox layer itself was **not** stripped in the crack.
- **VM-Protected Java Engine (`libcrashlytics-tranpoline.so`):** `com/engine/a/*` and `com/engine/e/*` (touch dispatch `dispatchTouchEvent`, `Choreographer.doFrame`, gesture engine `liLIILill`, AutoQueue bridge `OoOOoOooo`) plus `IlllLLILl` execute as `nmmedit` native methods (`NativeUtil.classes2Init0`).
- **Core Game Engine (`lib/arm64-v8a/libcrashlytics.so`):** Exports only `JNI_OnLoad @ 0x16be70`. Contains `NJchetoAutoQueueEngine`, `NJchetoAutoQueue9Ball`, `aimking::nj::NJchetoGameData::initUserData`, `aimking::line::Snapshot`, `RenderSnapshot`, and `VBDetectVirtualMachine`.

---

## 4. Security & Detection Lessons Learned

1. **Why official warnings mention "stale/broken game data":** Official AimKing fetches `eball_nativedata` (208-byte encrypted offset table) and version allowlists dynamically from Firebase per 8BP build. The crack hardcodes one static 208-byte snapshot for 8BP `56.36.3` and disables `OoOOoOooo.IliI()` version gating — so any future 8BP update will immediately mismatch offsets unless updated.
2. **Static/environment differences vs official:** Cracked APK ships an **unpacked `8.93 MB` `libcrashlytics.so`** (vs packed `5.78 MB` official), non-shrunk `res/` paths, third-party `ZakaShield`/`ZakaAuth`/`PalAuthClient` classes (which include extra background/HTTP tamper checks), and a different signing certificate (`AIMKING.RSA` vs `AIMASSIS.RSA`).
3. **Device-fingerprint reality check:** Neither `android-devices.db` nor `com.akfree.Humanizer` spoofs 8 Ball Pool's hardware/OS identity (`Humanizer` is only referenced by `PalAuthClient` and `ZakaAuth`). Creating a new guest account on a phone/IP where a main account was just banned leaves the 8BP process exposed to device/environment correlation.
4. **Actionable engineering implications for future work:**
   - Keep `v23` behavioral hygiene strict (never auto-enable `Fast Mode`, keep session/daily/streak limits enabled, avoid marathon autoplay).
   - Never assume `Rotate ID` changes 8BP's hardware fingerprint.
   - If 8BP updates past `56.36.3`, the official `king-mc` APK update will carry the updated runtime `eball_nativedata` / `libcrashlytics.so` offsets (which must be measured fresh on the new build, never guessed).
