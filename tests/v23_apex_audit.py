import subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JDK = Path(r"C:\Users\acera\tools\jdk\jdk-21.0.13+9\bin")
JAVAC = JDK / "javac.exe"
JAVA = JDK / "java.exe"
ANDROID_JAR = Path(r"C:\Users\acera\tools\android-sdk\platforms\android-35\android.jar")
DUMPER = ROOT / "v5work" / "dumper" / "com" / "akfree"
HUMANIZER = ROOT / "tools" / "Humanizer.java"

HARNESS = r'''
import com.akfree.AqTuner;
import com.akfree.AutoPlayHumanizer;
import com.akfree.GameMemoryProbe;
import com.akfree.Humanizer;
import com.akfree.P00FortressShield;
import com.akfree.SmartAutoQueueBrain;
import com.akfree.StealthConfig;
import java.io.File;

public class V23ApexAudit {
    static int pass = 0, fail = 0;

    static void check(boolean cond, String msg) {
        if (cond) pass++;
        else { fail++; System.out.println("FAIL: " + msg); }
    }

    static final class FullNativeGate implements AutoPlayHumanizer.NativeControlGate {
        boolean ap = true;
        int spinPct = 25;
        boolean fastMode = false;
        public boolean readAutoPlayEnabled() { return ap; }
        public void writeAutoPlayEnabled(boolean enabled) { ap = enabled; }
        public int readRandomSpinPct() { return spinPct; }
        public void writeRandomSpinPct(int pct) { spinPct = pct; }
        public boolean readFastMode() { return fastMode; }
        public void writeFastMode(boolean fast) { fastMode = fast; }
    }

    public static void main(String[] args) throws Exception {
        File tmpDir = new File(args[0]);
        StealthConfig.setBaseDirForTest(tmpDir.getAbsolutePath());
        Humanizer.setBaseDirForTest(tmpDir.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.setSeedForTest(23L);
        AutoPlayHumanizer.setSeedForTest(23L);

        // === 1. Native AutoPlay Tactical Autopilot (Random Spin % + Fast Mode) ===
        FullNativeGate gate = new FullNativeGate();
        AutoPlayHumanizer.setTestGateForTest(gate);
        long t = 1_700_000_000_000L;

        // 1a. Normal human opponent with ample clock (26s, high heat=60): keeps natural spin (>25%) & Fast Mode OFF
        gate.ap = true; gate.spinPct = 25; gate.fastMode = false;
        AutoPlayHumanizer.onMatchTickV23(t, true, true, true, 2, 5, 1, 26.0, 60, false, 5.5);
        check(!gate.ap && AutoPlayHumanizer.isHoldingPause(), "MIRROR mode pauses naturally on turn start");
        check(AutoPlayHumanizer.getStatusTag().startsWith("MIRROR"), "HUD shows MIRROR for 5.5s human opp: " + AutoPlayHumanizer.getStatusTag());
        check(gate.spinPct >= 25 && gate.spinPct <= 40, "Ample clock + heat=60 keeps organic Random Spin % (" + gate.spinPct + ")");
        check(!gate.fastMode, "Normal human match keeps Fast Mode OFF");

        // 1b. Clock caution zone (13.0s): disables Random Spin % = 0 so shot finishes safely
        AutoPlayHumanizer.onMatchTickV23(t + 5000L, true, true, true, 2, 5, 1, 13.0, 60, false, 5.5);
        check(gate.ap && !AutoPlayHumanizer.isHoldingPause(), "Think window completed -> AutoPlay released");
        check(gate.spinPct == 0, "Caution clock (13.0s <= 14.5s) zeros Random Spin % to prevent spin stall");

        // 1c. HARD CLUTCH (8.8s <= 9.5s): releases AP immediately & zeros Random Spin, NEVER auto-enables Fast Mode!
        AutoPlayHumanizer.onMatchTickV23(t + 5200L, true, true, true, 3, 6, 1, 8.8, 60, false, 5.5);
        check(gate.ap && !AutoPlayHumanizer.isHoldingPause(), "CLUTCH releases AutoPlay immediately");
        check(gate.spinPct == 0 && !gate.fastMode, "CLUTCH forces Random Spin=0 while keeping Fast Mode OFF");
        check(AutoPlayHumanizer.getStatusTag().contains("CLUTCH") && !AutoPlayHumanizer.getStatusTag().contains("FAST"),
                "CLUTCH HUD shows CLUTCH without auto-FAST: " + AutoPlayHumanizer.getStatusTag());

        // 1d. End of turn / match restores user's EXACT original Random Spin % (25) and Fast Mode (false)!
        AutoPlayHumanizer.onMatchEnded();
        check(gate.spinPct == 25 && !gate.fastMode && gate.ap,
                "onMatchEnded() restores user's original spin=25, fast=false, ap=true");

        // 1e. COUNTER-BOT mode (opponent detected <1.65s/shot bot): brisk human cadence (1.15s..1.95s), Spin<=10, Fast=false!
        AutoPlayHumanizer.onMatchTickV23(t + 20_000L, true, true, true, 4, 3, 1, 27.0, 20, true, 1.15);
        check(gate.spinPct <= 10 && !gate.fastMode, "COUNTER-BOT trims Spin<=10 and NEVER forces Fast Mode=true");
        check(AutoPlayHumanizer.getStatusTag().startsWith("CBOT"), "HUD shows CBOT: " + AutoPlayHumanizer.getStatusTag());
        check(!gate.ap && AutoPlayHumanizer.isHoldingPause(), "COUNTER-BOT still holds natural human pause >= 1.15s");
        AutoPlayHumanizer.onMatchTickV23(t + 22_050L, true, true, true, 4, 3, 1, 25.0, 20, true, 1.15);
        check(gate.ap && !AutoPlayHumanizer.isHoldingPause(), "COUNTER-BOT releases cleanly within <= 2.0s");
        AutoPlayHumanizer.onMatchEnded();
        check(gate.spinPct == 25 && !gate.fastMode, "Restores user settings cleanly after COUNTER-BOT match");

        // === 2. Break-Preserving WR Governor & Smooth Dynamic Kelly ===
        SmartAutoQueueBrain.resetForTest();
        // Simulate 12 wins / 1 loss (92% WR, Heat ~70) ending with OPPONENT break so next break is OURS (~78%)!
        for (int i = 0; i < 12; i++) {
            int brk = (i % 2 == 0) ? GameMemoryProbe.BREAK_OURS : GameMemoryProbe.BREAK_OPPONENT;
            SmartAutoQueueBrain.recordMatchV21(0, 12, true, brk, false, false, (brk == 1),
                    false, false, 6, i, i, 19_000_000L, 30_600_000L, SmartAutoQueueBrain.MODE_STRIKE);
        }
        // Final match #13: opponent break -> loss (lossStreak=1), so next match is OUR break (~75%+)!
        SmartAutoQueueBrain.recordMatchV21(0, 12, false, GameMemoryProbe.BREAK_OPPONENT, true, true, false,
                false, false, 6, 12, 12, 19_000_000L, 30_600_000L, SmartAutoQueueBrain.MODE_STRIKE);

        int mask20kTo10m = 0;
        for (int b = 5; b <= 15; b++) mask20kTo10m |= (1 << b);
        SmartAutoQueueBrain.Decision dStrike = SmartAutoQueueBrain.decideV21(
                0, mask20kTo10m, 30_600_000L, 100, false, false, true, true, 12,
                32_450_000L, 0, 1, 6, 13, 13, 19_000_000L, true, false);
        check(dStrike.mode == SmartAutoQueueBrain.MODE_STRIKE,
                "Break-Preserving WR Gov NEVER wastes our high-EV break into SHIELD (got mode=" + dStrike.mode + ")");
        check(dStrike.effectiveRiskPct >= 7.5,
                "Smooth Kelly avoids 4.68% chokehold at lossStreak=1 + Heat=70 (got " + String.format("%.2f%%", dStrike.effectiveRiskPct) + ")");

        // When next match is NOT our strong break (after OUR break -> pMyBreak <= 0.35), WR Gov / BrkTrick cools cleanly in SHIELD
        SmartAutoQueueBrain.recordMatchV21(0, 13, true, GameMemoryProbe.BREAK_OURS, false, false, true,
                false, false, 6, 13, 13, 19_000_000L, 33_000_000L, SmartAutoQueueBrain.MODE_STRIKE);
        SmartAutoQueueBrain.Decision dShield = SmartAutoQueueBrain.decideV21(
                0, mask20kTo10m, 33_000_000L, 100, false, false, true, true, 12,
                33_000_000L, 1, 0, 6, 14, 14, 19_000_000L, true, false);
        check(dShield.mode == SmartAutoQueueBrain.MODE_SHIELD && dShield.tier <= 3,
                "Opponent-break turn still cleanly enters cheap SHIELD (got " + dShield.tierLabel + ")");

        // === 3. SHIELD Wait-for-Opp-Break guard (holds SHIELD up to 4 burns until opponent breaks, then STRIKE!) ===
        SmartAutoQueueBrain.recordMatchV21(0, 1, true, GameMemoryProbe.BREAK_OURS, false, false, false,
                false, false, 6, 14, 14, 19_000_000L, 33_000_100L, SmartAutoQueueBrain.MODE_SHIELD);
        SmartAutoQueueBrain.Decision dHold = SmartAutoQueueBrain.decideV21(
                0, mask20kTo10m, 33_000_100L, 100, false, false, true, true, 12,
                33_000_100L, 2, 0, 6, 15, 15, 19_000_000L, false, false);
        check(dHold.mode == SmartAutoQueueBrain.MODE_SHIELD && dHold.tier <= 3,
                "SHIELD Wait-for-Opp-Break guard holds cheap SHIELD when we unexpectedly got OUR break (got mode=" + dHold.mode + ")");

        // Once opponent finally takes their break on cheap SHIELD table, next match immediately fires STRIKE!
        SmartAutoQueueBrain.recordMatchV21(0, 0, false, GameMemoryProbe.BREAK_OPPONENT, false, false, false,
                false, false, 6, 15, 15, 19_000_000L, 33_000_050L, SmartAutoQueueBrain.MODE_SHIELD);
        SmartAutoQueueBrain.Decision dStrikeAfterBurn = SmartAutoQueueBrain.decideV21(
                0, mask20kTo10m, 33_000_050L, 100, false, false, true, true, 12,
                33_000_050L, 0, 1, 6, 16, 16, 19_000_000L, false, false);
        check(dStrikeAfterBurn.mode == SmartAutoQueueBrain.MODE_STRIKE,
                "Opponent break on SHIELD immediately unlocks STRIKE on big table (got mode=" + dStrikeAfterBurn.mode + ")");

        // Hard 4-burn safety valve: 4 consecutive OUR breaks in SHIELD escapes SHIELD cleanly (never infinite loop)
        for (int b = 0; b < 4; b++) {
            SmartAutoQueueBrain.recordMatchV21(0, 0, true, GameMemoryProbe.BREAK_OURS, false, false, false,
                    false, false, 6, 16 + b, 16 + b, 19_000_000L, 33_000_100L, SmartAutoQueueBrain.MODE_SHIELD);
        }
        SmartAutoQueueBrain.Decision dEscape4 = SmartAutoQueueBrain.decideV21(
                0, mask20kTo10m, 33_000_100L, 100, false, false, true, true, 12,
                33_000_100L, 4, 0, 6, 20, 20, 19_000_000L, false, false);
        check(dEscape4.mode != SmartAutoQueueBrain.MODE_SHIELD,
                "Hard 4-burn safety valve escapes SHIELD if server gives 4 OUR breaks in a row (got mode=" + dEscape4.mode + ")");

        // === 4. Anti-Single-Table-Lock test (30.78M bankroll, 12% Risk Cap, 12 consecutive STRIKE matches) ===
        SmartAutoQueueBrain.resetForTest();
        SmartAutoQueueBrain.setSeedForTest(231L);
        int distinctMask = 0;
        int maxRunSame = 1, curRunSame = 0, lastT = -1;
        for (int m = 0; m < 12; m++) {
            SmartAutoQueueBrain.recordMatchV21(0, (lastT >= 0 ? lastT : 13), true, GameMemoryProbe.BREAK_OPPONENT,
                    false, false, false, false, false, 7, m + 1, m + 1, 30_780_000L, 30_780_000L, SmartAutoQueueBrain.MODE_SHIELD);
            SmartAutoQueueBrain.Decision dRot = SmartAutoQueueBrain.decideV21(
                    0, mask20kTo10m, 30_780_000L, 100, false, false, true, true, 12,
                    30_780_000L, 1, 0, 7, m + 1, m + 1, 30_780_000L, false, false);
            distinctMask |= (1 << dRot.tier);
            if (dRot.tier == lastT) curRunSame++; else curRunSame = 1;
            if (curRunSame > maxRunSame) maxRunSame = curRunSame;
            lastT = dRot.tier;
        }
        int distinctCount = Integer.bitCount(distinctMask);
        check(distinctCount >= 3, "Multi-tier rotation uses >=3 distinct profitable tables at 30.78M (actual=" + distinctCount + ")");
        check(maxRunSame <= 2, "Never locks on 1 table >2x in a row (maxRunSame=" + maxRunSame + ")");

        // === 5. effectiveConfigVersion cache-busting contract (libcrashlytics.so @ 0x2298e0) ===
        AqTuner.resetForTest();
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.antiStreakMax = 0;
        StealthConfig.tiltWalkAwayEnabled = false;
        StealthConfig.smartAutoQueueEnabled = true;
        StealthConfig.save();
        String rawCfg = "{\"tables8BallMask\":" + mask20kTo10m
                + ",\"gameType\":0,\"tableSelection\":1,\"maximumTable8Ball\":0,\"lowerSteps8BallMin\":0,\"lowerSteps8BallMax\":0"
                + ",\"tables9BallMask\":511,\"coinPercentage\":100,\"enabled\":true}";
        long baseVer = 7L;
        AqTuner.tuneAt(rawCfg, t + 100L);
        long v1 = AqTuner.effectiveConfigVersion(baseVer);
        AqTuner.tuneAt(rawCfg, t + 150L);
        long v2 = AqTuner.effectiveConfigVersion(baseVer);
        check(v1 == v2, "Unchanged JSON keeps effectiveConfigVersion stable (zero native re-parse overhead)");

        // Trigger pause -> JSON flips enabled:false -> effectiveConfigVersion MUST increment!
        StealthConfig.cooldownUntilMs = t + 600_000L;
        StealthConfig.pauseReason = "STREAK COOL";
        StealthConfig.save();
        AqTuner.tuneAt(rawCfg, t + 3000L);
        long vPaused = AqTuner.effectiveConfigVersion(baseVer);
        check(vPaused > v2, "Pause (enabled:false) bumps effectiveConfigVersion (" + v2 + " -> " + vPaused + ")");

        // Clear pause -> JSON flips back enabled:true -> effectiveConfigVersion MUST increment again!
        AqTuner.resetCooldownAndSession();
        AqTuner.tuneAt(rawCfg, t + 6000L);
        long vResumed = AqTuner.effectiveConfigVersion(baseVer);
        check(vResumed > vPaused, "Resume (enabled:true) bumps effectiveConfigVersion (" + vPaused + " -> " + vResumed + ")");

        // === 6. REGULAR_MASK_8BALL locked-table exclusion (never picks M95/M28/M96/M97/M29/M716/M717) ===
        SmartAutoQueueBrain.resetForTest();
        SmartAutoQueueBrain.setSeedForTest(999L);
        int lockedMask = (1 << 4) | (1 << 7) | (1 << 11) | (1 << 16) | (1 << 20) | (1 << 21) | (1 << 22);
        long[] testBankrolls = new long[] { 100_000L, 1_500_000L, 29_899_449L, 150_000_000L, 5_000_000_000L };
        boolean hitLocked = false;
        for (int b = 0; b < testBankrolls.length; b++) {
            for (int r = 0; r < 10; r++) {
                SmartAutoQueueBrain.Decision dAll = SmartAutoQueueBrain.decideV21(
                        0, 8388607, testBankrolls[b], 100, false, false, true, true, 12,
                        testBankrolls[b], 0, 0, 8, (r == 0 ? 0 : r), r, testBankrolls[b], false, (r == 0));
                if ((lockedMask & (1 << dAll.tier)) != 0) hitLocked = true;
            }
        }
        check(!hitLocked, "REGULAR_MASK_8BALL never selects any of the 7 special/locked tiers (15K/150K/1.5M/15M/150M/200M/2B)");

        // === 7. Strict Table Choice whitelist: unchecking 1M (bit 10 = Bet 500K) NEVER enters bit 10 ===
        int maskNo1M = (1 << 12) | (1 << 13) | (1 << 14) | (1 << 15); // 2M (Bet 1M) .. 10M (Bet 5M)
        boolean hitBit10 = false;
        for (int r = 0; r < 25; r++) {
            SmartAutoQueueBrain.Decision dNo1M = SmartAutoQueueBrain.decideV21(
                    0, maskNo1M, 29_899_449L, 100, false, false, true, false, 12,
                    29_899_449L, 0, 0, 8, (r == 0 ? 0 : r), r, 29_899_449L, false, (r == 0));
            if (dNo1M.tier == 10 || (maskNo1M & (1 << dNo1M.tier)) == 0) hitBit10 = true;
        }
        check(!hitBit10, "Unchecking 1M (Bet 500K) strictly obeys Table Choice whitelist across Warmup/PROBE/STRIKE");
        check(SmartAutoQueueBrain.getHudSummary(0).contains("(Bet "), "HUD summary shows both Prize and Bet: " + SmartAutoQueueBrain.getHudSummary(0));

        // === 8. Cross-process Reset Break sync: :lbcore reset clears P00 winStreak & near-cap dailyMatches ===
        AqTuner.resetForTest();
        StealthConfig.sessionLimitEnabled = true;
        StealthConfig.sessionMaxMatches = 9;
        StealthConfig.dailyMatchCap = 30;
        StealthConfig.antiStreakMax = 4;
        StealthConfig.dailyMatches = 26;
        StealthConfig.save();
        // Simulate 3 wins in P00 -> winStreak=3, dailyMatches=29 (1 away from both STREAK COOL and DAILY CAP!)
        for (int w = 0; w < 3; w++) {
            AqTuner.recordFullOutcomeAt(0, 12, true, GameMemoryProbe.BREAK_OURS, false, false,
                    SmartAutoQueueBrain.MODE_STRIKE, t + 100_000L + w * 20_000L);
        }
        check(StealthConfig.curWinStreak == 3 && StealthConfig.dailyMatches == 29,
                "Pre-reset state: winStreak=3, dailyMatches=29");
        // Simulate :lbcore tapping Reset Break (updates disk file ONLY, without touching P00's AqTuner.winStreak directly!)
        StealthConfig.resetSessionAndCooldown();
        // Bump mtime cleanly to mirror cross-process write seconds later
        File cfgFile = StealthConfig.configFile();
        cfgFile.setLastModified(System.currentTimeMillis() + 5000L);
        // Simulate P00 still thinking it has old cachedMtime by winning 1 match directly in P00
        AqTuner.recordFullOutcomeAt(0, 12, true, GameMemoryProbe.BREAK_OURS, false, false,
                SmartAutoQueueBrain.MODE_STRIKE, t + 200_000L);
        String afterWinJson = AqTuner.tuneAt(rawCfg, t + 200_500L);
        check("".equals(StealthConfig.pauseReason) && afterWinJson.contains("\"enabled\":true"),
                "Winning 1 match after cross-process Reset Break keeps enabled:true (pauseReason=" + StealthConfig.pauseReason + ")");
        check(StealthConfig.curWinStreak == 1 && StealthConfig.dailyMatches == 1,
                "Cross-process sync yields curWinStreak=1, dailyMatches=1 (got " + StealthConfig.curWinStreak + "/" + StealthConfig.dailyMatches + ")");

        // === 9. Risk Cap 50% and Risk Cap OFF (0) contract & persistence ===
        StealthConfig.smartRiskPct = 50;
        StealthConfig.save();
        StealthConfig.reload(true);
        check(StealthConfig.smartRiskPct == 50, "Risk Cap 50% persists across StealthConfig reload");

        StealthConfig.smartRiskPct = 0;
        StealthConfig.save();
        StealthConfig.reload(true);
        check(StealthConfig.smartRiskPct == 0, "Risk Cap OFF (0) persists without clamping back to 2%");

        SmartAutoQueueBrain.resetBrain();
        SmartAutoQueueBrain.recordMatchV21(0, 0, true, GameMemoryProbe.BREAK_OPPONENT,
                false, false, false, false, false, 10, 1, 1, 32_000_000L, 32_000_000L, SmartAutoQueueBrain.MODE_SHIELD);
        int[] riskCapLearn = {GameMemoryProbe.BREAK_OURS, GameMemoryProbe.BREAK_OPPONENT,
                GameMemoryProbe.BREAK_OURS, GameMemoryProbe.BREAK_OPPONENT};
        for (int side : riskCapLearn) {
            SmartAutoQueueBrain.recordMatchV21(0, 0, true, side,
                    false, false, false, false, false, 10, 1, 1, 32_000_000L, 32_000_000L, SmartAutoQueueBrain.MODE_PROBE);
        }
        check(SmartAutoQueueBrain.getBreakEvidenceCount(0) >= 4,
                "50% fee-cap fixture is backed by sufficient break observations");
        int bigMask = (1 << 15) | (1 << 17) | (1 << 18) | (1 << 19); // 10M (Bet 5M), 20M (Bet 10M), 30M (Bet 15M), 50M (Bet 25M)
        // At 32M coins with Risk Cap 50% -> feeLimit = 16M -> can unlock 30M prize (Bet 15M), never 50M prize (Bet 25M)
        SmartAutoQueueBrain.Decision d50 = SmartAutoQueueBrain.decideV21(
                0, bigMask, 32_000_000L, 100, false, false, true, true, 50,
                32_000_000L, 0, 0, 10, 1, 1, 32_000_000L, false, false);
        check(d50.effectiveRiskPct >= 49.0 && d50.effectiveRiskPct <= 50.0,
                "Risk Cap 50% reaches full 50% (not silently capped at 40%), got " + d50.effectiveRiskPct);
        check(SmartAutoQueueBrain.entryFee(0, d50.tier) <= 16_000_000L,
                "Risk Cap 50% on 32M stays <= 16M fee (got " + d50.tierLabel + ")");

        // At 32M coins with Risk Cap OFF (0) & Coin Limit 100% -> effectiveRiskPct=100% -> 50M prize (Bet 25M) is eligible!
        SmartAutoQueueBrain.Decision dOff = SmartAutoQueueBrain.decideV21(
                0, (1 << 19), 32_000_000L, 100, false, false, true, true, 0,
                32_000_000L, 0, 0, 10, 0, 0, 32_000_000L, true, true);
        check(dOff.effectiveRiskPct == 100.0 && dOff.tier == 19,
                "Risk Cap OFF (0) obeys userCoinPct=100% directly even during Warmup/WRGov (got risk=" + dOff.effectiveRiskPct + ", tier=" + dOff.tierLabel + ")");

        // Risk Cap OFF (0) still obeys AimKing's native Coin Limit % (e.g. userCoinPct=35% -> feeLimit=11.2M -> 20M prize / Bet 10M)
        SmartAutoQueueBrain.Decision dOff35 = SmartAutoQueueBrain.decideV21(
                0, bigMask, 32_000_000L, 35, false, false, true, true, 0,
                32_000_000L, 0, 0, 10, 1, 1, 32_000_000L, false, false);
        check(dOff35.effectiveRiskPct == 35.0 && SmartAutoQueueBrain.entryFee(0, dOff35.tier) <= 11_200_000L,
                "Risk Cap OFF (0) still respects native Coin Limit 35% (got risk=" + dOff35.effectiveRiskPct + ", tier=" + dOff35.tierLabel + ")");

        // === 10. Audited Bug #1 & #2 regressions: Heatmap clears on Reset reload + GameMemoryProbe oppTurn start ===
        SmartAutoQueueBrain.resetForTest();
        for (int k = 0; k < 4; k++) {
            SmartAutoQueueBrain.recordMatchV21(0, 13, false, GameMemoryProbe.BREAK_OPPONENT, true, true, false,
                    true, false, 22, k, k, 30_000_000L, 25_000_000L, SmartAutoQueueBrain.MODE_STRIKE);
        }
        check(SmartAutoQueueBrain.isHourTierHot(0, 22, 13), "Pre-reset heatmap marks (hour=22, tier=13) HOT");
        // Simulate cross-process Reset AI Brain writing empty heatmap file, then reload(true) in P00
        File bf = new File(tmpDir, "aq_brain_s" + StealthConfig.getActiveSlot() + ".properties");
        java.io.FileOutputStream bfOut = new java.io.FileOutputStream(bf, false);
        bfOut.write("g8.matches=0\nhud.tier=-1\n".getBytes("UTF-8"));
        bfOut.close();
        SmartAutoQueueBrain.reload(true);
        check(!SmartAutoQueueBrain.isHourTierHot(0, 22, 13), "Cross-process Reset AI Brain clears stale P00 RAM heatmap cells");

        final int[] probeOppTurns = new int[] { 0 };
        final boolean[] probeCue = new boolean[] { true };
        GameMemoryProbe.setTestBackendForTest(new GameMemoryProbe.TestBackend() {
            public GameMemoryProbe.MatchSnapshot sample(long nowMs) {
                GameMemoryProbe.MatchSnapshot s = new GameMemoryProbe.MatchSnapshot();
                s.probeAvailable = true;
                s.inActiveGame = true;
                s.myTurns = 1;
                s.oppTurns = probeOppTurns[0];
                s.cueEnabled = probeCue[0];
                s.lastPlayerSide = GameMemoryProbe.BREAK_OURS;
                s.turnDurationSec = 30.0;
                s.playerRemainingSec = 25.0;
                return s;
            }
        });
        GameMemoryProbe.pollIfDue(t + 300_000L, true);
        check(GameMemoryProbe.isMyTurnNow(), "GameMemoryProbe detects our turn when cueEnabled=true");
        // Turn switches to opponent (oppTurns increments 0->1, cueEnabled=false, lastPlayer still points to us until opp shoots)
        probeCue[0] = false;
        probeOppTurns[0] = 1;
        GameMemoryProbe.pollIfDue(t + 301_000L, true);
        check(!GameMemoryProbe.isMyTurnNow(), "GameMemoryProbe immediately drops isMyTurnNow=false when oppTurns increments");

        // === 11. Legendary Cue Cashback on LOSS vs Real WIN + Escrow STOP-LOSS + High-Stake Entry + SHIELD Tilt ===
        GameMemoryProbe.setTestBackendForTest(null);
        File dir11a = new File(tmpDir, "s11a"); dir11a.mkdirs();
        StealthConfig.setBaseDirForTest(dir11a.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.resetBrain();
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.antiStreakMax = 0;
        StealthConfig.stopLossPct = 0;
        StealthConfig.tiltWalkAwayEnabled = false;
        StealthConfig.shadowPoolGuard = false;
        StealthConfig.save();

        double[] tick = new double[15];
        long lt = t + 400_000L;
        final boolean[] observedGame = new boolean[] { true };
        final int[] observedOppWins = new int[] { 0 };
        GameMemoryProbe.TestBackend observedBackend = new GameMemoryProbe.TestBackend() {
            public GameMemoryProbe.MatchSnapshot sample(long nowMs) {
                GameMemoryProbe.MatchSnapshot s = new GameMemoryProbe.MatchSnapshot();
                s.probeAvailable = true;
                s.inActiveGame = observedGame[0];
                s.oppTurns = 1;
                s.opponentWins = observedOppWins[0];
                return s;
            }
        };
        GameMemoryProbe.setTestBackendForTest(observedBackend);
        // 11a. Legendary Cue 21% cashback (+2.098M) after 10M bet MUST record LOSS, never WIN!
        tick[6] = 35_864_222.0;
        AqTuner.jitterAt(tick, lt);
        tick[6] = 25_864_222.0; // -10M bet (tier 17 / 20M prize)
        AqTuner.jitterAt(tick, lt + 2_000L);
        GameMemoryProbe.pollIfDue(lt + 4_000L, true);
        observedOppWins[0] = 1;
        GameMemoryProbe.pollIfDue(lt + 20_000L, true);
        check(GameMemoryProbe.didOpponentWinCounterIncrement(), "cashback loss has observed opponent counter increment");
        observedGame[0] = false;
        tick[6] = 27_962_721.0; // +2.098M Legendary Cue cashback on LOSS after 25s
        AqTuner.jitterAt(tick, lt + 27_000L);
        check(StealthConfig.totalLosses == 1 && StealthConfig.totalWins == 0,
                "Legendary Cue 21% cashback (+2.1M on 10M bet) records LOSS, never fake WIN (W=" + StealthConfig.totalWins + ", L=" + StealthConfig.totalLosses + ")");
        check(StealthConfig.curLossStreak == 1 && StealthConfig.curWinStreak == 0,
                "Cashback LOSS updates curLossStreak=1, curWinStreak=0");

        // 11b. Real WIN payout (+19.4M on 10M bet after rental tax) MUST record WIN!
        tick[6] = 17_962_721.0; // -10M bet
        observedGame[0] = true;
        AqTuner.jitterAt(tick, lt + 40_000L);
        tick[6] = 37_362_721.0; // +19.4M win payout (1.94x fee)
        AqTuner.jitterAt(tick, lt + 70_000L);
        check(StealthConfig.totalWins == 1 && StealthConfig.curWinStreak == 1,
                "Real 1.94x win payout records WIN cleanly (W=" + StealthConfig.totalWins + ")");

        // 11c. Escrowed bet on fallback completedPrevLoss must NOT falsely trigger STOP-LOSS!
        observedOppWins[0] = 0;
        File dir11c = new File(tmpDir, "s11c"); dir11c.mkdirs();
        StealthConfig.setBaseDirForTest(dir11c.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.resetBrain();
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.antiStreakMax = 0;
        StealthConfig.stopLossPct = 25;
        StealthConfig.tiltWalkAwayEnabled = false;
        StealthConfig.shadowPoolGuard = false;
        StealthConfig.save();
        long st = t + 600_000L;
        tick[6] = 40_000_000.0; // peak = 40M
        AqTuner.jitterAt(tick, st);
        tick[6] = 37_500_000.0; // Match 1: -2.5M bet (6.25% drawdown)
        AqTuner.jitterAt(tick, st + 2_000L);
        GameMemoryProbe.pollIfDue(st + 5_000L, true);
        observedOppWins[0] = 1;
        GameMemoryProbe.pollIfDue(st + 20_000L, true);
        observedGame[0] = false;
        tick[6] = 27_500_000.0; // Match 2 starts 30s later (-10M bet escrowed!) -> fallback loss of Match 1 only
        AqTuner.jitterAt(tick, st + 32_000L);
        check("".equals(StealthConfig.pauseReason),
                "Escrowed Match-2 bet (-10M) does NOT falsely trip STOP-LOSS for 6.25% Match-1 loss (reason=" + StealthConfig.pauseReason + ")");

        // 11d. High-stake >80% bet entry (25M Berlin on 29M coins) must NOT falsely trigger account switch!
        File dir11d = new File(tmpDir, "s11d"); dir11d.mkdirs();
        StealthConfig.setBaseDirForTest(dir11d.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.resetBrain();
        StealthConfig.stopLossPct = 0;
        StealthConfig.tiltWalkAwayEnabled = false;
        StealthConfig.save();
        long bt = t + 800_000L;
        tick[6] = 29_000_000.0;
        AqTuner.jitterAt(tick, bt);
        tick[6] = 4_000_000.0; // -25M Berlin entry fee (< 0.2 * 29M!)
        AqTuner.jitterAt(tick, bt + 3_000L);
        check(StealthConfig.dayStartCoins == 29_000_000L,
                "25M Berlin entry on 29M coins is NOT misread as account switch (dayStart=" + StealthConfig.dayStartCoins + ")");
        tick[6] = 52_000_000.0; // +48M Berlin win payout
        AqTuner.jitterAt(tick, bt + 35_000L);
        check(StealthConfig.totalWins == 1,
                "High-stake Berlin match tracked end-to-end and recorded WIN (W=" + StealthConfig.totalWins + ")");

        // 11e. Cheap SHIELD burn loss does NOT inflate lossStreak or cause 1-real-loss TILT BREAK!
        File dir11e = new File(tmpDir, "s11e"); dir11e.mkdirs();
        StealthConfig.setBaseDirForTest(dir11e.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.resetBrain();
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.stopLossPct = 0;
        StealthConfig.tiltWalkAwayEnabled = true;
        StealthConfig.shadowPoolGuard = false;
        StealthConfig.save();
        long tt = t + 950_000L;
        AqTuner.recordFullOutcomeAt(0, 0, false, GameMemoryProbe.BREAK_OPPONENT, false, false,
                SmartAutoQueueBrain.MODE_SHIELD, tt);
        check(StealthConfig.curLossStreak == 0 && "".equals(StealthConfig.pauseReason),
                "Deliberate SHIELD burn loss keeps curLossStreak=0");
        AqTuner.recordFullOutcomeAt(0, 13, false, GameMemoryProbe.BREAK_OPPONENT, false, false,
                SmartAutoQueueBrain.MODE_STRIKE, tt + 20_000L);
        check(StealthConfig.curLossStreak == 1 && "".equals(StealthConfig.pauseReason),
                "1 real STRIKE loss after SHIELD burn does NOT trigger TILT BREAK (reason=" + StealthConfig.pauseReason + ")");
        AqTuner.recordFullOutcomeAt(0, 13, false, GameMemoryProbe.BREAK_OPPONENT, false, false,
                SmartAutoQueueBrain.MODE_STRIKE, tt + 40_000L);
        check("TILT BREAK".equals(StealthConfig.pauseReason),
                "2 consecutive real STRIKE losses cleanly trigger TILT BREAK (reason=" + StealthConfig.pauseReason + ")");

        // === 12. Post-Match Outcome Barrier (fixes Stale-Mask Re-Queue Race into quarantined tier 15!) ===
        File dir12 = new File(tmpDir, "s12"); dir12.mkdirs();
        StealthConfig.setBaseDirForTest(dir12.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.resetBrain();
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.antiStreakMax = 0;
        StealthConfig.stopLossPct = 0;
        StealthConfig.tiltWalkAwayEnabled = false;
        StealthConfig.shadowPoolGuard = false;
        StealthConfig.cheaterHourShield = false;
        StealthConfig.winRateGovernor = false;
        StealthConfig.sessionWarmupEnabled = false;
        StealthConfig.smartRiskPct = 25;
        StealthConfig.save();

        final boolean[] inGame12 = new boolean[] { true };
        final int[] finalOppWins12 = new int[] { 0 };
        GameMemoryProbe.setTestBackendForTest(new GameMemoryProbe.TestBackend() {
            public GameMemoryProbe.MatchSnapshot sample(long nowMs) {
                GameMemoryProbe.MatchSnapshot s = new GameMemoryProbe.MatchSnapshot();
                s.probeAvailable = true;
                s.inActiveGame = inGame12[0];
                s.myTurns = 0;
                s.oppTurns = 1;
                s.serverPot = 10_000_000;
                s.opponentWins = finalOppWins12[0];
                s.cueEnabled = false;
                s.lastPlayerSide = GameMemoryProbe.BREAK_OPPONENT;
                return s;
            }
        });
        long rt = t + 1_200_000L;
        int mask12 = (1 << 10) | (1 << 12) | (1 << 15); // 1M, 2M, 10M (Bet 5M)
        String raw12 = "{\"tables8BallMask\":" + mask12
                + ",\"gameType\":0,\"tableSelection\":1,\"maximumTable8Ball\":0,\"lowerSteps8BallMin\":0,\"lowerSteps8BallMax\":0"
                + ",\"tables9BallMask\":511,\"coinPercentage\":100,\"enabled\":true}";
        tick[6] = 28_000_000.0;
        AqTuner.jitterAt(tick, rt);
        // Enter tier 15 (Bet 5M) -> coins drop to 23M
        tick[6] = 23_000_000.0;
        AqTuner.jitterAt(tick, rt + 1_000L);
        // Active game polled (opponent breaks, myTurns=0)
        AqTuner.jitterAt(tick, rt + 5_000L);
        // Capture the explicit final opponent counter while the scene is observable.
        finalOppWins12[0] = 1;
        GameMemoryProbe.pollIfDue(rt + 24_000L, true);
        check(GameMemoryProbe.didOpponentWinCounterIncrement(), "barrier has a real observed opponent counter");
        // 20s later: opponent denies us and GameManager vanishes -> back to lobby!
        inGame12[0] = false;
        AqTuner.jitterAt(tick, rt + 25_000L);
        // A counter observed while the final scene was active already settles the loss.
        // The queue can continue without a pending-grace hold, but must exclude the quarantined tier.
        String holdJson = AqTuner.tuneAt(raw12, rt + 25_200L);

        check(StealthConfig.totalLosses == 1 && holdJson.contains("\"enabled\":true"),
                "opponent-counter loss is already settled, with no stale pending barrier");
        // After 1.3s grace: observeTickAt records the denial loss & quarantines tier 15!
        AqTuner.jitterAt(tick, rt + 26_400L);
        String nextJson = AqTuner.tuneAt(raw12, rt + 26_500L);
        check(nextJson.contains("\"enabled\":true"),
                "AutoQueue resumes enabled:true immediately after loss & quarantine complete");
        check(!nextJson.contains("\"tables8BallMask\":" + (1 << 15)),
                "Next emitted mask NEVER re-enters quarantined tier 15 (" + nextJson + ")");

        // === 12f. One settled loss must never acquire a second WIN from delayed payment.
        File dir12f = new File(tmpDir, "s12f"); dir12f.mkdirs();
        StealthConfig.setBaseDirForTest(dir12f.getAbsolutePath());
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.antiStreakMax = 0;
        StealthConfig.stopLossPct = 0;
        StealthConfig.tiltWalkAwayEnabled = false;
        StealthConfig.shadowPoolGuard = false;
        StealthConfig.save();
        AqTuner.resetForTest();
        SmartAutoQueueBrain.resetBrain();
        observedGame[0] = false;
        GameMemoryProbe.setTestBackendForTest(observedBackend);
        observedOppWins[0] = 0;
        long singleAt = t + 1_600_000L;
        tick[6] = 10_000_000.0;
        AqTuner.jitterAt(tick, singleAt);
        tick[3] = 0.0;
        tick[6] = 9_999_850.0; // Non-table debit: no tier or match may be invented.
        AqTuner.jitterAt(tick, singleAt + 1_000L);
        check(StealthConfig.totalLosses == 0 && StealthConfig.totalWins == 0 && StealthConfig.sessionMatches == 0,
                "non-table debit never creates match/loss without observed evidence");
        tick[6] = 4_999_850.0; // The repository's verified tier 15 has a 5M entry fee.
        check(SmartAutoQueueBrain.entryFee(0, 15) == 5_000_000L, "fixture uses repository-verified tier 15 entry fee");
        observedGame[0] = true;
        AqTuner.jitterAt(tick, singleAt + 2_000L);
        AqTuner.jitterAt(tick, singleAt + 3_000L);

        tick[6] = 4_999_700.0;
        AqTuner.jitterAt(tick, singleAt + 16_000L);
        check(StealthConfig.totalLosses == 0 && StealthConfig.totalWins == 0 && StealthConfig.sessionMatches == 0,
                "non-table debit during an active match cannot settle an unconfirmed loss");
        observedOppWins[0] = 1;
        GameMemoryProbe.pollIfDue(singleAt + 20_000L, true);
        check(GameMemoryProbe.didOpponentWinCounterIncrement(), "duplicate-outcome fixture starts at zero then observes increment");
        observedGame[0] = false;
        AqTuner.jitterAt(tick, singleAt + 20_000L);
        check(StealthConfig.totalLosses == 1 && StealthConfig.totalWins == 0 && StealthConfig.sessionMatches == 1,
                "observed opponent win closes exactly one loss");
        tick[6] = 13_000_000.0; // Large delayed payment: it must not compensate the same loss.
        AqTuner.jitterAt(tick, singleAt + 34_000L);
        check(StealthConfig.totalLosses == 1 && StealthConfig.totalWins == 0 && StealthConfig.sessionMatches == 1,
                "delayed payment never adds a compensating WIN after settled LOSS");

        // === 13. Live-Telemetry Revisions (Two-Speed Break, 20K Unfreeze/Ladder, SHIELD Isolation, Anti-Phantom, Peak Resync, Pre-Lobby Pin) ===
        // 13a. Two-Speed Bayesian Break Detector: after 50/50 random history, 4 consecutive alternating breaks rapidly unlock STRIKE (>=62%)!
        File dir13 = new File(tmpDir, "s13"); dir13.mkdirs();
        StealthConfig.setBaseDirForTest(dir13.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.resetBrain();
        // Inject 12 non-alternating / random breaks so slow posterior hovers near ~50%
        for (int i = 0; i < 12; i++) {
            int brk = (i % 4 < 2) ? GameMemoryProbe.BREAK_OURS : GameMemoryProbe.BREAK_OPPONENT;
            SmartAutoQueueBrain.recordMatchV21(0, 3, true, brk, false, false, false, false, false,
                    7, i, i, 40_000L, 42_000L, SmartAutoQueueBrain.MODE_PROBE);
        }
        // Now server switches back to clean alternation: 5 alternating transitions (-1, +1, -1, +1, -1)
        int[] altSeq = new int[] {
            GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS,
            GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS, GameMemoryProbe.BREAK_OPPONENT
        };
        for (int i = 0; i < altSeq.length; i++) {
            SmartAutoQueueBrain.recordMatchV21(0, 3, true, altSeq[i], false, false, false, false, false,
                    7, 12 + i, 12 + i, 40_000L, 45_000L, SmartAutoQueueBrain.MODE_PROBE);
        }
        double pFastRegime = SmartAutoQueueBrain.predictNextMyBreakProb(0);
        check(pFastRegime >= 0.62,
                "Two-Speed Bayesian Break Detector unlocks STRIKE (>=62%) within 5 alternating transitions (got " + String.format("%.3f", pFastRegime) + ")");

        // 13b. Exact OPPO 45.68K Guest State: idle-tier decay + Micro-Bankroll Ladder unfreezes 20K (tier 5, Bet 10K)!
        File dir13b = new File(tmpDir, "s13b"); dir13b.mkdirs();
        StealthConfig.setBaseDirForTest(dir13b.getAbsolutePath());
        SmartAutoQueueBrain.resetForTest();
        SmartAutoQueueBrain.setSeedForTest(2401L);
        // Reproduce exact stale tier 5 (20K) state from phone log (denEma=0.459, winMy=63.6%, winOpp=23%, quar expired)
        File bf13b = new File(dir13b, "aq_brain_s1.properties");
        String phoneBrain =
                "g8.altMyA=8.75\ng8.altMyB=6.994\ng8.altOppA=9.185\ng8.altOppB=6.058\n"
              + "g8.fAltMyA=3.4\ng8.fAltMyB=0.7\ng8.fAltOppA=3.6\ng8.fAltOppB=0.6\n"
              + "g8.lastBrk=-1\ng8.matches=79\ng8.lastTier=3\ng8.prevTier=2\n"
              + "g8.winMyA=4.406,7.573,7.573,8.002,4.06,3.375,2.9\n"
              + "g8.winMyB=2.491,0.565,0.565,1.623,3.483,1.931,1.1\n"
              + "g8.winOppA=2.957,4.41,4.095,7.255,1.274,1.219,1.325\n"
              + "g8.winOppB=4.801,3.348,3.251,2.12,3.706,4.087,3.355\n"
              + "g8.denEma=0.609,0.147,0.097,0.017,0.338,0.459,0.335\n"
              + "g8.plays=12,15,14,25,8,4,1\ng8.quar=78,0,46,0,0,60,0\n";
        java.io.FileOutputStream out13b = new java.io.FileOutputStream(bf13b, false);
        out13b.write(phoneBrain.getBytes("UTF-8"));
        out13b.close();
        SmartAutoQueueBrain.reload(true);
        check(!SmartAutoQueueBrain.hasBreakPredictionEvidence(0),
                "Legacy brain without a recorded evidence chain stays UNKNOWN");
        int[] observedMicroHistory = {GameMemoryProbe.BREAK_OURS, GameMemoryProbe.BREAK_OPPONENT,
                GameMemoryProbe.BREAK_OURS, GameMemoryProbe.BREAK_OPPONENT};
        for (int observedSide : observedMicroHistory) {
            SmartAutoQueueBrain.recordMatchV21(0, 12, true, observedSide, false, false, false, false, false,
                    7, 79, 79, 40_000L, 48_000L, SmartAutoQueueBrain.MODE_PROBE);
        }
        check(SmartAutoQueueBrain.hasBreakPredictionEvidence(0),
                "Micro-bankroll fixture has four explicit validated break transitions");
        int mask45k = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 5) | (1 << 6); // 100..100K regular
        int picked20k = 0;
        for (int s = 0; s < 12; s++) {
            SmartAutoQueueBrain.Decision d20k = SmartAutoQueueBrain.decideV21(
                    0, mask45k, 45_680L, 100, false, false, true, true, 0,
                    45_680L, 0, 0, 7, 10, 10, 40_000L, false, false);
            if (d20k.tier == 5) picked20k++;
            System.out.println("MICRO_DIAG mode=" + d20k.mode + " tier=" + d20k.tierLabel
                    + " p=" + d20k.pMyBreak + " risk=" + d20k.effectiveRiskPct);
        }
        check(picked20k >= 1,
                "45.68K Guest preserves the learned Micro-Bankroll ladder: affordable positive-EV stepping into 20K is possible (picked20k=" + picked20k + "/12)");
        // Verify idle-tier decay lowers tier 5 denialEma over 10 matches played on tier 3
        for (int m = 0; m < 10; m++) {
            SmartAutoQueueBrain.recordMatchV21(0, 3, true, GameMemoryProbe.BREAK_OURS, false, false, false, false, false,
                    7, 80 + m, 80 + m, 40_000L, 48_000L, SmartAutoQueueBrain.MODE_PROBE);
        }
        String decayedText = new String(java.nio.file.Files.readAllBytes(bf13b.toPath()), "UTF-8");
        double den5After = 1.0;
        for (String line : decayedText.split("\n")) {
            if (line.startsWith("g8.denEma=")) {
                den5After = Double.parseDouble(line.substring(10).split(",")[5]);
            }
        }
        check(den5After < 0.35, "Idle-tier time decay relaxes stale 20K denEma (0.459 -> " + den5After + ")");

        // 13c. Cheap SHIELD burn denials on tier 0 (100) do NOT self-quarantine tier 0 or inflate ShadowPool / hourCheats!
        File dir13c = new File(tmpDir, "s13c"); dir13c.mkdirs();
        StealthConfig.setBaseDirForTest(dir13c.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.resetBrain();
        StealthConfig.shadowPoolGuard = true;
        StealthConfig.save();
        for (int b = 0; b < 4; b++) {
            AqTuner.recordFullOutcomeAt(0, 0, false, GameMemoryProbe.BREAK_OPPONENT, true, true,
                    SmartAutoQueueBrain.MODE_SHIELD, t + 1_500_000L + b * 20_000L);
        }
        check(SmartAutoQueueBrain.getQuarantinedCount(0) == 0,
                "Cheap SHIELD burn denials on 100 never self-quarantine tier 0 (quarCount=" + SmartAutoQueueBrain.getQuarantinedCount(0) + ")");
        check(SmartAutoQueueBrain.computeShadowPoolScore(0) == 0 && "".equals(StealthConfig.pauseReason),
                "Cheap SHIELD burn denials never falsely inflate ShadowPool score (pool=" + SmartAutoQueueBrain.computeShadowPoolScore(0) + ")");

        // 13d. Anti-Phantom Match Guard + Startup 32M->45K Baseline Auto-Resync + Pre-Lobby provisionalBreak Pin Invalidation!
        File dir13d = new File(tmpDir, "s13d"); dir13d.mkdirs();
        StealthConfig.setBaseDirForTest(dir13d.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.resetBrain();
        StealthConfig.dayStartCoins = 32_291_189L;
        StealthConfig.sessionPeakCoins = 32_291_189L;
        StealthConfig.lastCoins = 32_291_189L;
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.tiltWalkAwayEnabled = true;
        StealthConfig.save();
        long dt = t + 1_800_000L;
        tick[6] = 45_680.0; // Startup on Guest 45.68K with stale 32.29M peak on disk
        AqTuner.jitterAt(tick, dt);
        check(StealthConfig.dayStartCoins == 45_680L && StealthConfig.sessionPeakCoins == 45_680L,
                "Startup auto-rebaselines stale 32M peak down to Guest 45.68K (peak=" + StealthConfig.sessionPeakCoins + ")");
        // Spend -150 coins in lobby (cue recharge — NOT any valid table fee!) then wait 30s and enter real 5K match (-2500)
        tick[6] = 45_530.0; // -150 cue recharge
        AqTuner.jitterAt(tick, dt + 2_000L);
        tick[6] = 43_030.0; // -2500 real 5K match entry 30s later
        AqTuner.jitterAt(tick, dt + 32_000L);
        check(StealthConfig.totalLosses == 0 && StealthConfig.curLossStreak == 0,
                "Non-table -150 lobby spend (cue recharge) NEVER records phantom tier-4 loss (L=" + StealthConfig.totalLosses + ")");

        // Pre-lobby pin invalidation: inside SHIELD (tier 1), when probe latches opponent break (-1), tuneAt shifts off tier 1 immediately!
        AqTuner.resetCooldownAndSession();
        StealthConfig.sessionWarmupEnabled = false;
        StealthConfig.sessionMatches = 2;
        StealthConfig.smartRiskPct = 0;
        StealthConfig.save();
        final boolean[] inGame13d = new boolean[] { true };
        GameMemoryProbe.setTestBackendForTest(new GameMemoryProbe.TestBackend() {
            public GameMemoryProbe.MatchSnapshot sample(long nowMs) {
                GameMemoryProbe.MatchSnapshot s = new GameMemoryProbe.MatchSnapshot();
                s.probeAvailable = true;
                s.inActiveGame = inGame13d[0];
                s.myTurns = 0;
                s.oppTurns = 1;
                s.serverPot = 200;
                s.cueEnabled = false;
                s.lastPlayerSide = GameMemoryProbe.BREAK_OPPONENT;
                return s;
            }
        });
        SmartAutoQueueBrain.resetBrain();
        int[] breakLearn13d = {GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS,
                GameMemoryProbe.BREAK_OPPONENT, GameMemoryProbe.BREAK_OURS, GameMemoryProbe.BREAK_OURS};
        for (int side : breakLearn13d) {
            SmartAutoQueueBrain.recordMatchV21(0, 3, true, side, false, false, true, false, false,
                    7, 2, 2, 45_000L, 45_000L, SmartAutoQueueBrain.MODE_STRIKE);
        }
        check(SmartAutoQueueBrain.getBreakEvidenceCount(0) >= 4,
                "pre-lobby fixture has sufficient adjacent break observations");
        String raw13d = "{\"tables8BallMask\":" + mask45k
                + ",\"gameType\":0,\"tableSelection\":1,\"maximumTable8Ball\":0,\"lowerSteps8BallMin\":0,\"lowerSteps8BallMax\":0"
                + ",\"tables9BallMask\":511,\"coinPercentage\":100,\"enabled\":true}";
        String preShieldJson = AqTuner.tuneAt(raw13d, dt + 40_000L);
        check(preShieldJson.contains("\"tables8BallMask\":1") || preShieldJson.contains("\"tables8BallMask\":2")
                || preShieldJson.contains("\"tables8BallMask\":4") || preShieldJson.contains("\"tables8BallMask\":8"),
                "Pre-break pin enters cheap SHIELD table (" + preShieldJson + ")");
        // Enter tier 1 (-100) and poll GameMemoryProbe -> latches BREAK_OPPONENT -> invalidates SHIELD pin!
        tick[6] = 42_930.0;
        AqTuner.jitterAt(tick, dt + 41_000L);
        AqTuner.jitterAt(tick, dt + 42_000L);
        String postLatchJson = AqTuner.tuneAt(raw13d, dt + 42_100L);
        check(!postLatchJson.contains("\"tables8BallMask\":1") && !postLatchJson.contains("\"tables8BallMask\":2"),
                "Latching opponent break in SHIELD proactively shifts next mask off 100/200 before lobby (" + postLatchJson + ")");
        GameMemoryProbe.setTestBackendForTest(null);

        // 13e. Valid >90% high-stake table entry (50,830 -> 830 on 100K/Bet 50K) must NEVER clobber dayStartCoins or sessionPeakCoins!
        File dir13e = new File(tmpDir, "s13e"); dir13e.mkdirs();
        StealthConfig.setBaseDirForTest(dir13e.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.resetBrain();
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.stopLossPct = 0;
        StealthConfig.tiltWalkAwayEnabled = false;
        StealthConfig.save();
        long et = t + 2_100_000L;
        tick[6] = 50_830.0;
        AqTuner.jitterAt(tick, et);
        tick[6] = 830.0; // -50,000 exact tier 6 (100K prize) entry fee (98.4% of bankroll!)
        AqTuner.jitterAt(tick, et + 2_000L);
        check(StealthConfig.dayStartCoins == 50_830L && StealthConfig.sessionPeakCoins == 50_830L,
                "Valid 98.4% table entry (50,830 -> 830) preserves dayStartCoins & sessionPeakCoins (dayStart=" + StealthConfig.dayStartCoins + ", peak=" + StealthConfig.sessionPeakCoins + ")");

        // === 14. Flat Anti-All-In Ceilings (-50 / -65 / -75) + WR Gov Anti-Loop + Full-Audit Bug Fixes ===
        File dir14 = new File(tmpDir, "s14"); dir14.mkdirs();
        StealthConfig.setBaseDirForTest(dir14.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.resetBrain();
        int[] flatVals = new int[] { -50, -65, -75 };
        for (int fv : flatVals) {
            StealthConfig.smartRiskPct = fv;
            StealthConfig.save();
            StealthConfig.reload(true);
            check(StealthConfig.smartRiskPct == fv, "Flat Risk Cap (" + fv + ") persists across reload cleanly");
        }
        int maskUpTo200k = (1 << 3) | (1 << 5) | (1 << 6) | (1 << 8); // 5K, 20K (10K), 100K (50K), 200K (100K)
        // At 100,730 coins (exact rungkad scenario!), ALL 3 flat ceilings MUST block 200K (Bet 100K = 99.3% all-in!) while keeping exact flat % even during Warmup/PROBE
        SmartAutoQueueBrain.Decision dF50 = SmartAutoQueueBrain.decideV21(
                0, maskUpTo200k, 100_730L, 100, false, false, true, true, -50,
                100_730L, 0, 2, 10, 0, 0, 100_730L, false, true);
        SmartAutoQueueBrain.Decision dF65 = SmartAutoQueueBrain.decideV21(
                0, maskUpTo200k, 100_730L, 100, false, false, true, true, -65,
                100_730L, 0, 2, 10, 0, 0, 100_730L, false, true);
        SmartAutoQueueBrain.Decision dF75 = SmartAutoQueueBrain.decideV21(
                0, maskUpTo200k, 100_730L, 100, false, false, true, true, -75,
                100_730L, 0, 2, 10, 0, 0, 100_730L, false, true);
        check(dF50.effectiveRiskPct == 50.0 && dF50.tier != 8,
                "Flat 50% at 100.7K blocks 200K all-in and stays flat 50% in Warmup/lossStreak (risk=" + dF50.effectiveRiskPct + ", tier=" + dF50.tierLabel + ")");
        check(dF65.effectiveRiskPct == 65.0 && dF65.tier != 8,
                "Flat 65% at 100.7K blocks 200K all-in and stays flat 65% (risk=" + dF65.effectiveRiskPct + ", tier=" + dF65.tierLabel + ")");
        check(dF75.effectiveRiskPct == 75.0 && dF75.tier != 8,
                "Flat 75% at 100.7K blocks 200K all-in and stays flat 75% (risk=" + dF75.effectiveRiskPct + ", tier=" + dF75.tierLabel + ")");
        // At 135,000 coins: Flat 75% (101.25K cap) unlocks 200K (Bet 100K), while Flat 65% (87.75K) still blocks 200K
        SmartAutoQueueBrain.Decision dF75Unlock = SmartAutoQueueBrain.decideV21(
                0, (1 << 8), 135_000L, 100, false, false, true, true, -75,
                135_000L, 0, 0, 10, 1, 1, 135_000L, false, false);
        SmartAutoQueueBrain.Decision dF65StillCap = SmartAutoQueueBrain.decideV21(
                0, maskUpTo200k, 135_000L, 100, false, false, true, true, -65,
                135_000L, 0, 0, 10, 1, 1, 135_000L, false, false);
        check(dF75Unlock.tier == 8 && dF65StillCap.tier != 8,
                "At 135K: Flat 75% unlocks 200K (Bet 100K) while Flat 65% stays <= 100K (Bet 50K)");
        // Flat modes still respect native userCoinPct if userCoinPct < flatPct
        SmartAutoQueueBrain.Decision dF75User40 = SmartAutoQueueBrain.decideV21(
                0, maskUpTo200k, 135_000L, 40, false, false, true, true, -75,
                135_000L, 0, 0, 10, 1, 1, 135_000L, false, false);
        check(dF75User40.effectiveRiskPct == 40.0, "Flat 75% obeys lower native Coin Limit 40% (got " + dF75User40.effectiveRiskPct + ")");

        // 14a. Standard 8-Ball mask includes tier9 (500K prize / 250K fee); flat caps deterministically
        // pick the highest-utility affordable tier at the exact phone fixture bankroll (776,245 coins).
        check(SmartAutoQueueBrain.REGULAR_MASK_8BALL == 0x000EF76F
                && Integer.bitCount(SmartAutoQueueBrain.REGULAR_MASK_8BALL) == 16
                && (SmartAutoQueueBrain.REGULAR_MASK_8BALL & (1 << 9)) != 0,
                "REGULAR_MASK_8BALL restores 16 standard tiers including tier9 500K/250K (mask=0x"
                        + Integer.toHexString(SmartAutoQueueBrain.REGULAR_MASK_8BALL) + ")");
        int[] flatSeeds = new int[] { 1, 2, 3, 23 };
        boolean flat65TopOk = true, flat50TopOk = true, flat75TopOk = true;
        int flat65Seen = -1, flat50Seen = -1, flat75Seen = -1;
        for (int fs : flatSeeds) {
            SmartAutoQueueBrain.resetForTest();
            SmartAutoQueueBrain.setSeedForTest(fs);
            SmartAutoQueueBrain.Decision f65 = SmartAutoQueueBrain.decideV21(
                    0, SmartAutoQueueBrain.REGULAR_MASK_8BALL, 776_245L, 100, false, false, true, true, -65,
                    876_295L, 0, 0, 7, 5, 54, 170_245L, true, false);
            flat65Seen = f65.tier;
            if (f65.tier != 10) flat65TopOk = false;
            SmartAutoQueueBrain.resetForTest();
            SmartAutoQueueBrain.setSeedForTest(fs);
            SmartAutoQueueBrain.Decision f50 = SmartAutoQueueBrain.decideV21(
                    0, SmartAutoQueueBrain.REGULAR_MASK_8BALL, 776_245L, 100, false, false, true, true, -50,
                    876_295L, 0, 0, 7, 5, 54, 170_245L, true, false);
            flat50Seen = f50.tier;
            if (f50.tier != 9) flat50TopOk = false;
            SmartAutoQueueBrain.resetForTest();
            SmartAutoQueueBrain.setSeedForTest(fs);
            SmartAutoQueueBrain.Decision f75 = SmartAutoQueueBrain.decideV21(
                    0, SmartAutoQueueBrain.REGULAR_MASK_8BALL, 776_245L, 100, false, false, true, true, -75,
                    876_295L, 0, 0, 7, 5, 54, 170_245L, true, false);
            flat75Seen = f75.tier;
            if (f75.tier != 10) flat75TopOk = false;
        }
        check(flat65TopOk, "Flat 65% at fixture 776,245 coins deterministically picks tier10 1M/500K across seeds (last tier=" + flat65Seen + ")");
        check(flat50TopOk, "Flat 50% at fixture 776,245 coins deterministically picks tier9 500K/250K across seeds (last tier=" + flat50Seen + ")");
        check(flat75TopOk, "Flat 75% at fixture 776,245 coins deterministically picks tier10 1M/500K across seeds (last tier=" + flat75Seen + ")");
        SmartAutoQueueBrain.resetForTest();
        SmartAutoQueueBrain.Decision f65Fixture = SmartAutoQueueBrain.decideV21(
                0, SmartAutoQueueBrain.REGULAR_MASK_8BALL, 776_245L, 100, false, false, true, true, -65,
                876_295L, 0, 0, 7, 5, 54, 170_245L, true, false);
        check(f65Fixture.tier == 10 && f65Fixture.effectiveRiskPct == 65.0
                && "1M".equals(f65Fixture.tierLabel) && f65Fixture.mode == SmartAutoQueueBrain.MODE_PROBE,
                "Flat 65% fixture decision is PROBE -> 1M with flat risk 65% (tier=" + f65Fixture.tierLabel
                        + ", risk=" + f65Fixture.effectiveRiskPct + ", mode=" + f65Fixture.mode + ")");

        File dir14f = new File(tmpDir, "s14f"); dir14f.mkdirs();
        StealthConfig.setBaseDirForTest(dir14f.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.resetBrain();
        StealthConfig.smartAutoQueueEnabled = true;
        StealthConfig.smartBreakSteering = true;
        StealthConfig.smartBurnCheap = true;
        StealthConfig.smartRiskPct = -65;
        StealthConfig.winRateGovernor = true;
        StealthConfig.sessionWarmupEnabled = false;
        StealthConfig.accountAgingEnabled = true;
        StealthConfig.accountActiveDays = 2;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.antiStreakMax = 0;
        StealthConfig.tiltWalkAwayEnabled = false;
        StealthConfig.stopLossPct = 0;
        StealthConfig.dailyProfitCapCoins = 0;
        StealthConfig.cooldownUntilMs = 0;
        StealthConfig.pauseReason = "";
        StealthConfig.sessionMatches = 5;
        StealthConfig.dailyMatches = 54;
        StealthConfig.dayStartCoins = 170_245L;
        StealthConfig.sessionPeakCoins = 876_295L;
        StealthConfig.lastCoins = 776_245L;
        StealthConfig.dayKey = 0;
        StealthConfig.save();
        long flatNow = System.currentTimeMillis();
        String flatRaw = "{\"tables8BallMask\":8388607,\"gameType\":0,\"tableSelection\":1,\"maximumTable8Ball\":0,"
                + "\"lowerSteps8BallMin\":0,\"lowerSteps8BallMax\":0,\"tables9BallMask\":511,"
                + "\"coinPercentage\":100,\"enabled\":true}";
        String flatOut = AqTuner.tuneAt(flatRaw, flatNow);
        check(flatOut.contains("\"tables8BallMask\":" + (1 << 10)) && flatOut.contains("\"enabled\":true")
                && flatOut.contains("\"tableSelection\":1") && flatOut.contains("\"maximumTable8Ball\":0"),
                "AqTuner Flat 65% emits exact single-bit tier10 mask 1024 with native invariants (" + flatOut + ")");

        // 14b. WR Gov Anti-Loop (reproduces 11:03 phone log: wr20=85%, heat=78, pMyBreak=0.333, after 1 SHIELD match MUST escape!)
        SmartAutoQueueBrain.resetForTest();
        for (int i = 0; i < 12; i++) {
            // Non-alternating opponent breaks + wins -> wr20=100%, pAfterOpp low (<0.40)
            SmartAutoQueueBrain.recordMatchV21(0, 3, true, GameMemoryProbe.BREAK_OPPONENT,
                    false, false, false, false, false, 11, i, i, 730L, 40_730L, SmartAutoQueueBrain.MODE_PROBE);
        }
        // Match 13: WR Gov fires 1 SHIELD cool match -> completed as MODE_SHIELD with BREAK_OPPONENT
        SmartAutoQueueBrain.Decision dWr1 = SmartAutoQueueBrain.decideV21(
                0, maskUpTo200k, 40_730L, 100, false, false, true, true, -50,
                40_730L, 5, 0, 11, 12, 12, 730L, true, false);
        check(dWr1.mode == SmartAutoQueueBrain.MODE_SHIELD, "WR Gov cools 1 match in SHIELD when WR=100% & pMyBreak<62%");
        SmartAutoQueueBrain.recordMatchV21(0, 0, true, GameMemoryProbe.BREAK_OPPONENT,
                false, false, false, false, false, 11, 13, 13, 730L, 40_780L, SmartAutoQueueBrain.MODE_SHIELD);
        // Immediately after 1 completed SHIELD match, WR Gov MUST NOT trap back-to-back into SHIELD!
        SmartAutoQueueBrain.Decision dWr2 = SmartAutoQueueBrain.decideV21(
                0, maskUpTo200k, 40_780L, 100, false, false, true, true, -50,
                40_780L, 6, 0, 11, 14, 14, 730L, true, false);
        check(dWr2.mode != SmartAutoQueueBrain.MODE_SHIELD,
                "WR Gov escapes SHIELD after 1 cool match instead of infinite 100/200 loop (got mode=" + dWr2.mode + ", tier=" + dWr2.tierLabel + ")");

        // 14c. AutoPlayHumanizer releases held pause immediately when remainingTurnSec drops <= 11.5s
        FullNativeGate gate14 = new FullNativeGate();
        AutoPlayHumanizer.setTestGateForTest(gate14);
        long ht = t + 2_500_000L;
        AutoPlayHumanizer.onMatchTickV23(ht, true, true, true, 1, 2, 1, 25.0, 50, false, 5.0);
        check(!gate14.ap && AutoPlayHumanizer.isHoldingPause(), "Starts think pause normally at 25s");
        AutoPlayHumanizer.onMatchTickV23(ht + 100L, true, true, true, 1, 2, 1, 11.2, 50, false, 5.0);
        check(gate14.ap && !AutoPlayHumanizer.isHoldingPause(), "Releases held think pause immediately once clock <= 11.5s safety floor");
        AutoPlayHumanizer.onMatchEnded();

        // 14d. GameMemoryProbe guards first 600ms of fresh turn against stale <10s previous-turn clock
        GameMemoryProbe.setTestBackendForTest(new GameMemoryProbe.TestBackend() {
            public GameMemoryProbe.MatchSnapshot sample(long nowMs) {
                GameMemoryProbe.MatchSnapshot s = new GameMemoryProbe.MatchSnapshot();
                s.probeAvailable = true;
                s.inActiveGame = true;
                s.myTurns = 2;
                s.oppTurns = 1;
                s.shotId = 5;
                s.cueEnabled = true;
                s.lastPlayerSide = GameMemoryProbe.BREAK_OURS;
                s.turnDurationSec = 30.0;
                s.playerRemainingSec = 2.5; // stale low reading from previous turn!
                return s;
            }
        });
        GameMemoryProbe.pollIfDue(ht + 10_000L, true);
        double guardedRem = GameMemoryProbe.getRemainingTurnSec(ht + 10_100L);
        check(guardedRem >= 25.0, "Fresh-turn <600ms clock guard ignores stale 2.5s reading (got " + guardedRem + "s)");
        GameMemoryProbe.setTestBackendForTest(null);

        // 14e. Non-blocking error telemetry (StealthConfig.recordError persistence, truncation, and reset)
        File dir14e = new File(tmpDir, "s14e"); dir14e.mkdirs();
        StealthConfig.setBaseDirForTest(dir14e.getAbsolutePath());
        StealthConfig.recordError("cfg.test", new RuntimeException("simulated\nmultiline error payload that is intentionally longer than eighty characters to verify clean truncation"));
        check(StealthConfig.errorCount == 1 && StealthConfig.lastError.startsWith("cfg.test: RuntimeException:")
                && StealthConfig.lastError.length() <= 80 && !StealthConfig.lastError.contains("\n"),
                "recordError captures sanitized <=80-char diagnostic (" + StealthConfig.lastError + ")");
        StealthConfig.save();
        StealthConfig.errorCount = 0;
        StealthConfig.lastError = "";
        StealthConfig.reload(true);
        check(StealthConfig.errorCount == 1 && StealthConfig.lastError.startsWith("cfg.test:"),
                "errCount & lastErr persist across reload for live_monitor.py visibility");
        StealthConfig.resetSessionAndCooldown();
        check(StealthConfig.errorCount == 0 && "".equals(StealthConfig.lastError),
                "resetSessionAndCooldown clears errCount & lastErr cleanly");

        // 15. v24 Fortress Anti-Ban Shield (Anybrain mute, P00 per-slot identity, Account Aging)
        P00FortressShield.resetForTest();
        String aid1 = P00FortressShield.deriveSlotAndroidId("deadbeef01", "SM-A546E");
        String aid1b = P00FortressShield.deriveSlotAndroidId("deadbeef01", "SM-A546E");
        String aid2 = P00FortressShield.deriveSlotAndroidId("cafebabe02", "CPH2477");
        check(aid1.length() == 16 && aid1.matches("[0-9a-f]{16}") && aid1.equals(aid1b),
                "deriveSlotAndroidId returns deterministic 16-char lowercase hex (" + aid1 + ")");
        check(!aid1.equals(aid2), "deriveSlotAndroidId isolates different Account Vault slots");

        String fp = P00FortressShield.buildCoherentFingerprint("OPPO", "OP565BL1", "CPH2477");
        check(fp.startsWith("OPPO/OP565BL1/OP565BL1:") && fp.contains("CPH2477") && fp.endsWith(":user/release-keys"),
                "buildCoherentFingerprint produces coherent Build.FINGERPRINT (" + fp + ")");

        MockAnybrain.shouldRegisterTouches = true;
        boolean muted1 = P00FortressShield.enforceAnybrainShield(t + 3_000_000L, MockAnybrain.class);
        check(muted1 && !MockAnybrain.shouldRegisterTouches && "MUTED".equals(P00FortressShield.getAnybrainStatus())
                && P00FortressShield.getAnybrainSuppressCount() == 1,
                "enforceAnybrainShield mutes Anybrain.shouldRegisterTouches cleanly without native binary edits");
        MockAnybrain.shouldRegisterTouches = true; // simulate match start re-enabling touch capture
        boolean muted2 = P00FortressShield.enforceAnybrainShield(t + 3_001_000L, MockAnybrain.class);
        check(muted2 && !MockAnybrain.shouldRegisterTouches && P00FortressShield.getAnybrainSuppressCount() == 2,
                "enforceAnybrainShield re-mutes Anybrain if match start flips shouldRegisterTouches back to true");

        // Pre-init Anybrain kill-switch: prevents libanybrainSDK.so (and ASensorManager Accel/Gyro) from ever loading
        P00FortressShield.resetForTest();
        MockAnybrainPreInit.reset();
        boolean blocked = P00FortressShield.enforceAnybrainShield(t + 3_002_000L, MockAnybrainPreInit.class);
        check(blocked && MockAnybrainPreInit.initialized && !MockAnybrainPreInit.loadedLibrary
                && !MockAnybrainPreInit.shouldRegisterTouches
                && MockAnybrainPreInit.loadLibraryCountDown.getCount() == 0L
                && "BLOCKED".equals(P00FortressShield.getAnybrainStatus()),
                "Pre-init Anybrain kill-switch blocks libanybrainSDK.so load + releases CountDownLatch without hang");

        // Android 10-16 IContentProvider proxy matcher (GET_secure + android_id)
        String m11 = P00FortressShield.matchSettingsSecureAndroidIdCall(
                "call", new Object[] { "com.miniclip.eightballpool", "GET_secure", "android_id", null }, aid1);
        String m16 = P00FortressShield.matchSettingsSecureAndroidIdCall(
                "call", new Object[] { new Object(), "settings", "GET_secure", "android_id", null }, aid1);
        String mOther = P00FortressShield.matchSettingsSecureAndroidIdCall(
                "call", new Object[] { new Object(), "settings", "GET_secure", "default_input_method", null }, aid1);
        String mQuery = P00FortressShield.matchSettingsSecureAndroidIdCall(
                "query", new Object[] { "GET_secure", "android_id" }, aid1);
        check(aid1.equals(m11) && aid1.equals(m16) && mOther == null && mQuery == null,
                "IContentProvider call matcher spoofs GET_secure/android_id on Android 11-16 and ignores other keys/methods");
        P00FortressShield.resetForTest();

        File dir15 = new File(tmpDir, "s15"); dir15.mkdirs();
        StealthConfig.setBaseDirForTest(dir15.getAbsolutePath());
        StealthConfig.dailyMatchCap = 30;
        StealthConfig.accountAgingEnabled = true;
        StealthConfig.accountActiveDays = 1;
        check(StealthConfig.effectiveDailyCap() == 15, "Account Aging Day 1 caps daily matches at 15 (got " + StealthConfig.effectiveDailyCap() + ")");
        StealthConfig.accountActiveDays = 2;
        check(StealthConfig.effectiveDailyCap() == 24, "Account Aging Day 2 caps daily matches at 24 (got " + StealthConfig.effectiveDailyCap() + ")");
        StealthConfig.accountActiveDays = 3;
        check(StealthConfig.effectiveDailyCap() == 30, "Account Aging Day 3+ unlocks full dailyMatchCap=30 (got " + StealthConfig.effectiveDailyCap() + ")");
        StealthConfig.accountAgingEnabled = false;
        StealthConfig.accountActiveDays = 1;
        check(StealthConfig.effectiveDailyCap() == 30, "Disabling Account Aging restores full dailyMatchCap=30");
        StealthConfig.accountAgingEnabled = true;
        StealthConfig.dailyMatchCap = 0;
        check(StealthConfig.effectiveDailyCap() == 0, "dailyMatchCap=0 (OFF) stays 0 even when Account Aging is ON");

        // Persistence of v24 Fortress keys across save/reload
        StealthConfig.anybrainShieldEnabled = false;
        StealthConfig.p00IdentitySpoofEnabled = false;
        StealthConfig.accountAgingEnabled = false;
        StealthConfig.accountActiveDays = 4;
        StealthConfig.save();
        StealthConfig.anybrainShieldEnabled = true;
        StealthConfig.p00IdentitySpoofEnabled = true;
        StealthConfig.accountAgingEnabled = true;
        StealthConfig.accountActiveDays = 1;
        StealthConfig.reload(true);
        check(!StealthConfig.anybrainShieldEnabled && !StealthConfig.p00IdentitySpoofEnabled
                && !StealthConfig.accountAgingEnabled && StealthConfig.accountActiveDays == 4,
                "v24 Fortress keys persist cleanly across save/reload");

        StealthConfig.recordFortressStatus("BLOCKED", "A1+AID");
        StealthConfig.fortressAnybrainStatus = "";
        StealthConfig.fortressIdentityStatus = "";
        StealthConfig.reload(true);
        check("BLOCKED".equals(StealthConfig.fortressAnybrainStatus)
                && "A1+AID".equals(StealthConfig.fortressIdentityStatus),
                "Cross-process fortressAb/fortressId telemetry persists cleanly for UI & live_monitor.py");

        // 15b. v24 Fortress Deep Ban-Vector Patches (Miniclip Charon GAID spoof, Release-matched Fingerprint, Safe-Play Lock)
        String gaid1 = P00FortressShield.deriveSlotGaid("deadbeef01", "SM-A546E");
        String gaid1b = P00FortressShield.deriveSlotGaid("deadbeef01", "SM-A546E");
        String gaid2 = P00FortressShield.deriveSlotGaid("cafebabe02", "CPH2477");
        check(gaid1.matches("[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
                && gaid1.equals(gaid1b) && !gaid1.equals(gaid2),
                "deriveSlotGaid produces deterministic RFC-4122 UUIDv4 isolated per Vault slot (" + gaid1 + ")");

        P00FortressShield.resetForTest();
        MockCharonSystemUtils.initialized = false;
        MockCharonSystemUtils.uniqueID = "";
        boolean gaidOk = P00FortressShield.enforceCharonGaidSpoof(t + 3_010_000L, gaid1, MockCharonSystemUtils.class);
        check(gaidOk && MockCharonSystemUtils.initialized && gaid1.equals(MockCharonSystemUtils.uniqueID)
                && P00FortressShield.isGaidVerified(),
                "enforceCharonGaidSpoof pre-sets SystemUtils.initialized=true & uniqueID=slotGaid");
        MockCharonSystemUtils.uniqueID = "real-banned-phone-gaid-0000";
        boolean gaidReOk = P00FortressShield.enforceCharonGaidSpoof(t + 3_011_000L, gaid1, MockCharonSystemUtils.class);
        check(gaidReOk && gaid1.equals(MockCharonSystemUtils.uniqueID),
                "enforceCharonGaidSpoof overwrites late-arriving real GAID cleanly");
        P00FortressShield.resetForTest();

        String fp16 = P00FortressShield.buildCoherentFingerprintForRelease("samsung", "a54x", "SM-A546E", "16");
        check(fp16.contains(":16/BP2A.250605.031/") && fp16.endsWith(":user/release-keys"),
                "buildCoherentFingerprintForRelease aligns Build.FINGERPRINT with Android 16 Build.VERSION.RELEASE (" + fp16 + ")");

        SafePlayTestGate safeGate = new SafePlayTestGate();
        safeGate.ap = true;
        safeGate.fastMode = true;       // dangerous accidental Fast Mode ON
        safeGate.realGesture = false;   // dangerous accidental Real Gesture OFF
        AutoPlayHumanizer.setTestGateForTest(safeGate);
        AutoPlayHumanizer.onMatchTickV23(t + 3_020_000L, true, true, true, 1, 2, 1, 24.0, 40, false, 4.0);
        check(!safeGate.fastMode && safeGate.realGesture,
                "Fortress Safe-Play Lock forces FastMode=false & RealGesture=true during Human AutoPlay");
        AutoPlayHumanizer.onMatchEnded();

        // 15c. v24 Fortress Arxan Overlay Detector + 3-Channel GAID (Charon + cocojava + MCGoliathWrapper)
        P00FortressShield.resetForTest();
        MockArxanOverlay.reset();
        MockArxanMotionHolder.reset();
        boolean ovOk = P00FortressShield.enforceArxanOverlayShield(
                t + 3_030_000L, MockArxanOverlay.class, MockArxanMotionHolder.class);
        check(ovOk && MockArxanOverlay.sent_overlay_event && MockArxanOverlay.registered
                && MockArxanMotionHolder.INSTANCE.motionEventsCallbackList.size() == 1
                && "SAFE".equals(P00FortressShield.getArxanOverlayStatus()),
                "Arxan Overlay Shield neutralizes mSAxU1 & strips overlay listener while keeping unrelated callbacks");

        MockCocojava.mAdvertisingID = "real-phone-gaid-leaked";
        boolean cocoOk = P00FortressShield.enforceCocojavaGaidSpoof(t + 3_031_000L, gaid1, MockCocojava.class);
        check(cocoOk && gaid1.equals(MockCocojava.mAdvertisingID),
                "enforceCocojavaGaidSpoof isolates core JNI cocojava.mAdvertisingID");

        MockGoliathWrapper.reset();
        boolean golOk = P00FortressShield.enforceGoliathSpoof(t + 3_032_000L, gaid1, 2, MockGoliathWrapper.class);
        check(golOk && gaid1.equals(MockGoliathWrapper.instance.advertisingID)
                && !MockGoliathWrapper.instance.isLimitAdTrackingEnabled
                && "mcgoliath_info_s2.goliath".equals(MockGoliathWrapper.goliathFile)
                && P00FortressShield.getVerifiedGaidChannelCount() == 2,
                "enforceGoliathSpoof isolates MCGoliathWrapper GAID + per-slot goliathFile cache");

        StealthConfig.recordFortressStatus("BLOCKED", "A2+AID+3GAID", "SAFE");
        StealthConfig.fortressOverlayStatus = "";
        StealthConfig.reload(true);
        check("SAFE".equals(StealthConfig.fortressOverlayStatus)
                && "A2+AID+3GAID".equals(StealthConfig.fortressIdentityStatus),
                "fortressOv telemetry persists cleanly across save/reload");

        // 15d. Post-Clear-Data Empty-Directory Vault Auto-Bootstrap (prevents NO_VAULT real-ID leak on cold boot!)
        P00FortressShield.resetForTest();
        File emptyClearDataDir = new File(tmpDir, "s15d_cleardata");
        emptyClearDataDir.mkdirs();
        StealthConfig.setBaseDirForTest(emptyClearDataDir.getAbsolutePath());
        File bootVault = new File(emptyClearDataDir, "humanizer_vault.properties");
        check(!bootVault.exists(), "Precondition: vault file absent right after Clear Data");
        P00FortressShield.applyP00IdentityIfNeeded(t + 3_040_000L);
        String bootIdStatus = P00FortressShield.getIdentityStatus();
        check(bootVault.exists() && bootIdStatus.startsWith("A1+")
                && !"NO_VAULT".equals(bootIdStatus) && !"WAIT".equals(bootIdStatus),
                "applyP00IdentityIfNeeded auto-bootstraps coherent Slot 1 vault after Clear Data (got " + bootIdStatus + ")");
        P00FortressShield.resetForTest();
        // 15e. Secondary P01 helper process with WAIT must NEVER overwrite main 8BP's BLOCKED/SAFE telemetry
        StealthConfig.recordFortressStatus("BLOCKED", "A1+AID+3GAID", "SAFE");
        check(!P00FortressShield.shouldPublishTelemetry(true, true),
                "Secondary process without 8BP classes (WAIT) does not clobber BLOCKED/SAFE on disk");
        check(P00FortressShield.enforceAnybrainShield(t + 3_050_000L, MockAnybrainPreInit.class)
                && P00FortressShield.shouldPublishTelemetry(true, true),
                "Main 8BP process with resolved Anybrain class DOES publish telemetry");
        P00FortressShield.resetForTest();

        // 15f. REAL restoration: spoofed ANDROID_ID cache and all three GAID channels must not retain fake identities
        P00FortressShield.resetForTest();
        File dir15f = new File(tmpDir, "s15f_real_restore"); dir15f.mkdirs();
        StealthConfig.setBaseDirForTest(dir15f.getAbsolutePath());
        Humanizer.setBaseDirForTest(dir15f.getAbsolutePath());
        MockSettingsSecureCache secureCache = new MockSettingsSecureCache();
        secureCache.mValues.put("android_id", "fake-slot-android-id");
        secureCache.mValues.put("default_input_method", "physical-input-method");
        MockGenerationTracker pluralTracker = new MockGenerationTracker();
        MockGenerationTracker unrelatedTracker = new MockGenerationTracker();
        secureCache.mGenerationTrackers.put("android_id", pluralTracker);
        secureCache.mGenerationTrackers.put("default_input_method", unrelatedTracker);
        check(P00FortressShield.clearSettingsSecureAndroidIdCacheForTest(secureCache),
                "REAL cache restoration removes spoofed android_id from Settings$NameValueCache.mValues");
        check(!secureCache.mValues.containsKey("android_id") && !secureCache.mGenerationTrackers.containsKey("android_id")
                && pluralTracker.destroyed && !unrelatedTracker.destroyed
                && secureCache.mGenerationTrackers.get("default_input_method") == unrelatedTracker
                && "physical-input-method".equals(secureCache.mValues.get("default_input_method")),
                "REAL cache restoration destroys only android_id's API 34+ generation tracker");
        check(!P00FortressShield.clearSettingsSecureAndroidIdCacheForTest(secureCache),
                "REAL cache restoration is idempotent after the fake value is already gone");

        MockLegacySettingsSecureCache legacyCache = new MockLegacySettingsSecureCache();
        legacyCache.mValues.put("android_id", "fake-legacy-android-id");
        MockGenerationTracker legacyTracker = legacyCache.mGenerationTracker;
        check(P00FortressShield.clearSettingsSecureAndroidIdCacheForTest(legacyCache)
                && legacyTracker.destroyed && legacyCache.mGenerationTracker == null
                && !legacyCache.mValues.containsKey("android_id"),
                "REAL cache restoration destroys and nulls the API 31-33 singular mGenerationTracker");
        check(!P00FortressShield.clearSettingsSecureAndroidIdCacheForTest(legacyCache),
                "Legacy singular generation tracker cleanup is idempotent");

        MockCharonSystemUtils.initialized = false;
        MockCharonSystemUtils.uniqueID = "physical-charon-gaid";
        MockCocojava.mAdvertisingID = "physical-cocojava-gaid";
        MockGoliathWrapper.reset();
        MockGoliathWrapper.instance.advertisingID = "physical-goliath-gaid";
        P00FortressShield.enforceCharonGaidSpoof(t + 3_060_000L, gaid1, MockCharonSystemUtils.class);
        P00FortressShield.enforceCocojavaGaidSpoof(t + 3_060_100L, gaid1, MockCocojava.class);
        P00FortressShield.enforceGoliathSpoof(t + 3_060_200L, gaid1, 2, MockGoliathWrapper.class);
        check(gaid1.equals(MockCharonSystemUtils.uniqueID) && gaid1.equals(MockCocojava.mAdvertisingID)
                && gaid1.equals(MockGoliathWrapper.instance.advertisingID), "Precondition: all three GAID channels are spoofed before REAL restoration");
        Humanizer.bindRealDevice(null);
        P00FortressShield.applyP00IdentityIfNeeded(t + 3_060_300L);
        check("physical-charon-gaid".equals(MockCharonSystemUtils.uniqueID) && !MockCharonSystemUtils.initialized
                && "physical-cocojava-gaid".equals(MockCocojava.mAdvertisingID),
                "Use Real ID restores the captured physical Charon/cocojava GAID values and initialization state");
        check("physical-goliath-gaid".equals(MockGoliathWrapper.instance.advertisingID)
                && MockGoliathWrapper.instance.isLimitAdTrackingEnabled
                && "mcgoliath_info.goliath".equals(MockGoliathWrapper.goliathFile),
                "Use Real ID restores the captured physical Goliath GAID, ad-limit flag, and cache filename");
        check("REAL".equals(P00FortressShield.getIdentityStatus()),
                "Use Real ID publishes REAL identity status after complete physical-identity restoration");
        P00FortressShield.resetForTest();

        // 15g. Late singleton / advertisingID: never turn missing original Goliath state into a real snapshot.
        P00FortressShield.resetForTest();
        File dir15g = new File(tmpDir, "s15g_late_goliath"); dir15g.mkdirs();
        StealthConfig.setBaseDirForTest(dir15g.getAbsolutePath());
        Humanizer.setBaseDirForTest(dir15g.getAbsolutePath());
        MockGoliathWrapper.reset();
        MockGoliathWrapper.instance = null;
        boolean lateNullInstance = !P00FortressShield.enforceGoliathSpoof(
                t + 3_070_000L, gaid1, 2, MockGoliathWrapper.class);
        check(lateNullInstance && "mcgoliath_info.goliath".equals(MockGoliathWrapper.goliathFile)
                && P00FortressShield.getVerifiedGaidChannelCount() == 0,
                "Late Goliath singleton=null fails closed without mutating its file or adding fake GAID");

        MockGoliathWrapper.instance = new MockGoliathWrapper();
        MockGoliathWrapper.instance.advertisingID = null;
        boolean lateNullId = !P00FortressShield.enforceGoliathSpoof(
                t + 3_070_050L, gaid1, 2, MockGoliathWrapper.class);
        check(lateNullId && "mcgoliath_info.goliath".equals(MockGoliathWrapper.goliathFile)
                && P00FortressShield.getVerifiedGaidChannelCount() == 0,
                "Late Goliath advertisingID=null is not accepted as a physical snapshot or spoofed");

        MockGoliathWrapper.instance.advertisingID = "late-physical-goliath-gaid";
        boolean lateOk = P00FortressShield.enforceGoliathSpoof(
                t + 3_070_100L, gaid1, 2, MockGoliathWrapper.class);
        check(lateOk && gaid1.equals(MockGoliathWrapper.instance.advertisingID)
                && "mcgoliath_info_s2.goliath".equals(MockGoliathWrapper.goliathFile),
                "Late physical Goliath ID is captured before the first spoofed ID can be applied");
        Humanizer.bindRealDevice(null);
        P00FortressShield.applyP00IdentityIfNeeded(t + 3_070_150L);
        check("late-physical-goliath-gaid".equals(MockGoliathWrapper.instance.advertisingID)
                && "mcgoliath_info.goliath".equals(MockGoliathWrapper.goliathFile)
                && MockGoliathWrapper.instance.isLimitAdTrackingEnabled,
                "Use Real ID restores late physical Goliath GAID, original filename and ad-limit, not null");
        P00FortressShield.resetForTest();

        System.out.println("V23 APEX MASTERMIND AUDIT: " + pass + " passed, " + fail + " failed");
        if (fail > 0) System.exit(1);
    }

    static class MockGenerationTracker {
        boolean destroyed = false;
        public void destroy() { destroyed = true; }
    }

    static class MockSettingsSecureCache {
        public final java.util.Map<Object, Object> mValues = new java.util.HashMap<Object, Object>();
        public final java.util.Map<Object, Object> mGenerationTrackers = new java.util.HashMap<Object, Object>();
    }

    static class MockLegacySettingsSecureCache {
        public final java.util.Map<Object, Object> mValues = new java.util.HashMap<Object, Object>();
        public MockGenerationTracker mGenerationTracker = new MockGenerationTracker();
    }

    static class MockArxanOverlay {
        public static boolean registered = false;
        public static boolean sent_overlay_event = false;
        public static void reset() {
            registered = false;
            sent_overlay_event = false;
        }
        static class Listener {}
    }

    static class MockArxanMotionHub {
        public final java.util.List<Object> motionEventsCallbackList = new java.util.ArrayList<Object>();
    }

    static class MockArxanMotionHolder {
        public static final MockArxanMotionHub INSTANCE = new MockArxanMotionHub();
        public static void reset() {
            INSTANCE.motionEventsCallbackList.clear();
            INSTANCE.motionEventsCallbackList.add(new MockArxanOverlay.Listener());
            INSTANCE.motionEventsCallbackList.add("unrelated_callback");
        }
    }

    static class MockCocojava {
        public static String mAdvertisingID = null;
    }

    static class MockGoliathWrapper {
        public static String goliathFile = "mcgoliath_info.goliath";
        public static MockGoliathWrapper instance = new MockGoliathWrapper();
        public String advertisingID = "real-phone-gaid-leaked";
        public boolean isLimitAdTrackingEnabled = true;
        public static void reset() {
            goliathFile = "mcgoliath_info.goliath";
            instance = new MockGoliathWrapper();
        }
    }

    static final class SafePlayTestGate implements AutoPlayHumanizer.SafePlayGate {
        boolean ap = true;
        int spinPct = 20;
        boolean fastMode = false;
        boolean realGesture = true;
        public boolean readAutoPlayEnabled() { return ap; }
        public void writeAutoPlayEnabled(boolean enabled) { ap = enabled; }
        public int readRandomSpinPct() { return spinPct; }
        public void writeRandomSpinPct(int pct) { spinPct = pct; }
        public boolean readFastMode() { return fastMode; }
        public void writeFastMode(boolean fast) { fastMode = fast; }
        public boolean readRealGesture() { return realGesture; }
        public void writeRealGesture(boolean enabled) { realGesture = enabled; }
    }

    static class MockCharonSystemUtils {
        public static boolean initialized = false;
        public static String uniqueID = "";
    }

    static class MockAnybrain {
        public static boolean initialized = true;
        public static boolean initializing = false;
        public static boolean loadedLibrary = true;
        public static boolean shouldRegisterTouches = true;
        public static void shouldRegisterTouches(boolean enabled) {
            shouldRegisterTouches = enabled;
        }
    }

    static class MockAnybrainPreInit {
        public static boolean initialized = false;
        public static boolean initializing = false;
        public static boolean loadedLibrary = false;
        public static boolean shouldRegisterTouches = true;
        public static java.util.concurrent.CountDownLatch loadLibraryCountDown = new java.util.concurrent.CountDownLatch(1);
        public static void reset() {
            initialized = false;
            initializing = false;
            loadedLibrary = false;
            shouldRegisterTouches = true;
            loadLibraryCountDown = new java.util.concurrent.CountDownLatch(1);
        }
        public static void shouldRegisterTouches(boolean enabled) {
            shouldRegisterTouches = enabled;
        }
    }
}
'''

