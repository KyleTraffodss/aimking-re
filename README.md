# AimKing 3.6.8 — `v23 Apex Mastermind` (8 Ball Pool Research & Tooling)

Local/offline reverse-engineering, physics calibration, dynamic native AutoPlay autopilot, and adaptive AutoQueue + Stealth tooling for AimKing 3.6.8 (`com.xxxx.seconding`) targeting 8 Ball Pool (`56.36.3`, 64-bit).

---

## Key Features (`v23 Apex Mastermind`)

- **Native AutoPlay Tactical Autopilot (`AutoPlayHumanizer.java` + `LOO/lI1I1I1`)**
  - Dynamically orchestrates **3 ARM64-verified native AimKing controls** (`libcrashlytics.so @ 0x25f424..0x25f66c`): `Enable AutoPlay` (`liI1lll11`), `Random Spin %` (`OOOOOo00`, `0..100`), and `Fast Mode` (`i1LI1LI`) while preserving and restoring the user's exact baseline values after every turn/match.
  - **`CLUTCH` Anti-Timeout (`<= 9.5s`):** immediately releases AutoPlay, zeros `Random Spin % = 0`, and engages emergency `Fast Mode` so you never time out on a winning rack (with `<= 14.5s` spin caution and `<= 11.5s` zero-pause reserve).
  - **`COUNTER-BOT` (`< 1.65s/shot` opponent):** compresses think pause to `<= 0.85s`, sets `Random Spin = 0`, and clears the rack fast before a Cheto bot gets another turn.
  - **`MIRROR HUMAN` (`>= 3.2s/shot` human opponent):** blends log-normal rack-complexity thinking pauses (`0.55–4.5s`) toward the opponent's natural cadence with organic `Random Spin %` variation when clock `>= 18s`.
- **Smart AutoQueue AI (`SmartAutoQueueBrain.java`)**
  - Full awareness of all **23 8-Ball** and **9 9-Ball** tables verified directly from `libcrashlytics.so` (`0x104394` / `0x1043f0`) and native selector (`0x2294f8` / `0x230864`, using `tableSelection = 1` with deterministic 1-bit `tables8BallMask`).
  - **Bayesian Break-Cycle Steering (`BrkTrick`):** plays high-EV Smooth-Kelly tables on our break (`STRIKE`) and absorbs opponent breaks on cheap burn tables (`SHIELD`). Escapes `SHIELD` immediately if we unexpectedly get our own break.
  - **Break-Preserving Win-Rate Governor (`WR Gov`) & Smooth Dynamic Kelly:** cools high UEBA Heat/WR only on non-break turns (never wasting our own high-EV break) and prevents double-penalty risk chokeholds.
  - **Live Bot Heatmap Learning:** records detected Cheto bots into the 24×23 `(Hour × Tier)` heatmap even on **wins** against bots.
- **Clean In-Game UI (`InGameStealthUi.java`)**
  - Dedicated 4th **Stealth** tab with live 1-second cooldown countdown, real-time AI/UEBA/AP/Opponent HUD, **`AutoSpin: AUTO/LOCK`**, **`Human AP`**, and **`3D Overlay`** toggles.
  - Automatically hides superseded native AimKing controls (`Highest Table / Random Tables`, `Maximum Table`, `Tables Below Highest`) when `Smart AI: ON`, plus removes vendor `Links / Official Resellers / Telegram` buttons from the Account panel.

---

## Device Compatibility (Before Distributing)

| Requirement | Status / Notes |
| :--- | :--- |
| **Android Version** | **Android 8.0+ (API 26+)** through **Android 16** (non-root supported; verified on OPPO CPH2637 Android 16). |
| **CPU Architecture (ABI)** | Ships both **`arm64-v8a`** (64-bit) and **`armeabi-v7a`** (32-bit) native libraries. Full `GameMemoryProbe` + `Human AP` require **64-bit (`arm64-v8a`)**. |
| **8 Ball Pool Version** | Core AimKing + `AqTuner` + `SmartAutoQueueBrain` + `Stealth` UI + `Humanizer` work across **8BP `56.13.5–56.36.3`**. Live `GameMemoryProbe` offsets (`0x04e9d258`) are verified specifically for **8BP `56.36.3` (64-bit)** and fail safe cleanly (no crash) on other builds. |
| **Installation / Signature** | Signed with custom `aimking.keystore`. Users who previously installed official AimKing (`com.xxxx.seconding`) **must uninstall the old APK first** to avoid Android signature mismatch. |
| **Storage Path** | Persistent files are stored in `/sdcard/Android/data/com.xxxx.seconding/files/` (app-private external storage, writable without root on Android 8–16; `Humanizer` falls back to internal `filesDir` if unavailable). |

