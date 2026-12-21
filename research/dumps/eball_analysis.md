# AimKing 3.6.8 backup notes

`v5work/AndroidManifest.xml` identifies `com.xxxx.seconding` version `3.6.8`
and sets `android:allowBackup` to false. Verify that an existing export actually
contains the preference before relying on it for recovery.

## What the workspace shows

In `v5work/smali2/com/hj/assistpro/activity/WelcomeActivity.smali` lines
2018–2036, `applyLocalVipAndOffsets` reads `eball_nativedata` with an empty
string fallback. If the result is null or empty, it writes a bundled string.
A nonempty result skips this write. This branch does not validate the content.

The native declarations are in `v5work/smali2/I1IiI1l/lI1I1I1.smali`
lines 44–47. The getter `LiLl1LILl(String, String)` returns a string and the
setter `OOO00oo00oO(String, String)` returns void.

Strict Base64 decoding of the bundled literal at line 2032 gives these lengths.

| Layer | Size |
| --- | ---: |
| String passed to the setter | 376 ASCII characters |
| After one Base64 decode | 280 ASCII characters |
| After two Base64 decodes | 208 bytes |

This verifies the bundled default in this workspace only. The native storage
representation, inner fields, key derivation and portability across devices
remain unverified. The default is not evidence of a successful personal restore.

## Checking a backup

Preserve the original export unchanged. For a string export, retain the exact
key, value, type and Base64 padding. Compare the exported and restored strings
before this initialization path runs if possible. A match with the bundled
default after startup is ambiguous because the app can recreate it. Keep any
raw 208-byte copy separately from the string export.

## Offline comparison

From the workspace root, run `python verify_eball_backup.py --file backup.bin`
or pass 416 hex digits with `--hex`. The checker prints the input SHA-256
and compares all 208 bytes with the twice-decoded literal at line 2032.
Both match outcomes exit successfully. A different value can still be a
valid personal backup. The checker does not interpret the inner bytes.

## Native handler (verified, updated 2026-12-20)

`classes2Init0(0x6c)` in `lib/libcrashlytics-tranpoline.so` (`0xf284c`) resolves
class index 5 = `I1IiI1l/lI1I1I1` (16 methods, 16-byte `(u32 name_idx, u32 sig_idx, u64 fn)`
entries at VA `0x14f830`). Decoding the full 16-entry table corrects the earlier IMP
mapping (`0x1069d8` is `liIiII(String,int)V` and `0x106a64` is `II(Context)V`):

| Method | IMP (VA) | nmmedit bytecode | Role |
|---|---|---|---|
| `OOO00oo00oO(Ljava/lang/String;Ljava/lang/String;)V` | `0x106cfc` | `0x647e4` (28 units) | Pure `SharedPreferences.Editor.putString().apply()` wrapper |
| `LiLl1LILl(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;` | `0x106f28` | `0x648b0` (23 units) | Pure `SharedPreferences.getString()` wrapper |

Neither method encrypts or decodes `eball_nativedata`.

## Consumer path & blocker (verified statically)

1. **DEX / `libcrashlytics-tranpoline.so`:**
   - `classes2.dex` (`king-mc-3.6.8.apk`) defines `"eball_nativedata"` via StringFog in
     `Lcom/hj/assistpro/utils/liI1lll11;->OoO` and clears it in `WelcomeActivity->Ooo0OoOoOoOo`.
   - `libcrashlytics-tranpoline.so` Pool2 stores `eball_native_fb_link` (`0xa8e94`) as a
     48-byte AES-ECB hex string (`D4745176...413E08AB0240406496EBAC708E2B7985`, sharing its
     final 16-byte block with `eball_patch_fb_link`).
   - `com.core.loadering.guest.*` uses `AES/CTR/NoPadding` + `HmacSHA256` (`0xb0734`, `0xb082e`)
     for guest ZIP backup/restore only — unrelated to `eball_nativedata`.
   - `OOOOOo00(Landroid/app/Activity;)V` (`fn=0x1251fc`, `bc=0xd5308`, `invoke-static` at `0xd5386`)
     passes `com/google/gson/internal/host/ilI1I->LiLl1LILl` (`s1`) and `ilI1I->OOoOOoO` (`s2`)
     directly to `BallDataNative.setUnuseData(Context, String, String)I`.
