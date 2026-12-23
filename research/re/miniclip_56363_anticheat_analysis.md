# Deep Forensic Analysis: Miniclip 8 Ball Pool `56.36.3` Anti-Ban Stack vs `king-mc-3.6.8` Bypasses

- **Date:** 2026-12-24
- **Target Device / Build:** OPPO CPH2637 (`192.168.18.186:42999`), `com.miniclip.eightballpool` `56.36.3` (`versionCode=4100`, `base.apk` `150 MB` + `split_config.arm64_v8a.apk` `99 MB`)
- **Reference Tooling:** Official `king-mc-3.6.8.apk` vs `AimKing-free-v23-apex-signed.apk`

---

## 1. Miniclip's 4-Pillar Anti-Ban Architecture in 8BP `56.36.3` (Binary-Verified)

### Pillar 1: `libanybrainSDK.so` (`7,685,264 B`) — Anybrain AI Biometric & Input Anti-Cheat
- **Role:** Real-time machine-learning anti-cheat SDK integrated via `BPM/pool/Anybrain/AnybrainWrapper.mm` and gated by server A/B flag `isAnybrainActive` (`FeatureABTestManager.mm`).
- **Backend Endpoint:** `deeep-storage.anybrain.gg` (HTTPS / HTTP/2 via embedded `nghttp2 1.64.0` + `libcurl` + OpenSSL `3.3.2`, Protobuf payloads).
- **Verified Native API (`libanybrainSDK.so` `.dynsym`):**
  - `AnybrainStartSDK` / `AnybrainStopSDK` / `AnybrainPauseSDK` / `AnybrainResumeSDK`
  - `AnybrainSetCredentials` / `AnybrainSetUserId` / `AnybrainSetPlayerToken` / `AnybrainSetScreenInfo`
  - `AnybrainStartMatch` / `AnybrainStopMatch` (scopes biometric telemetry per match & per Miniclip account ID)
  - `AnybrainTouchCallback @ 0x30a418` (`const char* deviceName, int action, int pointerId, int x, int y, float pressure, float size`) → serialized into `MobileTouchEventsProto` / `MobileTouchEventSlimProto` + `InputDeviceInfoProto`.
- **Verified Hardware Sensor Capture (`anybrain::SensorInputAndroid`):**
  - Uses NDK `ASensorManager_getInstance` / `ASensorManager_getDefaultSensor` / `ASensorEventQueue_getEvents` to stream live **Accelerometer** and **Gyroscope** data (`MobileSensorEventsProto` / `MobileSensorEventSlimProto`) simultaneously with touch events!
- **Why AutoPlay triggers Anybrain:**
  1. Synthetic `MotionEvent` trajectories (uniform drag curves, synthetic `pressure`/`size`, constant `0.25s` release duration at `libcrashlytics.so @ 0x2a10d4`).
  2. **Touch-without-motion mismatch:** When a phone sits flat and motionless on a table during AutoPlay/AutoQueue marathons, Accelerometer & Gyroscope stay flat-lined while rapid touch gestures fire — a textbook bot signature for biometric ML models.

### Pillar 2: `libloader.so` (`7,656,904 B`) — Digital.ai / Arxan Anti-Tamper (`antamp_integrity_main_run`)
- **Role:** Runtime code-integrity & environment verifier paired with `assets/a0rjgdfbjd8fhfglkew6/9a25be8a25c824f0/arm64-v8a/` (`67,640 B` checksum manifest for `libgame-BPM-GooglePlay-Gold-Release-Module-4100.so`, `libgpdeku.so`, `libadsurgeflex.so`, `libpglarmor.so`, `libbuffer_pgl.so`).
- **Checks Observed:** `antamp_integrity_main_run`, `checkIsDebuggable`, `/proc/` & `/proc/self/*` inspection, signature/certificate verification.

### Pillar 3: Google Play Integrity API (`PlayIntegrityProviderNativeBridge` + `integrity.properties`)
- **Role:** Native bridge in `libgame-*.so` (`Java_com_miniclip_mcattest_PlayIntegrityProviderNativeBridge_classicAttestationCompleteNative` / `standardAttestationCompleteNative`) checking Play Store installation and device/app attestation.

### Pillar 4: Miniclip Server-Side Match Statistics & Device/IP Linking
- **Role:** Backend fraud scoring (`showHackerWarningPopupForUser`, `disconnect_banned_id_pop_up_text`, `bannedId`, `autoPlaySequenceId`): evaluates daily match volume, rolling win rate, win streaks, shot cadence, sudden bankroll velocity, and correlates banned accounts to new accounts sharing the same `ANDROID_ID` / `Build.*` / IP address.

---

## 2. Exact Matrix: What Official `king-mc-3.6.8` Bypasses vs What It Does NOT Bypass

