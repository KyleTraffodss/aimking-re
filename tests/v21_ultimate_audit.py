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
import com.akfree.GameMemoryProbe;
import com.akfree.Humanizer;
import com.akfree.SmartAutoQueueBrain;
import com.akfree.StealthConfig;
import java.io.File;

public class V21UltimateAudit {
    static int pass = 0, fail = 0;

    static void check(boolean cond, String msg) {
        if (cond) pass++;
        else { fail++; System.out.println("FAIL: " + msg); }
    }

    static String baseCfg8(int mask) {
        return "{\"tables8BallMask\":" + mask
                + ",\"gameType\":0,\"newAccount\":false,\"tableSelection\":1,\"maximumTable8Ball\":0"
                + ",\"coinTargetMillions\":10000,\"coinTargetUnit\":1,\"lowerSteps8BallMax\":0"
                + ",\"tables9BallMask\":511,\"coinPercentage\":100"
                + ",\"lowerSteps8BallMin\":0,\"enabled\":true,\"stopAtCoinTarget\":false"
                + ",\"autoOpenVictoryBox\":false,\"schemaVersion\":1}";
    }

    public static void main(String[] args) throws Exception {
        File tmpDir = new File(args[0]);
        StealthConfig.setBaseDirForTest(tmpDir.getAbsolutePath());
        Humanizer.setBaseDirForTest(tmpDir.getAbsolutePath());
        AqTuner.resetForTest();
        SmartAutoQueueBrain.setSeedForTest(123L);

        // 1. Humanizer v21: Acc 1 = bindRealDevice ("REAL"), Acc 2 = spoofed coherent profile, persistence round-trip
        String s1Orig = Humanizer.getCurrentSummary(null);
        String id1Orig = Humanizer.deviceId(null);
        check(s1Orig.startsWith("[A1]"), "Slot 1 starts as [A1]");

        String s1Real = Humanizer.bindRealDevice(null);
        String id1Real = Humanizer.deviceId(null);
        check(s1Real.contains("REAL:"), "bindRealDevice switches Slot 1 summary to REAL: (" + s1Real + ")");
        check(!id1Real.equals(id1Orig), "REAL deviceId differs from spoofed deviceId");

        String s2Spoof = Humanizer.switchSlot(null, 2);
        check(s2Spoof.startsWith("[A2]") && !s2Spoof.contains("REAL:"), "Slot 2 remains clean spoofed profile (" + s2Spoof + ")");
        Humanizer.switchSlot(null, 1);
        check(Humanizer.deviceId(null).equals(id1Real), "Switching back to Slot 1 preserves REAL deviceId");

        // Reload from disk cleanly
        Humanizer.clearMemoryCache();
        check(Humanizer.getCurrentSummary(null).contains("REAL:"), "REAL mode persists across vault reload");
        check(Humanizer.deviceId(null).equals(id1Real), "REAL deviceId identical after reload");

        // 2. Session Warmup (Match #0 forces cautious PROBE even if pMyBreak is high!)
        SmartAutoQueueBrain.resetForTest();
        SmartAutoQueueBrain.recordMatchV21(0, 5, true, GameMemoryProbe.BREAK_OPPONENT,
                false, false, false, false, false, 14, 0, 0, 7_750_000L, 7_760_000L, SmartAutoQueueBrain.MODE_PROBE);
        int mask20kTo10m = 0;
        for (int b = 5; b <= 15; b++) mask20kTo10m |= (1 << b);
        SmartAutoQueueBrain.Decision dWarm = SmartAutoQueueBrain.decideV21(
                0, mask20kTo10m, 7_750_000L, 100, false, false, true, true, 12,
                7_750_000L, 0, 0, 14, 0, 0, 7_750_000L, true, true);
        check(dWarm.mode == SmartAutoQueueBrain.MODE_PROBE, "Session Warmup forces PROBE on sessionMatches==0");
        check(dWarm.effectiveRiskPct <= 4.1, "Session Warmup caps risk <= 4.0% (got " + dWarm.effectiveRiskPct + ")");

        // 3. UEBA Stealth Heat & Win-Rate Governor (10 straight wins -> WR=100%, Heat>=68 -> forces SHIELD cool-down!)
        SmartAutoQueueBrain.resetForTest();
        for (int i = 0; i < 10; i++) {
            SmartAutoQueueBrain.recordMatchV21(0, 10, true,
                    (i % 2 == 0) ? GameMemoryProbe.BREAK_OURS : GameMemoryProbe.BREAK_OPPONENT,
                    false, false, (i % 2 == 0), false, false, 18, i, i, 5_000_000L, 14_000_000L,
                    SmartAutoQueueBrain.MODE_STRIKE);
        }
        int wr20 = SmartAutoQueueBrain.getRolling20WinRatePct(0);
        int heat = SmartAutoQueueBrain.computeStealthHeat(0, 10, 10, 5_000_000L, 14_000_000L);
        check(wr20 == 100, "Rolling 20G WR accurately 100% (got " + wr20 + ")");
        check(heat >= 68, "UEBA Stealth Heat rises >=68 on 100% WR + 2.8x coin jump (got " + heat + ")");

        // Record one more OUR break so next match is NOT our strong break -> Break-Preserving WR Gov cools cleanly in SHIELD
        SmartAutoQueueBrain.recordMatchV21(0, 10, true, GameMemoryProbe.BREAK_OURS,
                false, false, true, false, false, 18, 10, 10, 5_000_000L, 14_500_000L,
                SmartAutoQueueBrain.MODE_STRIKE);
        SmartAutoQueueBrain.Decision dGov = SmartAutoQueueBrain.decideV21(
                0, mask20kTo10m, 14_500_000L, 100, false, false, true, true, 12,
                14_500_000L, 11, 0, 18, 11, 11, 5_000_000L, true, false);
        check(dGov.mode == SmartAutoQueueBrain.MODE_SHIELD, "WR Governor diverts high-heat/high-WR non-break turn to SHIELD cool-down");
        check(dGov.tier <= 3, "WR Governor SHIELD uses cheap 100..5K burn table (got " + dGov.tierLabel + ")");

        // With WR Gov OFF & opponent break preceding (high pMyBreak), fires STRIKE!
        SmartAutoQueueBrain.recordMatchV21(0, 10, true, GameMemoryProbe.BREAK_OPPONENT,
                false, false, false, false, false, 18, 11, 11, 5_000_000L, 15_000_000L,
                SmartAutoQueueBrain.MODE_SHIELD);
        SmartAutoQueueBrain.Decision dNoGov = SmartAutoQueueBrain.decideV21(
                0, mask20kTo10m, 15_000_000L, 100, false, false, true, true, 12,
                15_000_000L, 12, 0, 18, 12, 12, 5_000_000L, false, false);
        check(dNoGov.mode == SmartAutoQueueBrain.MODE_STRIKE, "With WR Gov OFF, high-break turn fires STRIKE");

        // 4. True 24x23 (Hour x Tier) Heatmap: hour 22 on 5M (tier 13) toxic (3/4 denials), while 2M (tier 12) clean!
        SmartAutoQueueBrain.resetForTest();
        for (int k = 0; k < 4; k++) {
            boolean ch = (k < 3);
            SmartAutoQueueBrain.recordMatchV21(0, 13, !ch, GameMemoryProbe.BREAK_OPPONENT,
                    ch, ch, false, ch, false, 22, k + 1, k + 1, 30_000_000L, 25_000_000L, SmartAutoQueueBrain.MODE_STRIKE);
        }
        check(SmartAutoQueueBrain.isHourTierHot(0, 22, 13), "24x23 heatmap flags (hour=22, tier=13/5M) as HOT");
        check(!SmartAutoQueueBrain.isHourTierHot(0, 22, 12), "24x23 heatmap keeps (hour=22, tier=12/2M) CLEAN");
        check(!SmartAutoQueueBrain.isHourTierHot(0, 10, 13), "24x23 heatmap keeps (hour=10, tier=13/5M) CLEAN");

        // At hour 22, choosing between tier 12 (2M) and tier 13 (5M) MUST pick clean tier 12!
        SmartAutoQueueBrain.Decision dHm = SmartAutoQueueBrain.decideV21(
                0, (1 << 12) | (1 << 13), 30_000_000L, 100, false, false, true, true, 12,
                30_000_000L, 0, 0, 22, 3, 3, 30_000_000L, false, false);
        check(dHm.tier == 12, "24x23 heatmap avoids hot 5M at hour 22 and picks clean 2M (got " + dHm.tierLabel + ")");

        // Heatmap persistence round-trip
        SmartAutoQueueBrain.reload(true);
        check(SmartAutoQueueBrain.isHourTierHot(0, 22, 13), "24x23 sparse heatmap persists across disk reload");

        // 5. Shadow-Pool Canary Detector & Auto-Pause in AqTuner
        AqTuner.resetForTest();
        StealthConfig.sessionLimitEnabled = false;
        StealthConfig.dailyMatchCap = 0;
        StealthConfig.antiStreakMax = 0;
        StealthConfig.tiltWalkAwayEnabled = false;
        StealthConfig.shadowPoolGuard = true;
        StealthConfig.save();

        long now = 1_700_000_000_000L;
        // 3 consecutive opponent break denials -> score >= 78 -> SHADOW POOL auto-pause!
        for (int i = 0; i < 3; i++) {
            AqTuner.recordFullOutcomeAt(0, 10, false, GameMemoryProbe.BREAK_OPPONENT,
                    true, true, SmartAutoQueueBrain.MODE_STRIKE, now + i * 35_000L);
        }
        int poolScore = SmartAutoQueueBrain.computeShadowPoolScore(0);
        check(poolScore >= 75, "3 opponent break-denials drive Shadow-Pool Canary >= 75 (got " + poolScore + ")");
        check("SHADOW POOL".equals(StealthConfig.pauseReason), "AqTuner sets pauseReason=SHADOW POOL (got " + StealthConfig.pauseReason + ")");
        String pausedJson = AqTuner.tuneAt(baseCfg8(mask20kTo10m), now + 110_000L);
        check(pausedJson.contains("\"enabled\":false"), "Shadow-Pool Canary halts AutoQueue via enabled:false");

        // Reset Break clears SHADOW POOL pause & canary cleanly
        AqTuner.resetCooldownAndSession();
        check(SmartAutoQueueBrain.computeShadowPoolScore(0) == 0, "resetCooldownAndSession clears Shadow-Pool Canary");
        String resumedJson = AqTuner.tuneAt(baseCfg8(mask20kTo10m), now + 120_000L);
        check(resumedJson.contains("\"enabled\":true"), "AutoQueue resumes cleanly after reset");
        check(AqTuner.getUebaHudLine().contains("Heat:") && AqTuner.getUebaHudLine().contains("Pool:"),
                "UEBA HUD line formatted cleanly: " + AqTuner.getUebaHudLine());

        System.out.println("V21 ULTIMATE AUDIT: " + pass + " passed, " + fail + " failed");
        if (fail > 0) System.exit(1);
    }
}
'''

with tempfile.TemporaryDirectory(prefix="v21_audit_") as td:
    td_path = Path(td)
    cls_dir = td_path / "cls"
    data_dir = td_path / "data"
    cls_dir.mkdir()
    data_dir.mkdir()
    harness_java = td_path / "V21UltimateAudit.java"
    harness_java.write_text(HARNESS, encoding="utf-8")

    srcs = [
        HUMANIZER,
        DUMPER / "StealthConfig.java",
        DUMPER / "GameMemoryProbe.java",
        DUMPER / "AutoPlayHumanizer.java",
        DUMPER / "P00FortressShield.java",
        DUMPER / "SmartAutoQueueBrain.java",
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
        "V21UltimateAudit", str(data_dir)
    ], capture_output=True, text=True)
    print(r2.stdout)
    if r2.stderr:
        print(r2.stderr, file=sys.stderr)
    sys.exit(r2.returncode)