2. **`lib/libcrashlytics.so` (`AimKing-3.6.8-r372` unpacked build):**
   - `setUnuseData` (`0x166590`) converts `s1` and `s2` to C strings and calls `0x6b7350(BallOffsets*, s1, s2)`.
   - `0x6b7350` is patched with `b #0x87e100`, which **bypasses the original decoder**, copies
     pre-decoded 8 Ball Pool game offsets directly from `0x87f040` (`0x308` bytes -> `[obj+0x40]`)
     and `0x87f378` (`0x14da` bytes -> `[obj+0x378]`, containing `MainMenuButton_events_menu`,
     `show_event_tier_selector`, `SPECIAL_MODE`, and a 64-hex string at `0x87f82d`), and stores
     `s2` raw at `[obj+0x1858]`.
   - The **original unpatched decoder** at `0x6b7354` branches (`0x6b73b0: b #0x688c90`) into a
     custom native virtualizer (VMP) in `.mytext` (`0x604000..0x86cdb6`, bytecode at `0x6b73c0`,
     with ChaCha20 constant `expand 32-byte k` at `0x69a730` referenced >100 times inside the VM).
   - Other `libcrashlytics.so` crypto/key paths ruled out against the 208-byte blob:
     - `0x16adb8..0x16b180` (`B43083CA...`) are APK signing certificate SHA-256 checks (`ProNEngine.abc`).
     - `0x19e540` / `0x19e6e0` are `dashapi.vmpmia.com` API strings.
     - `0x1fa5bc` / `0x1faa90` is single-Base64 + repeating-key XOR for HTTP responses.
     - `0x87f82d` (`fc3469bf51dbb6755ed5b9ce8f243fde82c6eb3be73c3f230a16900ecbd180ae`), `MUNDO_APP_KEY`,
       `com.miniclip.eightballpool`, and `eball_nativedata` tested with AES-ECB/CBC (0 hits).
3. **Unicorn ARM64 emulation of unpatched `0x6b7354` (verified 2026-12-20):**
   - Emulated `0x6b7354(BallOffsets*, s1, s2)` cleanly to return (`ret = 3`, ~65M instructions,
     with `[0x5ee018]` initialized, `svc #0` syscall handler, and `posix_memalign`/`pthread_create`
     libc stubs).
   - **Key result:** `0x6b7354` does **not** decrypt `eball_nativedata` locally. When invoked with
     `s1 = "unused"` and `s2 = <376-char eball_nativedata>`, the `.mytext` VM (`0x688c90`) stores
     `s2` verbatim at `[BallOffsets + 0x1858]` and constructs an HTTPS POST body to
     `https://dashapi.vmpmia.com/main`:
     - `a=<eball_nativedata>` (sent verbatim as the 376-char double-Base64 string)
     - `b=0_64bit`
     - `d=368` (app version 3.6.8)
     - `e=3bf440088e724bdadf31a9b6` (24-hex prefix of derived SHA-256 `3bf440088e724bdadf31a9b6c7b4b76e32e117f42235055e78faeb1a63e39e30`)
     - `n=df226d44e2fd3e675ead261bf79ab19a` (32-hex nonce)
     Then it spawns worker thread `0x1a4660` (`bl #0x78d1f0`, HTTPS client) to fetch the 6 KB
     `BallOffsets` structure from the server; offline emulation returns error code `3` (network
     failure) without populating `+0x40` or `+0x378`.
   - **Conclusion & blocker:** `eball_nativedata` (208 raw bytes) is an **opaque server-side
     request token (`a=`)** decrypted only on `dashapi.vmpmia.com`, not by the Android client.
     The actual decoded `BallOffsets` structure (6,114 bytes) is already embedded plaintext in
     `lib/libcrashlytics.so` by the `0x87e100` patch at `0x87f040` (`0x308` B, 92 non-zero 64-bit
     offsets -> `[obj+0x40]`) and `0x87f378` (`0x14da` B, extended offsets + `SPECIAL_MODE` /
     `MainMenuButton_events_menu` / `show_event_tier_selector` -> `[obj+0x378]`).
   - Run `python decrypt_eball2.py --default --dump-offsets` to inspect both the 208-byte token
     and the full decoded `BallOffsets` structure.
