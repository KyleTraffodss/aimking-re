# Static Profile: Official `king-mc-v3.6.9.apk`

- **Date:** 2026-12-30
- **Artifact:** `C:\Users\acera\Downloads\Projects\aim-aim\king-mc-v3.6.9.apk`
- **Size / SHA-256:** `30,151,665` bytes / `9d9bf2453f0b3655c027137b12923f5d5b38583b2365f2f63a5be5f605add92c`
- **Package:** `com.xxxx.seconding` | `versionName=3.6.9` | `versionCode=369` | label `AimKing01`
- **SDK:** `minSdkVersion=21`, `targetSdkVersion=34`, `compileSdkVersion=34`, platform build `14` / `34`
- **Signer:** v1/v2/v3 verified by `apksigner verify --verbose --print-certs`; `CN=pro, OU=pro, O=pro, L=pro, ST=pro, C=pro`; certificate SHA-256 `f134a62935ab181ff1e850f06c0e9f3d54a32468dc17d132d6fdfb0bb165bd28` (matches the official 3.6.8 dossier in `research/rea-king-mc-368/REPORT.md`)
- **ZIP integrity:** `1,277` entries; `META-INF/AIMASSIS.SF`, `META-INF/AIMASSIS.RSA`, `META-INF/MANIFEST.MF`; `zipalign -c -p 4` exit `0`
- **Manifest:** `831` XML elements total; `activity=327`, `provider=109`, `receiver=105`, `service=115`; application `com.hj.assistpro.MainApp`; launcher `com.hj.assistpro.activity.WelcomeActivity`; `allowBackup=false`; `extractNativeLibs=true`

## DEX comparison against official 3.6.8 (`research/rea-king-mc-368/evidence/dex-headers.json`)

| DEX | 3.6.9 size (bytes) | 3.6.9 SHA-256 | strings | types | protos | fields | methods | classes |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| `classes.dex` | 7,851,460 | `ab660c316fef51a13eea423990ebfd2a5b4cacf20111f8c867412fda2ff19222` | 43,839 | 10,681 | 14,330 | 54,791 | 60,063 | 8,885 |
| `classes2.dex` | 4,873,308 | `0b1645452cd9cb2dd2057b83cee22877a8e48797436d57f1cb20beb919429cff` | 21,802 | 5,399 | 8,845 | 28,878 | 31,969 | 4,160 |

- 3.6.8 official had `classes.dex` 7,844,452 bytes / 8,878 classes and `classes2.dex` 4,850,716 bytes / 4,117 classes (`classes3.dex` absent in both).
- `classes.dex` delta: +7,008 bytes, +18 strings, +10 types, +11 protos, +226 fields, +45 methods, +7 classes.
- `classes2.dex` delta: +22,592 bytes, +85 strings, +46 types, +55 protos, +372 fields, +295 methods, +43 classes.
- Manifest component total is 656 vs 657 in the official 3.6.8 dossier (activity count 327 vs 328; provider/receiver/service counts unchanged).

## Native libraries and assets

| Entry | 3.6.9 size (bytes) | 3.6.9 SHA-256 | 3.6.8 official size |
|---|---:|---|---:|
| `lib/arm64-v8a/libcrashlytics.so` | 8,654,120 | `488521535946922c2231aa7dd8e644dbd622f36a87e747bed0c6cd61e2bf899b` | 5,786,904 |
| `lib/arm64-v8a/libcrashlytics-tranpoline.so` | 1,482,312 | `f8df307a8fb40ca7360fc9d7a93f44c649b5bbc38b95497eb3c3d12622d45295` | 1,403,544 |
| `lib/armeabi-v7a/libcrashlytics32.so` | 7,031,132 | `a138ed169272717919d3de59de2f2c7c137be41124d127e66dc121889c0405ab` | 5,015,892 |
| `lib/armeabi-v7a/libcrashlytics-tranpoline.so` | 1,245,728 | `576ea0688ac6aa53327997d2dc9cbd38a41e55551d36b75948bba0a3af0b0620` | 1,176,816 |
| `assets/sdk/mcore.jar` | 7,218,181 | `cf24993ec23149efafb8bc7962139858ad64e126c264d3bbaaa985d65f5a239c` | 7,218,181 (byte-identical) |
| `assets/android-devices.db` | 1,261,568 | `26743984675c080899f93361e1fac2af6e8896afe41a4d871b9e1b78a09acbd8` | 1,261,568 (byte-identical) |

## Official 3.6.9 announcement (user-provided Telegram text; not independently verified in-app)

- Manual Play: up to nearly 10x faster line response, smoother aiming.
- Major security upgrade.
- Improved Real Gesture with smoother live predictions and more mid-pull checks.
- New Highest Table for 3 Matches mode.
- New Win/Lose options: Lose Only, Mixed Play, saved progress.
- Fresh interface and quicker controls.

## Integration status

- This APK is **not** yet referenced by `build_v24.py`; the current build still uses `releases/AimKing-free-v22-human-signed.apk` as its source.
- The APK was not modified, installed, or executed. Findings above are static file/manifest/DEX/native-header checks only.
- A newer official `king-mc-3.7.0.apk` was announced immediately after 3.6.9 and supersedes it.
