# AimKing 3.6.8 — `v24 Fortress` (8 Ball Pool Research & Tooling)

Local/offline reverse-engineering, physics calibration, dynamic native AutoPlay autopilot, and adaptive AutoQueue + Stealth tooling for AimKing 3.6.8 (`com.xxxx.seconding`) targeting 8 Ball Pool (`56.36.3`, 64-bit).

---

## Key Features (`v24 Fortress`)

- **Native AutoPlay Tactical Autopilot (`AutoPlayHumanizer.java` + `LOO/lI1I1I1`)**
  - Dynamically orchestrates **3 ARM64-verified native AimKing controls** (`libcrashlytics.so @ 0x25f424..0x25f66c`): `Enable AutoPlay` (`liI1lll11`), `Random Spin %` (`OOOOOo00`, `0..100`), and `Fast Mode` (`i1LI1LI`) while preserving and restoring the user's exact baseline values after every turn/match.
  - **`CLUTCH` Anti-Timeout (`<= 9.5s`):** immediately releases AutoPlay, zeros `Random Spin % = 0`, and engages emergency `Fast Mode` so you never time out on a winning rack (with `<= 14.5s` spin caution and `<= 11.5s` zero-pause reserve).
  - **`COUNTER-BOT` (`< 1.65s/shot` opponent):** compresses think pause to `<= 0.85s`, sets `Random Spin = 0`, and clears the rack fast before a Cheto bot gets another turn.
  - **`MIRROR HUMAN` (`>= 3.2s/shot` human opponent):** blends log-normal rack-complexity thinking pauses (`0.55–4.5s`) toward the opponent's natural cadence with organic `Random Spin %` variation when clock `>= 18s`.
- **Smart AutoQueue AI (`SmartAutoQueueBrain.java`)**
  - Full awareness of all **23 8-Ball** and **9 9-Ball** tables verified directly from `libcrashlytics.so` (`0x104394` / `0x1043f0`) and native selector (`0x2294f8` / `0x230864`, using `tableSelection = 1` with deterministic 1-bit `tables8BallMask`).
  - **Two-Speed Bayesian Break-Cycle Steering (`BrkTrick`):** combines slow (`0.94`) and fast (`0.76`) alternation windows to lock onto alternating server regimes within 4–5 matches, plays high-EV Smooth-Kelly tables on our break (`STRIKE`) with a `<100K` Micro-Bankroll Ladder, and absorbs opponent breaks on cheap burn tables (`SHIELD`, decoupled from self-quarantine & ShadowPool). Proactively invalidates stale `SHIELD` pins as soon as `GameMemoryProbe` latches opponent break mid-match.
  - **Idle-Tier Toxicity Recovery & Anti-Phantom Spend Guard:** gently decays stale `denialEma` / `winOpp` on unplayed unquarantined tables so recovered tables (like `20K`) never freeze permanently, ignores non-table lobby coin spends (e.g. cue recharge), and auto-rebaselines stale `dayStartCoins`/`sessionPeakCoins` across account switches.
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