---

## Installation & Quick Setup

1. Download `AimKing-free-v23-apex-signed.apk` from [GitHub Releases](https://github.com/KyleTraffodss/aimking-re/releases).
2. If an older AimKing signed with a different key is installed, uninstall it first; otherwise update directly:
   ```bash
   adb install -r AimKing-free-v23-apex-signed.apk
   ```
3. Launch **AimKing01** -> **START GAME** -> open the floating 8-ball menu -> **AutoQueue** -> tap **Stealth** (bottom of left sidebar).
4. **Recommended balanced preset (profit + low cheater exposure + human feel):**
   - **Table Choice:** check mid-to-high direct-pot tables matching your bankroll (e.g. `20K`–`10M` or `20M`; avoid `50M` Berlin unless bankroll is large and you accept bank-8-ball risk).
   - **Stealth tab:** `Smart AI: ON`, `BrkTrick: ON`, `Burn: 100-5K`, `Risk Cap: 12%`, `Human AP: ON`, `WR Gov: ON`, `PoolGrd: ON`, `Warmup: ON`, `Stop-Loss: 25%`, `Anti-Stk: 4W`, `Tilt: ON`, `CheatHr: ON`, `Sess: 9 gms`, `Break: 15-30m`, `Daily: 30`.
   - For your main account (`Acc 1`), enable `Stable ID: ON` and tap **`Use Real ID`** once.

---

## Building & Testing from Source

Requires JDK 21 (targeting Java 8 bytecode), Android SDK Platform 35 + Build-Tools 35.0.0 (`d8`, `zipalign`, `apksigner`), Python 3.10+, signing keystore `tools/aimking.keystore`, and base APK `releases/AimKing-free-v22-human-signed.apk`:

```bash
python tests/run_all_audits.py
python build_v23.py
```

Output APK is written and verified at `releases/AimKing-free-v23-apex-signed.apk`.

---

## Repository Structure

- `build_v23.py` — Active reproducible DEX compile, `classes.dex` patch (`effectiveConfigVersion`), binary integrity check, `zipalign`, and `apksigner` pipeline.
- `releases/` — Built APKs (`AimKing-free-v23-apex-signed.apk`, base `v22`) and `releases/archive/` (stock & legacy builds, gitignored).
- `v5work/dumper/com/akfree/` — Injected `classes3.dex` sources (`SmartAutoQueueBrain`, `AqTuner`, `AutoPlayHumanizer`, `GameMemoryProbe`, `StealthConfig`, `InGameStealthUi`, `SmarterAimEngine`, `ShotOverlayRenderer`, `ShotOverlayController`).
- `tools/` — `Humanizer.java` (persistent 3-slot Account Vault), `smali.jar`, `baksmali.jar`, and `aimking.keystore` (binaries gitignored).
- `tests/` — Permanent offline regression, benchmark, and Monte Carlo suite (`python tests/run_all_audits.py`, `561` checks).
- `smarter_aim/` — Calibrated Python 3D-spin billiard physics model, shot planner, and Unicorn ARM64 differential calibration suite.
- `research/` — Static analysis dumps, notes, probes (`dumps/`, `re/`, `rea-analysis/`, `probe/`, `aimking-clone/`) and gitignored unpacked binaries (`unpacked/{ak,apk,lib}/`).
- `scripts/legacy/` — Archived historical `build_v16..v22.py`, `patch*.py`, and Frida/decryption scripts.
- `NOTES.md` & `HANDOFF.md` — Cross-model/harness changelog, hard binary invariants, verified offsets, and project history.
