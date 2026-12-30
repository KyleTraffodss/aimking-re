# Static Profile: Official `king-mc-3.7.0.apk`

- **Date:** 2026-12-30
- **Source:** downloaded from the user-provided MediaFire link `https://www.mediafire.com/file/jvs6jth9cuqf5p0/king-mc-3.7.0.apk/file`
- **Artifact:** `C:\Users\acera\Downloads\Projects\aim-aim\king-mc-3.7.0.apk`
- **Size / SHA-256:** `30,278,641` bytes / `4e468c01699178d8cd967f5f0f6bbf247b666743c9adc861ff5c6a7e61a3d40e`
- **Package:** `com.xxxx.seconding` | `versionName=3.7.0` | `versionCode=370` | label `AimKing01`
- **SDK:** `minSdkVersion=21`, `targetSdkVersion=34`, `compileSdkVersion=34`, platform build `14` / `34`
- **Signer:** v1/v2/v3 verified by `apksigner verify --verbose --print-certs`; `CN=pro, OU=pro, O=pro, L=pro, ST=pro, C=pro`; certificate SHA-256 `f134a62935ab181ff1e850f06c0e9f3d54a32468dc17d132d6fdfb0bb165bd28` (same official signer as `king-mc-v3.6.9.apk` and the 3.6.8 dossier)
- **ZIP integrity:** `1,277` entries; `META-INF/AIMASSIS.SF`, `META-INF/AIMASSIS.RSA`, `META-INF/MANIFEST.MF`; `zipalign -c -p 4` exit `0`
- **Manifest:** `831` XML elements; `activity=327`, `provider=109`, `receiver=105`, `service=115`; application `com.hj.assistpro.MainApp`; launcher `com.hj.assistpro.activity.WelcomeActivity`; `allowBackup=false`; `extractNativeLibs=true`

## DEX headers

| DEX | Size (bytes) | SHA-256 | strings | types | protos | fields | methods | classes |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| `classes.dex` | 7,851,496 | `536855f59392427e687d916940a36ad701fc30380ffed0f0d7d9bf32948f66b8` | 43,839 | 10,681 | 14,330 | 54,791 | 60,063 | 8,885 |
| `classes2.dex` | 4,873,160 | `7afd64fd400cc1fcac9023da4700fe0a667efe06f0a387f0ac87ddb985a63965` | 21,802 | 5,399 | 8,845 | 28,878 | 31,969 | 4,160 |

- Header counts are identical to `king-mc-v3.6.9.apk`; only sizes changed (`classes.dex` +36 bytes, `classes2.dex` -148 bytes).
- Printable-string set differences contain the version strings `3.6.9` -> `3.7.0` plus obfuscated/encoded strings in both DEX files.

## Native libraries and assets

| Entry | 3.7.0 size (bytes) | 3.7.0 SHA-256 | 3.6.9 size |
|---|---:|---|---:|
| `lib/arm64-v8a/libcrashlytics.so` | 8,768,808 | `c7205f66ea74f9efc3325ebbe9228e529d3aa88808c1a545f4b7c39875199611` | 8,654,120 |
| `lib/arm64-v8a/libcrashlytics-tranpoline.so` | 1,482,072 | `806af564850986a7afaf3dd61d63c62258c72a6c29843fac72ea98f641a7c43d` | 1,482,312 |
| `lib/armeabi-v7a/libcrashlytics32.so` | 7,113,052 | `588de1e24e2758a12f0e7176e75ffca920790948c4da6a67fd1340741d768d35` | 7,031,132 |
| `lib/armeabi-v7a/libcrashlytics-tranpoline.so` | 1,246,080 | `5531affe1641bd776b7c38116af89fbb5f0fe48c8f54a7aa941c52957f82f152` | 1,245,728 |
| `assets/sdk/mcore.jar` | 7,218,181 | `cf24993ec23149efafb8bc7962139858ad64e126c264d3bbaaa985d65f5a239c` | 7,218,181 (identical) |
| `assets/android-devices.db` | 1,261,568 | `26743984675c080899f93361e1fac2af6e8896afe41a4d871b9e1b78a09acbd8` | 1,261,568 (identical) |

## ZIP diff 3.6.9 -> 3.7.0

- Entry count unchanged (`1,277` -> `1,277`); `0` entries added, `0` removed, `0` entries under `res/` changed.
- `11` entries changed: `AndroidManifest.xml`, `classes.dex`, `classes2.dex`, the four native libraries above, `resources.arsc`, and the three `META-INF/` signature files. `AndroidManifest.xml` and `resources.arsc` keep the same uncompressed size; the manifest delta is the version metadata.

## Official 3.7.0 announcement (user-provided)

- Optimized startup speed and loading performance.
- Improved overall stability and security.
- Enhanced user experience.
- "Please update to the latest version."

## Integration status

- This APK is **not** yet referenced by `build_v24.py`; the current build still uses `releases/AimKing-free-v22-human-signed.apk` as its source.
- The APK was not modified, installed, or executed. Findings are static file/manifest/DEX/native-header checks only.
- 3.7.0 supersedes the previously recorded `king-mc-v3.6.9.apk` (`9d9bf245...`).