| Miniclip Anti-Cheat Layer | Official `king-mc-3.6.8` Status | How `king-mc-3.6.8` Handles It | Gap / Exposure in Current `v23-apex` |
|---|---|---|---|
| **Pillar 2: `libloader.so` (Anti-Tamper & `/proc/self/maps`)** | **BYPASSED** | Never patches `libgame.so` `.text`; reads RAM read-only (`MainManager*`); runs inside `mcore.jar` (`libkxqpplatform.so` filters `/proc/self/maps` & `ro.build.fingerprint`) + `ProNEngine` IO redirection. | Same as official (`mcore.jar` & `ProNEngine` are 100% byte-identical), **EXCEPT** `ProNEngine` whitelists `/sdcard/` where our `stealth_cfg*`/`aq_brain*` files live, plus cracker's `ZakaShield` runs extra background checks. |
| **Pillar 3: Play Integrity / Installer Check** | **PARTIALLY BYPASSED** | `com/aimline/pro/client/hook/i1LI1LI` (`PMSB`) spoofs `getInstallerPackageName -> "com.android.vending"`; GMS hooks (`OOoOOoO`, `liIiII`, `OoO`) proxy Play Services in sandbox. | Same as official (identical `com/aimline/pro/client/hook/*` classes). |
| **Legacy `libwhack.so` Hook (`nativeInitWCore @ 0x1a922c`)** | **LEGACY / UNUSED ON `56.36.3`** | `libcrashlytics.so @ 0x1a9360` decrypts `"libwhack.so"` and hooks `+0x49830` with `ECONNREFUSED`. | **`libwhack.so` does NOT exist in 8BP `56.36.3`** (`base.apk` and `split_config.arm64_v8a.apk` contain `0` occurrences); Miniclip moved to `libanybrainSDK.so` + `libloader.so`. |
| **Pillar 1: `libanybrainSDK.so` (Anybrain AI Touch + Accel/Gyro)** | **NOT BLOCKED (`0` refs)** | Relies purely on `RealGesture` (`com/engine/e/il1LlLIi`, `IliiIiL1lII1`, `liLIILill`) injecting `MotionEvent` via `dispatchTouchEvent`. **Does NOT block `deeep-storage.anybrain.gg` and does NOT inject sensor micro-motion.** | **MAJOR EXPOSURE:** Every synthetic AutoPlay touch flows straight into `AnybrainTouchCallback(x, y, pressure, size)` while hardware Accel/Gyro sits motionless if the phone rests on a table! |
| **Pillar 4: Server Stats + `P00` `ANDROID_ID` / IP Correlation** | **NOT SPOOFED IN `P00`** | Non-root `king-mc` does not change 8BP's real `ANDROID_ID` or network IP; relies on user not abusing AutoPlay / Fast Mode. | `Humanizer` only affects AimKing auth (`PalAuthClient`/`ZakaAuth`), NOT `P00` 8BP `ANDROID_ID`/`Build.*`. Marathon AutoPlay (`160+` matches/day, `WR >= 70%`) + reused phone/IP after a ban triggers rapid re-ban. |

---

## 3. High-Impact Hardening Options Derived from This Evidence

1. **Neutralize Anybrain Exposure Carefully (Client-Side vs Behavioral):**
   - **Never blindly corrupt `libanybrainSDK.so` memory** (`libloader.so` or `AnybrainWrapper` could flag tamper).
   - **Safe Option A (Cleanest):** Use Aim Line manual play on main accounts (real human finger + real gyro/accel = 100% genuine biometrics to Anybrain!).
   - **Safe Option B (For AutoPlay accounts):**
     - Investigate `AnybrainTouchCallback` / `deeep-storage.anybrain.gg` behavior (check whether blocking `deeep-storage.anybrain.gg` via DNS/local filter or disabling `AnybrainStartMatch` triggers any server disconnect, since `isAnybrainActive` is an A/B test flag where some normal devices have Anybrain inactive!).
     - Ensure `RealGesture` mode is ALWAYS enabled (never instant/Fast Mode) and never leave AutoPlay running flat/motionless for hours nonstop.
2. **Isolate `P00` Device Identity Per Slot (`Acc 1 / Acc 2 / Acc 3`):**
   - Spoof `Settings.Secure.ANDROID_ID` + coherent `android.os.Build.*` fields inside `:platform.gameplugin.P00` so switching Vault slots actually gives 8BP a fresh device identity.
3. **Close Host Artifact Leaks:**
   - Call `ProNEngine.forbid("/sdcard/Android/data/com.xxxx.seconding", false)` inside `P00`, rename config files to generic system-like names, and neutralize cracker's `ZakaShield` background loop.
4. **Strict Human Statistical Guardrails (Account Aging + WR Ceiling `<= 62%`):**
   - Cap new accounts (`<= 12-15` matches Day 1, scaling up gradually), enforce `Session Cap (6-9)` + `Anti-Streak (3)` + `WR Governor (55-62%)`.
