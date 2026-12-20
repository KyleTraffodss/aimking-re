# AimKing 3.6.8 — `v22 Human Mastermind` (8 Ball Pool Research & Tooling)

Local/offline reverse-engineering, physics calibration, and adaptive AutoQueue + Stealth tooling for AimKing 3.6.8 (`com.xxxx.seconding`) targeting 8 Ball Pool (`56.36.3`, 64-bit).

---

## Key Features (`v22 Human Mastermind`)

- **Smart AutoQueue AI (`SmartAutoQueueBrain.java`)**
  - Full awareness of all **23 8-Ball** and **9 9-Ball** tables verified directly from `libcrashlytics.so` (`0x104394` / `0x1043f0`) and native validator (`0x2294f8` / `0x230864`).
  - **Bayesian Break-Cycle Steering (`BrkTrick`):** plays high-EV Kelly-sized tables on our break (`STRIKE`) and absorbs opponent breaks on cheap burn tables (`SHIELD`, `100–5K` or lowest 2 checked mask tables). Automatically escapes `SHIELD` if break alternation breaks down.
  - **Self-Healing Bankroll & Toxicity Control:** Fractional-Kelly `Risk Cap` (`6% / 12% / 20% / 35%`), Discounted UCB1 exploration with natural 75/25 top-2 mixing, automatic quarantine of denial/cheater-dense tables, and realistic penalty priors on indirect bank-8-ball tiers (`50M+`).
- **UEBA Stealth Brain & Anti-Cheater Defenses**
  - **Stealth Heat (0–100) & Win-Rate Governor (`WR Gov`):** monitors rolling 20-match win rate, runout rate, coin velocity, and session grind; cools down suspicious spikes cheaply.
  - **Shadow-Pool Canary (`PoolGrd`):** tracks rapid denials, fast losses, and slow matchmaking queues; auto-pauses 45 minutes if danger score reaches `>= 75%`.
  - **24×23 `(Hour × Tier)` Sparse Cheater Heatmap** & **Cheater-Hour Shield (`CheatHr`)**.
  - **Session, Break, Daily Cap, Profit Cap, Stop-Loss, Anti-Streak (`Anti-Stk`), Tilt Walk-Away, and Session Warmup (`Warmup`).**
- **Clock-Aware Analytical AutoPlay Humanizer (`AutoPlayHumanizer.java`)**
  - Paces verified `LOO/lI1I1I1.liI1lll11` (`Enable AutoPlay`) with right-skewed log-normal thinking pauses (`0.55–4.5s`) adapted to rack complexity (`_numberOfpottedBalls +0x598`) and UEBA heat.
  - **Hard Anti-Timeout Clutch Safety:** zero pause when remaining turn clock `<= 11.5s`, immediate release (`CLUTCH`) at `<= 9.5s`, and strict respect for manual AutoPlay OFF.
- **Live Opponent Bot Profiler (`GameMemoryProbe.java`)**
  - Reads verified `GameManager` ivars in 8BP `56.36.3` (`+0x400/+0x404` cue, `+0x598` potted balls, `+0x678` win streak, `+0x680/+0x698` turn clock, `+0x6b4` shot ID, `+0x740/+0x744` turn counters) to distinguish automated `<1.65s/shot` bots from skilled human players.
- **3-Slot Coherent Account Vault (`Humanizer.java`) & Per-Slot Isolation**
  - Isolated `Acc 1 / Acc 2 / Acc 3` device profiles (`humanizer_vault.properties`), config (`stealth_cfg_s1..3.properties`), AI brain (`aq_brain_s1..3.properties`), and stats (`aq_stats_s1..3.txt`).
  - **`Use Real ID`** binds the active slot to the physical phone's real identity (zero spoofed model/board); **`Rotate ID`** generates a new coherent real-world `{model, board, codename, brand}` tuple.
- **Dedicated In-Game `Stealth` Tab (`InGameStealthUi.java`)**
  - Clean 4th sidebar tab inside AutoQueue with live 1-second cooldown countdown, real-time AI/UEBA/AP/Opponent HUD, and opt-in **`3D Overlay`** toggle (`ShotOverlayController.java` + `SmarterAimEngine.java`).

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

1. Download `AimKing-free-v22-human-signed.apk` from [GitHub Releases](https://github.com/KyleNasywann/aimking-re/releases).
2. If an older AimKing signed with a different key is installed, uninstall it first; otherwise update directly:
   ```bash
   adb install -r AimKing-free-v22-human-signed.apk
   ```
3. Launch **AimKing01** -> **START GAME** -> open the floating 8-ball menu -> **AutoQueue** -> tap **Stealth** (bottom of left sidebar).
4. **Recommended balanced preset (profit + low cheater exposure + human feel):**
   - **Table Choice:** check mid-to-high direct-pot tables matching your bankroll (e.g. `20K`–`10M` or `20M`; avoid `50M` Berlin unless bankroll is large and you accept bank-8-ball risk).
   - **Stealth tab:** `Smart AI: ON`, `BrkTrick: ON`, `Burn: 100-5K`, `Risk Cap: 12%`, `Human AP: ON`, `WR Gov: ON`, `PoolGrd: ON`, `Warmup: ON`, `Stop-Loss: 25%`, `Anti-Stk: 4W`, `Tilt: ON`, `CheatHr: ON`, `Sess: 9 gms`, `Break: 15-30m`, `Daily: 30`.
   - For your main account (`Acc 1`), enable `Stable ID: ON` and tap **`Use Real ID`** once.

---

## Building from Source

Requires JDK 21 (targeting Java 8 bytecode), Android SDK Platform 35 + Build-Tools 35.0.0 (`d8`, `zipalign`, `apksigner`), Python 3.10+, and base APK `AimKing-free-v21-ultimate-signed.apk` (or `v20`) in the repo root:

```bash
python build_v22.py
```

---

## Repository Structure

- `v5work/dumper/com/akfree/` — Injected `classes3.dex` sources (`SmartAutoQueueBrain`, `AqTuner`, `AutoPlayHumanizer`, `GameMemoryProbe`, `StealthConfig`, `InGameStealthUi`, `SmarterAimEngine`, `ShotOverlayRenderer`, `ShotOverlayController`).
- `tools/Humanizer.java` — Persistent 3-slot coherent Account Vault (`classes.dex`).
- `smarter_aim/` — Calibrated Python 3D-spin billiard physics model, shot planner, and Unicorn ARM64 differential calibration suite (`73/73` checks).
- `build_v22.py` — Reproducible DEX compile, binary integrity verification, `zipalign`, and `apksigner` pipeline.
- `HANDOFF.md` — Detailed reverse-engineering notes, verified offsets, and build history.