with tempfile.TemporaryDirectory(prefix="v23_audit_") as td:
    td_path = Path(td)
    cls_dir = td_path / "cls"
    data_dir = td_path / "data"
    cls_dir.mkdir()
    data_dir.mkdir()
    harness_java = td_path / "V23ApexAudit.java"
    harness_java.write_text(HARNESS, encoding="utf-8")

    srcs = [
        HUMANIZER,
        DUMPER / "StealthConfig.java",
        DUMPER / "GameMemoryProbe.java",
        DUMPER / "AutoPlayHumanizer.java",
        DUMPER / "SmartAutoQueueBrain.java",
        DUMPER / "P00FortressShield.java",
        DUMPER / "AqTuner.java",
        harness_java,
    ]
    r1 = subprocess.run([
        str(JAVAC), "-source", "8", "-target", "8",
        "-cp", str(ANDROID_JAR),
        "-d", str(cls_dir), *[str(s) for s in srcs]
    ], capture_output=True, text=True)
    if r1.returncode != 0:
        print("JAVAC FAILED:\n", r1.stdout, r1.stderr)
        sys.exit(r1.returncode)

    r2 = subprocess.run([
        str(JAVA), "-cp", f"{cls_dir};{ANDROID_JAR}",
        "V23ApexAudit", str(data_dir)
    ], capture_output=True, text=True)
    print(r2.stdout)
    if r2.stderr:
        print(r2.stderr, file=sys.stderr)
    if r2.returncode != 0:
        sys.exit(r2.returncode)

    # Regression guard: real-identity restoration must evict the spoofed Settings.Secure cache and restore all GAID channels
    shield_src = (DUMPER / "P00FortressShield.java").read_text(encoding="utf-8")
    if shield_src.count("clearInjectedSettingsSecureAndroidId();") < 1:
        print("[FAIL] restoreRealBuildIfSaved() must clear the spoofed Settings.Secure cache")
        sys.exit(1)
    if shield_src.count("evictAndroidIdGenerationTrackers(") < 3:
        print("[FAIL] both Settings.Secure injection and REAL restore must evict generation trackers")
        sys.exit(1)
    for required_restore in (
        "snapshotCharonRealIdentity();",
        "snapshotCocoRealIdentity();",
        "snapshotGoliathRealIdentity();",
        "fCharonUniqueId.set(null, savedCharonUniqueId)",
        "fCocoAdvId.set(null, savedCocoGaid)",
        "fGoliathAdvId.set(inst, savedGoliathGaid)",
    ):
        if required_restore not in shield_src:
            print(f"[FAIL] Missing real-identity snapshot/restore contract: {required_restore}")
            sys.exit(1)
    print("[PASS] Static regression guard: real-identity restoration covers the secure cache and all 3 GAID channels")

    # Regression guard: InGameStealthUi must NEVER hide Table Choice native controls (0x7f0a0074 / 0x7f0a0084)
    ui_src = (DUMPER / "InGameStealthUi.java").read_text(encoding="utf-8")
    for forbidden in ("ID_TABLE_SEL_GROUP", "ID_MAX_TABLE_BOX", "0x7f0a0074", "0x7f0a0084"):
        if forbidden in ui_src and "View.GONE" in ui_src:
            # Allow only inside comments; reject any active constant/findViewById usage
            active_lines = [
                ln for ln in ui_src.splitlines()
                if forbidden in ln and not ln.strip().startswith("*") and not ln.strip().startswith("//")
            ]
            if active_lines:
                print(f"[FAIL] InGameStealthUi.java must not hide native Table Choice control ({forbidden}): {active_lines}")
                sys.exit(1)
    print("[PASS] Static regression guard: InGameStealthUi preserves native Table Choice controls after Clear Data")
    sys.exit(0)