1. Download `AimKing-free-v24-fortress-signed.apk` from [GitHub Releases](https://github.com/KyleTraffodss/aimking-re/releases).
2. If an older AimKing signed with a different key is installed, uninstall it first; otherwise update directly:
   ```bash
   adb install -r AimKing-free-v24-fortress-signed.apk
   ```
3. Launch **AimKing01** -> **START GAME** -> open the floating 8-ball menu -> **AutoQueue** -> tap **Stealth** (bottom of left sidebar).
4. **Recommended balanced preset (profit + low cheater exposure + human feel):**
   - **Table Choice:** check mid-to-high direct-pot tables matching your bankroll (e.g. `20K`–`10M` or `20M`; avoid `50M` Berlin unless bankroll is large and you accept bank-8-ball risk).
   - **Stealth tab:** `Smart AI: ON`, `BrkTrick: ON`, `Burn: 100-5K`, `Risk Cap: 12%`, `Human AP: ON`, `WR Gov: ON`, `PoolGrd: ON`, `Warmup: ON`, `Stop-Loss: 25%`, `Anti-Stk: 4W`, `Tilt: ON`, `CheatHr: ON`, `Sess: 9 gms`, `Break: 15-30m`, `Daily: 30`.
   - For your main account (`Acc 1`), enable `Stable ID: ON` and tap **`Use Real ID`** once.
5. **Important `Table Choice` Note:** AimKing's `Table Choice` checkboxes display **Prize Pool**, not entry fee (`Bet = Prize / 2`): e.g. `500K` = Bet `250K`, `1M` = Bet `500K`, `2M` = Bet `1M`, `5M` = Bet `2.5M`, `10M` = Bet `5M`. The Stealth HUD shows both (`STRIKE -> 2M (Bet 1M)`).

---

## Stealth Tab Complete Reference

All Stealth settings and counters are isolated per Account Vault slot (`Acc 1`–`Acc 3`). Active cooldown timers (`BREAK`, `TILT BREAK`, `SHADOW POOL`, `STOP-LOSS`, `STREAK COOL`) persist via wall-clock timestamps on disk, so **they continue counting down even if you close AimKing and 8BP**. Whenever any pause is active, the sidebar tab turns amber (`Stealth !`) and auto-refreshes when reopened.

### 1. Status & Quick Actions (`STEALTH PRO`)
- **Status Badge (`READY` / pause reason):** Shows `READY` when AutoQueue is allowed, or the active pause reason + live countdown.
- **`Cap <=20K: ON/OFF`:** Hard-caps 8-Ball selection to `100..20K` prize tables.
- **`Reset Break`:** Immediately clears any active cooldown (`BREAK`, `TILT BREAK`, `SHADOW POOL`, `STOP-LOSS`, `STREAK COOL`), resets win/loss streaks, clears the Shadow-Pool canary, and resets near-cap daily counters.

### 2. Apex AI & Human Stealth (`v24`)
- **`Smart AI: ON/OFF`:** Enables the adaptive EV/Kelly AutoQueue engine. Uses your checked `Table Choice` buttons as a strict whitelist and automatically excludes the 7 special/locked 8-Ball tiers (`15K`, `150K`, `1.5M`, `15M`, `150M`, `200M`, `2B`) unless you only check special tiers.
- **`BrkTrick: ON/OFF`:** Break-cycle steering. Plays high-EV tables (`STRIKE`) when `P(My Break)` is high (`>= 62%`), and drops to `SHIELD` when opponent's break is expected (`<= 38%`). Includes the **Wait-for-Opp-Break Guard** (holds `SHIELD` up to 4 burns until the opponent actually takes their break, then immediately fires `STRIKE`).
- **`Burn: 100-5K / Mask`:** In `SHIELD` mode, `100-5K` burns opponent break turns cheaply on `100..5K` tables; `Mask` restricts `SHIELD` to the cheapest table checked in `Table Choice`.
- **`WR Gov: ON/OFF`:** Break-Preserving Win-Rate Governor — cools high UEBA `Heat` / `20G WR` by shifting non-break turns into `SHIELD` without wasting strong our-break turns.
- **`PoolGrd: ON/OFF`:** Shadow-Pool Canary — monitors recent 1-turn opponent denials, fast losses, and slow queues (`22–65s`); pauses 45m (`SHADOW POOL`) if score `>= 75%`. Turning `PoolGrd: OFF` immediately clears an active `SHADOW POOL` pause.
- **`Warmup: ON/OFF`:** Starts Match #1 of a fresh session in cautious `PROBE` mode (`<= 4%` risk, bypassed if `Risk Cap: OFF`).
- **`Human AP: ON/OFF`:** Clock-aware analytical think pauses (`0.55–4.5s`), `MIRROR HUMAN` cadence matching, `COUNTER-BOT` fast clear (`< 1.65s/shot` opponents), and `<= 9.5s` `CLUTCH` anti-timeout release.
- **`AutoSpin: AUTO/LOCK`:** Dynamically adjusts native `Random Spin %` and `Fast Mode` based on remaining shot clock and opponent profile, restoring your exact baseline after every turn/match.
- **`3D Overlay: ON/OFF` (Experimental):** Toggles the opt-in GLES 3.00 overlay flag (`enable_custom_overlay.txt`). Note: `SmarterAimEngine.java` (direct shots only) and `ShotOverlayController.java` are currently **experimental scaffolds** and are not wired into the active production game frame loop; AimKing's native `libcrashlytics.so` renderer remains the active aim-line renderer.
- **`Risk Cap: 6% / 12% / 20% / 35% / 50% / Flat 50% / Flat 65% / Flat 75% / OFF`:** Positive caps (`6%–50%`) scale dynamically via Smooth Kelly, Warmup, and `PROBE` safety slicing. **`Flat 50% / 65% / 75%`** enforce a hard anti-all-in ceiling across all modes without Kelly/Warmup/PROBE reductions (still obeying lower native `Coin Limit %`). **`OFF`** disables all Smart risk caps so AutoQueue obeys AimKing's native `Coin Limit %` and `Table Choice` directly.
- **`Reset AI Brain`:** Clears learned break-cycle priors, per-tier EV, UEBA windows, and the `24×23` cheater heatmap for the active slot.

### 3. Account Vault & Coherent ID
- **`Acc 1` / `Acc 2` / `Acc 3`:** Switches between 3 isolated account slots (separate Stealth settings, AI brain, stats, and device ID).
- **`Stable ID: ON/OFF`:** Keeps a persistent device fingerprint per slot instead of randomizing every launch.
- **`Use Real ID`:** Binds the active slot to your physical phone's real device identity.
- **`Rotate ID`:** Generates a new coherent `{model, board, codename, brand}` profile for the active slot (only use when switching to a different 8BP account, never mid-session on the same account).

### 4. Session, Break & Bankroll Guards
- **`Sess: OFF / 6 / 9 / 12 gms` & `Break: OFF / 10-20m / 15-30m / 20-40m`:** Automatically pauses for a randomized break after `N` matches in a session.
- **`Daily: OFF / 20 / 30 / 50`:** Hard daily match cap (pauses `DAILY CAP` until midnight rollover or `Reset Break`).
- **`Profit Cap: OFF / 50K / 200K / 500K / 1M / 5M`:** Stops AutoQueue once daily net profit reaches the target (`PROFIT CAP`).
- **`Stop-Loss: OFF / 15% / 25% / 40%`:** Pauses (`STOP-LOSS`, 20–35m) if coins drop by the chosen percentage from session peak (evaluated pre-escrow, with Legendary Cue cashback losses properly tracked). Setting `OFF` clears an active `STOP-LOSS` pause.

### 5. Anti-Streak & Cheater Shield
- **`Anti-Stk: OFF / 3W / 4W / 5W / 6W`:** Pauses (`STREAK COOL`, 8–15m) after `N` consecutive wins. Setting `OFF` clears an active `STREAK COOL` pause.
- **`Tilt: ON/OFF`:** Pauses (`TILT BREAK`, 25–40m) after **2 consecutive losses in `STRIKE` or `PROBE` mode** (regardless of table prize size, e.g. `100K`, `200K`, `1M`, or `10M`). Deliberate cheap losses in `SHIELD` mode do **not** count toward `Tilt`. Setting `Tilt: OFF` immediately clears an active `TILT BREAK` pause.
- **`CheatHr: ON/OFF`:** Caps 8-Ball entry fee `<= 250K` (`500K` prize) during hours locally flagged as cheater-dense.

---

## Building & Testing from Source

Requires JDK 21 (targeting Java 8 bytecode), Android SDK Platform 35 + Build-Tools 35.0.0 (`d8`, `zipalign`, `apksigner`), Python 3.10+, signing keystore `tools/aimking.keystore`, and base APK `releases/AimKing-free-v22-human-signed.apk`:

```bash
python tests/run_all_audits.py
python build_v24.py
```

Output APK is written and verified at `releases/AimKing-free-v24-fortress-signed.apk`.

---

## Repository Structure

- `build_v24.py` — Active reproducible DEX compile, `classes.dex` patch (`effectiveConfigVersion`), binary integrity check, `zipalign`, and `apksigner` pipeline.
- `releases/` — Built APKs (`AimKing-free-v24-fortress-signed.apk`, base `v22`, plus canonical phone-captured `AimKing-free-v23-apex-signed.apk` backup) and `releases/archive/` (stock & legacy builds, gitignored).
- `v5work/dumper/com/akfree/` — Injected `classes3.dex` sources: **production** (`SmartAutoQueueBrain`, `AqTuner`, `AutoPlayHumanizer`, `GameMemoryProbe`, `StealthConfig`, `InGameStealthUi`) and **experimental/scaffold** (`SmarterAimEngine`, `ShotOverlayRenderer`, `ShotOverlayController`).
- `tools/` — `Humanizer.java` (persistent 3-slot Account Vault), `live_monitor.py` (human-readable Indonesian PC live ADB dashboard — terminal & local Web UI via `python tools/live_monitor.py --web`), `smali.jar`, `baksmali.jar`, and `aimking.keystore` (binaries gitignored).
- `tests/` — Permanent offline regression, hot-path benchmark, and synthetic Monte Carlo suite (`python tests/run_all_audits.py`, `686` checks). Note: offline checks & Monte Carlo validate internal math/logic consistency and prevent regressions; `UEBA Heat`, `ShadowPool`, `WR Gov`, and `Two-Speed Break` are local risk/pacing heuristics (not a Miniclip server replica) and do not guarantee real-world profit or ban immunity.
- `smarter_aim/` — PC research Python 3D-spin billiard physics model, shot planner (direct + 1-cushion bank + `find_best_fit`), Unicorn ARM64 calibration suite, and offline AutoQueue research scheduler.
- `research/` — Static analysis dumps, notes, probes (`dumps/`, `re/`, `rea-analysis/`, `probe/`, separate screen-color prototype `aimking-clone/`) and gitignored unpacked binaries (`unpacked/{ak,apk,lib}/`).
- `scripts/legacy/` — Archived pre-reorganization `build_v16..v22.py`, `patch*.py`, and Frida/decryption scripts (historical reference; paths not maintained).
- `NOTES.md` & `HANDOFF.md` — Cross-model/harness changelog, hard binary invariants, verified offsets, and project history.
